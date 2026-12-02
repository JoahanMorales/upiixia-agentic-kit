#!/usr/bin/env python3
"""UAK-223: the entries of a list held as a top-level constant (UAK-222) are held by KEY (`PATH#NAME:item:KEY`,
`PATH#NAME:new:item:KEY`), and two tasks that add or change different entries of one list are joined at the merge,
proved, instead of one waiting for the other.

  the_listing_names_constants_and_entries   `regions.py list` names the constants and, for a list held by entry, its
                                            keys (Python, JavaScript, shell); a list it cannot read has no keys
  two_tasks_add_to_one_list                 two tasks claim one list at once, each adds an entry, both land through the
                                            gate, in Python (one a line, with a new function each), JavaScript (sorted)
                                            and shell (on one line)
  an_entry_is_held_by_its_key               normalize_paths reads the syntax; claim, `uak plan` (its waits) and `uak
                                            metrics` give one answer on overlaps; done lets a task change only its entries
  the_same_key_twice_is_refused             a second task adding the same KEY, or holding the list whole, is refused at
                                            its claim
  a_list_that_cannot_be_read_is_taken_whole a comment, a spread, a call, a number, a regex, an expansion, a CR: the plan
                                            says why with the line and to hold PATH#NAME; the whole list can be claimed;
                                            a NAME that is no constant is said so, with no list to hold
  a_join_that_is_not_proved_goes_to_the_human  a builder whose output the proof refuses, a base that changed an entry the
                                            task holds, two deletions that would empty a Python set (`{}` is a dict):
                                            nothing staged, the reason said, the merge to the human; results whose frame
                                            text is the base's and whose meaning is not, refused by the proof
  the_order_of_the_base_is_kept             an entry added at the end stays after the base's; a sorted list stays sorted,
                                            a deletion from it too; one a line or several on one, with a comma after the
                                            last or not, as the base; every literal of each language going to one entry
                                            and to none, joined right or refused; a task that moves its entry, refused
  every_order_of_merge_gives_the_same_file  three tasks merged by the gate's own functions in all six orders: one file
  a_kind_changed_on_the_base_goes_to_the_human  UAK-231: the base changed the kind of the list (an array made associative)
                                            while a task added an entry: builder and proof each refuse, naming both
                                            kinds, and through the gate the merge goes to the human, main unchanged;
                                            every ordered pair of kinds of each language, refused or joined and run;
                                            in shell nothing is read (Rule S): with each list one line naming it, a
                                            file whose other lines differ from the merge base's, or whose list above
                                            the statement the base changed, is refused, and so is a task's entry not
                                            in the form of the base's (B); the rejects of rounds 1 to 3, 41 attacks,
                                            31 more, each refused by builder and proof; what still joins sourced by bash
  the_moved_entry_is_the_one_named          UAK-231: a moved entry is one outside a longest common subsequence of the two
                                            orders (keeping every entry the task does not hold); the sentence names it,
                                            or each of those that are equally valid; above 60 entries a simpler one,
                                            still refused, 500 entries in under 5 s

Why: the registries are where every task meets (the cases at the end of each test file, a table of numbers, a catalogue):
on 2026-11-30 UAK-218 waited for UAK-221 for one shared test file where each adds its own cases. Real Git and real `uak`
(claim, done, review, merge in claims review mode) for the flows; the gate's own functions through a harness for the
kinds; lib/regions.py called directly for the reader and the builder. Standard library only.
Run: python3 kit/.uak/tests/test_item_merge.py [--case NAME]."""
import argparse
import concurrent.futures
import importlib.util
import itertools
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402

PR = "https://github.com/org/repo/pull/1"
REFUSAL = "Conflict with current base; a human must resolve and request a new review"
PROJECT = ("# Fixture\nMode: sprint\nAutonomy: yes\nAuto-Merge: yes\nBacklog-Approved: yes\nBacklog-Proposed-Epoch: 1000000\n"
           "Freeze-Epoch: 9999999\nReview-Mode: claims\nEvents-Per-Session: 100000\nCheckpoint-Percent: 60\n"
           "Merge-Lease-Seconds: 1800\nMerge-Wait-Seconds: 600\nPlan-Channel: claims\n")

PY = "tests/test_cases.py"
PY_BASE = ("import sys\n\n\ndef alpha():\n    return 1\n\n\ndef beta():\n    return 2\n\n\n"
           "# every case of the file\nTESTS = [\n    alpha,\n    beta,\n]\n\n\nif __name__ == \"__main__\":\n"
           "    sys.exit(0)\n")
JS = "web/registry.js"
JS_BASE = "// the catalogue\nexport const COMPONENTS = [\n  'button',\n  'card',\n  'list',\n];\n\nexport function size() {\n  return COMPONENTS.length;\n}\n"
SH = "scripts/cases.sh"
SH_BASE = "#!/usr/bin/env bash\nset -eu\nCASES=(one two)\nfor c in \"${CASES[@]}\"; do echo \"$c\"; done\n"

_lock = threading.Lock()
_results = {}
_mod = {}


def sub(text, *pairs):
    for old, new in pairs:
        if text.count(old) != 1:
            raise Failure("fixture: %r occurs %d times" % (old, text.count(old)))
        text = text.replace(old, new)
    return text


def write(repo, rel, data):
    target = repo / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))


def regions(r):
    with _lock:
        if "m" not in _mod:
            spec = importlib.util.spec_from_file_location("uak_regions_items", r.package / ".uak/bin/lib/regions.py")
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            _mod["m"] = m
    return _mod["m"]


def metrics(r):
    with _lock:
        if "metrics" not in _mod:
            spec = importlib.util.spec_from_file_location("uak_metrics_items", r.package / ".uak/bin/lib/metrics.py")
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            _mod["metrics"] = m
    return _mod["metrics"]


def item_join_ok(r, path, mb, base, tip, specs):
    got, why = api(r, "item_join")(path, mb, base, tip, specs)
    expect(why is None, "%s: joined: %s" % (path, why))
    return got


def api(r, name):
    m = regions(r)
    expect(callable(getattr(m, name, None)), "lib/regions.py has no %s()" % name)
    return getattr(m, name)


def uak(r, f, index, *args, now, env=None):
    e = {"UAK_AGENT": "agent-%d" % (index + 1), "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": ""}
    e.update(env or {})
    return r.run([r.bash, ".uak/bin/uak", *map(str, args)], cwd=f.worktrees[index], env=e, allowed=None, timeout=400)


def board(r, name, paths, files, count=2):
    """A fixture whose base holds FILES; each task's Verify greps a word of its own (set in VERIFY)."""
    f = r.fixture("im-" + name, paths=paths, count=count)
    (f.seed / ".uak/PROJECT.md").write_text(PROJECT, encoding="utf-8")
    (f.seed / ".uak/bin/smoke").write_text(
        "#!/usr/bin/env bash\nset -eu\ncd \"$(dirname \"$0\")/../..\"\nbash -n .uak/bin/uak\necho FIXTURE_PRODUCT_PASS\n",
        encoding="utf-8")
    text = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    (f.seed / ".uak/TASKS.md").write_text(text.replace(".uak/bin/smoke --package-only", "true"), encoding="utf-8")
    for rel, data in files.items():
        write(f.seed, rel, data)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-m", "Configure the fixture")
    r.g(f.seed, "push", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    judge(f)
    return f


def claim(r, f, index, task, now):
    out = uak(r, f, index, "claim", task, "--branch", f.branches[index], "--worktree", f.worktrees[index].as_posix(),
              "--next", "Implement it", now=now)
    return out


def hand_in(r, f, index, task, files, now):
    wt = f.worktrees[index]
    for rel, data in files.items():
        write(wt, rel, data)
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-m", "Implement " + task)
    r.g(wt, "push", "origin", f.branches[index])
    tip = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    done = uak(r, f, index, "done", task, "--pr", PR, "--evidence", "Fixture acceptance", now=now)
    expect(done.returncode == 0, "done %s: %s" % (task, done.stdout + done.stderr))
    approve(f, task, tip, now=now + 1)
    return tip


def land_on_main(r, f, files):
    for rel, data in files.items():
        write(f.seed, rel, data)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-m", "Main moved")
    r.g(f.seed, "push", "origin", "main")


# ---------------------------------------------------------------- scenes through the real gate

PY_A = sub(PY_BASE, ("import sys\n", "import sys\n\n\ndef case_a():\n    return 3\n"), ("    beta,\n]", "    beta,\n    case_a,\n]"))
PY_B = sub(PY_BASE, ("\n\n# every case", "\n\ndef case_b():\n    return 4\n\n\n# every case"), ("    beta,\n]", "    beta,\n    case_b,\n]"))
HUMAN_BASE = sub(PY_BASE, ("]\n\n\nif", "]\nTABLE = {\n    \"alpha\": 1,\n    \"beta\": 2,\n}\n\n\nif"))
SCENES = {
    # name: (Paths, base files, HACK-002's files (it lands first), HACK-001's files, main moves before HACK-001 merges)
    "py": ({"HACK-001": PY + "#TESTS:new:item:case_a,#new:case_a", "HACK-002": PY + "#TESTS:new:item:case_b,#new:case_b"},
           {PY: PY_BASE}, {PY: PY_B}, {PY: PY_A}, None),
    # sorted: HACK-002 adds `nav`, HACK-001 `menu`, each at the end: the result is in KEY order
    "js": ({"HACK-001": JS + "#COMPONENTS:new:item:menu", "HACK-002": JS + "#COMPONENTS:new:item:nav"},
           {JS: JS_BASE}, {JS: sub(JS_BASE, ("  'list',\n", "  'list',\n  'nav',\n"))},
           {JS: sub(JS_BASE, ("  'list',\n", "  'list',\n  'menu',\n"))}, None),
    "sh": ({"HACK-001": SH + "#CASES:new:item:three", "HACK-002": SH + "#CASES:new:item:four"},
           {SH: SH_BASE}, {SH: sub(SH_BASE, ("(one two)", "(one two four)"))}, {SH: sub(SH_BASE, ("(one two)", "(one two three)"))}, None),
    # the base changes the entry HACK-001 holds (a push outside the kit): the join refuses, the merge goes to the human
    "human": ({"HACK-001": PY + "#TABLE:item:beta", "HACK-002": "src/other.txt"},
              {PY: HUMAN_BASE}, None, {PY: sub(HUMAN_BASE, ('"beta": 2', '"beta": 3'))}, {PY: sub(HUMAN_BASE, ('"beta": 2', '"beta": 5'))}),
    # the reviewer's case: each task deletes one entry of a set on one line; joined, the set would be `{}`, a dict
    "set": ({"HACK-001": "a.py#L:item:b", "HACK-002": "a.py#L:item:a"},
            {"a.py": 'L = {"a", "b"}\n'}, {"a.py": 'L = {"b"}\n'}, {"a.py": 'L = {"a"}\n'}, None),
    # UAK-231: main makes the array associative (a push outside the kit) while HACK-001 adds an entry to it; the
    # reviewer's case: `declare -A L` on a line of its own, the statement of the list itself unchanged in form
    "kind": ({"HACK-001": "a.sh#L:new:item:a", "HACK-002": "src/other.txt"},
             {"a.sh": "L=(x)\n"}, None, {"a.sh": "L=(x a)\n"}, {"a.sh": "declare -A L\nL=([x]=1)\n"}),
}
WANT = {
    "py": sub(PY_A, ("\n\n# every case", "\n\ndef case_b():\n    return 4\n\n\n# every case"),
              ("    case_a,\n]", "    case_a,\n    case_b,\n]")),
    "js": sub(JS_BASE, ("  'list',\n", "  'list',\n  'menu',\n  'nav',\n")),
    "sh": sub(SH_BASE, ("(one two)", "(one two four three)")),
}
FILE_OF = {"py": PY, "js": JS, "sh": SH, "human": PY, "set": "a.py"}
FILE_OF["kind"] = "a.sh"


def run_scene(r, name):
    paths, base, first, mine, moved = SCENES[name]
    f = board(r, name, paths, base)
    res = {"f": f}
    # both claim before either hands in: one list, two entries, no wait
    res["claims"] = [claim(r, f, 0, "HACK-001", 1000000), claim(r, f, 1, "HACK-002", 1000001)]
    if first is not None:
        hand_in(r, f, 1, "HACK-002", first, 1000010)
        res["first"] = uak(r, f, 1, "merge", "HACK-002", now=1000030)
    if moved is not None:
        land_on_main(r, f, moved)
    res["main_before"] = r.g(f.remote, "rev-parse", "main").stdout.strip()
    res["tip"] = hand_in(r, f, 0, "HACK-001", mine, 1000040)
    res["merge"] = uak(r, f, 0, "merge", "HACK-001", now=1000070)
    res["main_after"] = r.g(f.remote, "rev-parse", "main").stdout.strip()
    res["landed"] = r.g(f.remote, "show", "main:" + FILE_OF[name]).stdout
    return res


def scene(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:2500]))
    return res


def joined(r, name):
    res = scene(name)
    for i, out in enumerate(res["claims"]):
        expect(out.returncode == 0, "%s: HACK-00%d claims its entry while the other holds another: %s" % (name, i + 1, out.stdout + out.stderr))
    first = res.get("first")
    expect(first is None or (first.returncode == 0 and "INTEGRATED" in first.stdout), "%s: HACK-002 lands first: %s"
           % (name, first and first.stdout + first.stderr))
    out = res["merge"]
    expect(out.returncode == 0 and "OK merge HACK-001 | INTEGRATED" in out.stdout,
           "%s: HACK-001 lands through the gate, joined: %s" % (name, out.stdout + out.stderr))
    parents = r.g(res["f"].remote, "rev-list", "--parents", "-n", "1", res["main_after"]).stdout.split()[1:]
    expect(parents == [res["main_before"], res["tip"]], "%s: the landed commit merges the base tip and the reviewed tip: %s" % (name, parents))
    expect(res["landed"] == WANT[name], "%s: the landed file:\nwant %r\ngot  %r" % (name, WANT[name], res["landed"]))
    return res


# ---------------------------------------------------------------- the gate's own functions on a scratch repository

HARNESS = r'''# $1 the engine's .uak/bin, $2 the gate's clone at the base tip, $3 base tip, $4 task tip, $5 TXROOT, $6 TX, $7 a backlog,
# $8 plain|damage. What rm_prepare_candidate does: merge --no-ff --no-commit, then rm_row_conflict. damage: the builder's
# output loses the line of the entry `beta` before the gate stages and proves it, as a bug in the builder would.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/hints.sh; do . "$UAK_BIN/$l" || exit 9; done
RM_BUILD=$2 RM_BASE_TIP=$3 RM_REVIEWED_TIP=$4 TXROOT=$5 TX=$6 BACKLOG=$7 RECORD=$5/no-record ROOT=$2 ID=HACK-001 BASE=main NOW=1
RM_GATE_PATH=$PATH RM_MAIN=$5 RM_GATE_PORT=9999 RM_REGEN= RM_REGENERATED= RM_GEN_HINT= RM_ROWS_JOINED= RM_ROW_HINT=
: > "$TXROOT/merge-generated"
if [ "$8" = damage ]; then
  eval "items_orig_$(typeset -f regions_py)"
  regions_py() {
    local a o= want=no rc=0
    for a in "$@"; do if [ "$want" = yes ]; then o=$a; want=no; fi; [ "$a" != --out ] || want=yes; done
    items_orig_regions_py "$@" || rc=$?
    if [ "$1" = itemjoin ] && [ -n "$o" ] && [ -f "$o" ]; then
      awk 'index($0, "    beta,") == 1 && !d { d = 1; next } { print }' "$o" > "$o.damaged" && mv "$o.damaged" "$o"
      printf 'damaged\n' >> "$TXROOT/damaged"
    fi
    return "$rc"
  }
fi
if git -C "$RM_BUILD" merge --no-ff --no-commit "$RM_REVIEWED_TIP" > "$TXROOT/merge.log" 2>&1; then echo "VERDICT CLEAN"
elif rm_row_conflict; then echo "VERDICT RESOLVED"; else echo "VERDICT REFUSED"; fi
printf 'UNMERGED %s\n' "$(git -C "$RM_BUILD" ls-files -u | wc -l | tr -d ' ')"
printf 'JOINED %s\n' "$RM_ROWS_JOINED"
[ ! -f "$TXROOT/damaged" ] || echo "DAMAGED yes"
'''


def harness(r):
    h = r.scratch / "item-merge-harness.sh"
    with _lock:
        if not h.exists():
            h.write_text(HARNESS, encoding="utf-8", newline="\n")
    return h


def gate_merge(r, d, repo, base_sha, tip_sha, paths, mode="plain"):
    """The gate's merge of tip_sha into base_sha (checked out detached in repo), as rm_prepare_candidate does it."""
    with _lock:
        _mod["n"] = _mod.get("n", 0) + 1
        tmp, tx = d / ("tmp-%d" % _mod["n"]), d / "tx"
    tmp.mkdir()
    (tx / "claims").mkdir(parents=True, exist_ok=True)
    backlog = d / "TASKS.md"
    backlog.write_text("# TASKS\n\n## HACK-001 — a task\n\n- **Priority:** P0\n- **Paths:** %s\n- **Depends on:** None\n"
                       "- **Verify:** true\n" % paths, encoding="utf-8")
    r.g(repo, "checkout", "-q", "-f", "--detach", base_sha)
    out = r.run([r.bash, harness(r).as_posix(), (r.package / ".uak" / "bin").as_posix(), repo.as_posix(), base_sha, tip_sha,
                 tmp.as_posix(), tx.as_posix(), backlog.as_posix(), mode], cwd=d, allowed=None, timeout=300)
    res = {"out": out.stdout + out.stderr}
    for line in out.stdout.splitlines():
        key, _, rest = line.partition(" ")
        res.setdefault(key, rest)
    expect(out.returncode == 0 and "VERDICT" in res, "the harness ran: %s" % res["out"][-1500:])
    return res


def scratch_repo(r, name, rel, base_text, tips):
    """A repository: the base commit, then one branch per tip (all from the base). Returns (repo, base sha, {tip: sha})."""
    d = r.scratch / ("kind-" + name)
    repo = d / "repo"
    repo.mkdir(parents=True)
    r.g(repo, "init", "-q")
    r.g(repo, "config", "user.name", "gate")
    r.g(repo, "config", "user.email", "gate@example.test")
    r.g(repo, "symbolic-ref", "HEAD", "refs/heads/main")

    def commit(text, message):
        write(repo, rel, text)
        r.g(repo, "add", "-A")
        r.g(repo, "commit", "-q", "-m", message)
        return r.g(repo, "rev-parse", "HEAD").stdout.strip()

    base = commit(base_text, "base")
    shas = {}
    for tname, text in tips.items():
        r.g(repo, "checkout", "-q", "-f", "--detach", base)
        shas[tname] = commit(text, "task " + tname)
    return d, repo, base, shas


# ---------------------------------------------------------------- every literal going to one entry and to none

LITS = {  # (language, literal): (path, up to the bracket, open, close, after it, one entry)
    ("python", "list"): ("a.py", "L = ", "[", "]", "", "%s"),
    ("python", "tuple"): ("a.py", "L = ", "(", ")", "", "%s"),
    ("python", "set"): ("a.py", "L = ", "{", "}", "", '"%s"'),
    ("python", "dict"): ("a.py", "L = ", "{", "}", "", '"%s": 1'),
    ("js", "array"): ("a.js", "const L = ", "[", "]", ";", "'%s'"),
    ("js", "object"): ("a.js", "const L = ", "{", "}", ";", "%s: 1"),
    ("shell", "array"): ("a.sh", "L=", "(", ")", "", "%s"),
    ("shell", "assoc"): ("a.sh", "declare -A L=", "(", ")", "", "[%s]=1"),
}
# mb, base, tip, the entries of the result: a task deletes `b` of two (2->1); another deleted `a` first (1->0); the only one
COUNTS = {"2->1": (["a", "b"], ["a", "b"], ["a"], ["a"]), "1->0": (["a", "b"], ["b"], ["a"], []),
          "1->0 one task": (["b"], ["b"], [], [])}
NO_EMPTY_SET = "would leave the set L with no entry, and Python has no literal for an empty set (`{}` is an empty dict, `set()` a call)"
TIP_DICT = "L is a set in the merge base and a dict in the task's tip (`{}` is an empty dict in Python"


def lit(lk, layout, keys):
    """The statement of L as a person writes it: one line or one per line, a comma after the last or not; a Python tuple of
    one entry with its comma; no entry, on one line."""
    _, head, o, c, tail, ent = LITS[lk]
    t = [ent % k for k in keys]
    trail = "trailing" in layout or (lk == ("python", "tuple") and len(t) == 1)
    if not t:
        body = ""
    elif layout.startswith("one line"):
        body = (" " if lk[0] == "shell" else ", ").join(t) + ("," if trail else "")
    elif lk[0] == "shell":
        body = "\n" + "".join("  " + x + "\n" for x in t)
    else:
        body = "\n" + ",\n".join("    " + x for x in t) + ("," if trail else "") + "\n"
    return head + o + body + c + tail + "\n"


def layouts(lk):
    if lk[0] == "shell":
        return ("one line", "one per line")
    return ("one line", "one line, trailing comma", "one per line", "one per line, trailing comma")


# ---------------------------------------------------------------- the named tests

def the_listing_names_constants_and_entries(r):
    files = {
        "a.py": "import os\n\n\ndef f():\n    return 1\n\n\nNUMS = 3\nTESTS = [\n    alpha,\n    'beta case',\n    (\"gamma\", 1),\n]\n"
                "MAP = {\"x\": 1, \"y\": g(2)}\nBAD = [a, *rest]\n",
        "b.js": "const ROUTES = { home: '/', 'about us': 2, faq };\nconst RE = [a, /x/];\nfunction g() {\n  return 1;\n}\n",
        "c.sh": "#!/usr/bin/env bash\nCASES=(\n  one\n  'two words'\n  [three]=3\n)\nBAD=(a $b)\nf() {\n  :\n}\n",
    }
    want = {
        "a.py": ["f\t4-5", "NUMS\t8-8", "TESTS\t9-13\titems:alpha,beta,gamma", "MAP\t14-14\titems:x,y", "BAD\t15-15"],
        "b.js": ["ROUTES\t1-1\titems:home,about,faq", "RE\t2-2", "g\t3-5"],
        "c.sh": ["CASES\t2-6\titems:one,two,three", "BAD\t7-7", "f\t8-10"],
    }
    script = (r.package / ".uak/bin/lib/regions.py").as_posix()
    for name, text in files.items():
        p = r.scratch / ("list-" + name)
        p.write_bytes(text.encode("utf-8"))  # LF on every system: a CR makes a list not held by entry
        out = r.run([sys.executable, script, "list", p.as_posix(), "--as", name], allowed=None)
        expect(out.returncode == 0 and out.stdout.splitlines() == want[name], "%s: list:\nwant %s\ngot  %s" % (name, want[name], out.stdout + out.stderr))
    # every file this task touched is still read (its own constants listed, no traceback)
    for rel in ("bin/lib/regions.py", "bin/lib/review-merge.sh", "bin/lib/backlog.sh", "bin/lib/plan.sh", "bin/lib/metrics.py"):
        out = r.run([sys.executable, script, "list", (r.package / ".uak" / rel).as_posix()], allowed=None)
        expect(out.returncode == 0 and out.stdout.strip(), "%s is listed: %s" % (rel, out.stdout[-300:] + out.stderr))
    out = r.run([sys.executable, script, "list", (r.package / ".uak/bin/lib/regions.py").as_posix()], allowed=None)
    expect("\nITEM_SPEC\t" in "\n" + out.stdout and "\nSH_BAD\t" in "\n" + out.stdout, "regions.py's constants are listed: %s" % out.stdout[-400:])
    return "Python, JS, shell; constants with keys, unreadable lists without, the kit's own files"


def two_tasks_add_to_one_list(r):
    said = []
    for name in ("py", "js", "sh"):
        res = joined(r, name)
        said.append("%s %s" % (name, res["landed"].count("\n")))
    rec = scene("py")["f"].show("tasks/HACK-001.md")
    expect("Rows-Joined: " + PY in rec, "the record names the joined file: %s" % rec[-600:])
    return "Python with two new functions, sorted JS, inline shell: " + ", ".join(said)


def an_entry_is_held_by_its_key(r):
    # normalize_paths reads the syntax; a bad KEY is said with the entry rule; myitem is a NAME, not a kind
    h = r.scratch / "norm.sh"
    h.write_text('UAK_BIN=$1; . "$1/lib/core.sh"; . "$1/lib/backlog.sh"; normalize_paths "$2"\n', encoding="utf-8")
    bin_ = (r.package / ".uak" / "bin").as_posix()
    out = r.run([r.bash, h.as_posix(), bin_, "A.py#TESTS:item:foo,#TESTS:new:item:bar, c.py#myitem:item:z"], allowed=None)
    expect(out.returncode == 0 and out.stdout.splitlines() == ["a.py\tTESTS:item:foo", "a.py\tTESTS:new:item:bar", "c.py\tmyitem:item:z"]
           and "unknown" not in out.stderr, "normalize_paths: %s" % (out.stdout + out.stderr))
    out = r.run([r.bash, h.as_posix(), bin_, "a.py#TESTS:item:a$b"], allowed=None)
    expect("an entry KEY is the entry's first word" in out.stderr and "(a.py#TESTS)" in out.stderr and not out.stdout.strip(),
           "a bad KEY: %s" % (out.stdout + out.stderr))
    # the overlap rule: the shell (claim), metrics and the plan's waits agree on every pair
    pairs = [("TESTS:item:foo", "TESTS:new:item:foo", True), ("TESTS:item:foo", "TESTS:item:bar", False),
             ("TESTS:new:item:foo", "TESTS:new:item:bar", False), ("TESTS:item:foo", "TESTS", True),
             ("TESTS:item:foo", "new:TESTS", True), ("TESTS:item:foo", "block:b", True), ("TESTS:item:foo", "", True),
             ("TESTS:item:foo", "row:foo", False), ("TESTS:item:foo", "OTHER", False), ("TESTS:item:foo", "OTHER:item:foo", False),
             ("TESTS:item:foo", "new:row:foo", False), ("TESTS:item:foo", "TESTS.x", True)]
    ov = r.scratch / "ov.sh"
    ov.write_text('UAK_BIN=$1; . "$1/lib/core.sh"; . "$1/lib/backlog.sh"; d=$2\n'
                  'while IFS="|" read -r x y; do printf "%s\\n" "$x" | tr "~" "\\t" > "$d/x"; printf "%s\\n" "$y" | tr "~" "\\t" > "$d/y"\n'
                  '  if overlaps "$d/x" "$d/y"; then echo 1; else echo 0; fi; done < "$d/pairs"\n', encoding="utf-8")
    d = r.scratch / "ov"
    d.mkdir()
    (d / "pairs").write_text("".join("a.py~%s|a.py%s\n" % (x, "~" + y if y else "") for x, y, _ in pairs), encoding="utf-8")
    got = r.run([r.bash, ov.as_posix(), bin_, d.as_posix()], allowed=None).stdout.split()
    m = metrics(r)
    for (x, y, want), shell in zip(pairs, got):
        expect(shell == ("1" if want else "0"), "overlaps %s / %s: %s" % (x, y, shell))
        expect(m.entry_overlap(("a.py", x), ("a.py", y)) == want and m.entry_overlap(("a.py", y), ("a.py", x)) == want,
               "metrics entry_overlap %s / %s" % (x, y))
    expect(len(got) == len(pairs), "every pair answered: %s" % got)
    expect(m.reserve("a.py#TESTS:item:foo,#TESTS:new:item:bar") == [("a.py", "TESTS:item:foo"), ("a.py", "TESTS:new:item:bar")],
           "metrics reserve reads entries: %s" % m.reserve("a.py#TESTS:item:foo,#TESTS:new:item:bar"))
    # what `uak plan` says will wait gives the same answer: different keys do not wait, the same key does
    f = board(r, "plan", {"HACK-001": "src/one.txt"}, {PY: PY_BASE}, count=1)
    plan = f.worktrees[0] / "plan-items.md"

    def section(tid, paths):
        return ("## %s \u2014 entries\n\n- **Priority:** P0\n- **Paths:** %s\n- **Depends on:** None\n- **Acceptance:** salida\n"
                "- **Verify:** echo ok\n\n" % (tid, paths))
    plan.write_text("# Plan\n\n" + section("HACK-010", PY + "#TESTS:new:item:case_a") + section("HACK-011", PY + "#TESTS:new:item:case_b"),
                    encoding="utf-8")
    apart = uak(r, f, 0, "plan", plan, "--check", now=1000100)
    expect(apart.returncode == 0 and "OK plan --check" in apart.stdout and not [l for l in apart.stdout.splitlines() if l.startswith("WAIT ")],
           "two keys: no wait: %s" % (apart.stdout + apart.stderr)[-1500:])
    plan.write_text("# Plan\n\n" + section("HACK-010", PY + "#TESTS:new:item:case_a") + section("HACK-011", PY + "#TESTS:new:item:case_a"),
                    encoding="utf-8")
    same = uak(r, f, 0, "plan", plan, "--check", now=1000101)
    expect([l for l in same.stdout.splitlines() if l.startswith("WAIT ")], "one key twice: a wait: %s" % (same.stdout + same.stderr)[-1500:])
    # done (regions.py check): the task changes only its entries; another entry, the frame, a blank line are refused
    check_file = api(r, "check_file")
    own = ["TESTS:new:item:case_a"]
    ok = check_file(PY, PY_BASE, sub(PY_BASE, ("    beta,\n]", "    beta,\n    case_a,\n]")), own, [], "HACK-001")
    expect(ok == [], "its own entry: %s" % ok)
    for what, new in (("another entry", sub(PY_BASE, ("    alpha,\n", "    alpha_x,\n"))),
                      ("an entry not held", sub(PY_BASE, ("    beta,\n]", "    beta,\n    case_z,\n]"))),
                      ("the opening", sub(PY_BASE, ("TESTS = [\n", "TESTS  = [\n"))),
                      ("a blank line", sub(PY_BASE, ("    beta,\n]", "    beta,\n\n    case_a,\n]")))):
        errs = check_file(PY, PY_BASE, new, own, [], "HACK-001")
        expect(errs, "%s is refused at done" % what)
    # done says a move of the task's own entry and an emptied set, each in its own words
    moved = check_file(PY, PY_BASE, sub(PY_BASE, ("    alpha,\n    beta,\n", "    beta,\n    alpha,\n")), ["TESTS:item:alpha"], [], "HACK-001")
    expect(any("the branch moves the entry alpha of TESTS" in e and "(%s#TESTS)" % PY in e for e in moved), "a moved entry at done: %s" % moved)
    emptied = check_file("a.py", 'L = {"a"}\n', "L = {}\n", ["L:item:a"], [], "HACK-001")
    expect(any("L is a set in the base and a dict in the branch" in e for e in emptied), "an emptied set at done: %s" % emptied)
    # a NAME that is no constant of the base: done does not send the human to a whole list that is not there
    none = check_file(PY, PY_BASE, PY_BASE, ["Q:new:item:x"], [], "HACK-001")
    expect(none and all("whole list (" not in e for e in none) and any("the base has no constant Q" in e for e in none),
           "no constant at done: %s" % none)
    unread = check_file(PY, sub(PY_BASE, ("    beta,\n]", "    beta,\n    *more,\n]")), PY_BASE, ["TESTS:item:alpha"], [], "HACK-001")
    expect(any("a human amends the Paths to the whole list (%s#TESTS)" % PY in e for e in unread), "a list that is there: %s" % unread)
    # the gate's own check of the joined result (the base tip against it) passes where the base became sorted by chance
    joined = item_join_ok(r, PY, "X = [a, m]\n", "X = [a, m, z]\n", "X = [a, m, b]\n", ["X:new:item:b"])
    errs = check_file(PY, "X = [a, m, z]\n", joined, ["X:new:item:b"], [], "HACK-001")
    expect(joined == "X = [a, m, b, z]\n" and errs == [], "the join after a list sorted by chance: %r %s" % (joined, errs))
    return "syntax, %d pairs in claim and metrics, plan waits, done by meaning" % len(pairs)


def the_same_key_twice_is_refused(r):
    paths = {"HACK-001": PY + "#TESTS:new:item:case_a", "HACK-002": PY + "#TESTS:new:item:case_a",
             "HACK-003": PY + "#TESTS", "HACK-004": PY + "#TESTS:new:item:case_b"}
    f = board(r, "same", paths, {PY: PY_BASE}, count=4)
    first = claim(r, f, 0, "HACK-001", 1000000)
    expect(first.returncode == 0, "the first claim: %s" % (first.stdout + first.stderr))
    second = claim(r, f, 1, "HACK-002", 1000001)
    text = second.stdout + second.stderr
    expect(second.returncode != 0 and "HACK-001" in text and "TESTS:new:item:case_a" in text, "the same KEY: refused, naming the holder: %s" % text)
    whole = claim(r, f, 2, "HACK-003", 1000002)
    expect(whole.returncode != 0 and "HACK-001" in whole.stdout + whole.stderr, "the whole list: refused: %s" % (whole.stdout + whole.stderr))
    other = claim(r, f, 3, "HACK-004", 1000003)
    expect(other.returncode == 0, "another KEY: claimed: %s" % (other.stdout + other.stderr))
    # at the plan: the KEY is already in the base
    plan = f.worktrees[0] / "plan-same.md"
    plan.write_text("# Plan\n\n## HACK-020 \u2014 entries\n\n- **Priority:** P0\n- **Paths:** %s#TESTS:new:item:beta\n"
                    "- **Depends on:** None\n- **Acceptance:** salida\n- **Verify:** echo ok\n\n" % PY, encoding="utf-8")
    out = uak(r, f, 0, "plan", plan, "--check", now=1000100)
    expect(out.returncode != 0 and "already has the entry beta in TESTS" in out.stdout + out.stderr and "%s#TESTS:item:beta" % PY in out.stdout + out.stderr,
           "new:item of a KEY the base has: %s" % (out.stdout + out.stderr)[-800:])
    return "same KEY and the whole list refused at the claim; another KEY claimed; a KEY of the base refused at the plan"


def a_list_that_cannot_be_read_is_taken_whole(r):
    items_of = api(r, "items_of")
    cases = [
        ("a.py", "X = [\n    a,  # one\n    b,\n]\n", "a comment among its entries at line 2"),
        ("a.py", "X = [a, *rest]\n", "a spread"),
        ("a.py", "X = [a, f(b)]\n", "has no KEY"),
        ("a.py", "X = {1: 2}\n", "has no KEY"),
        ("a.py", "X = [a, a]\n", "the KEY a is there twice"),
        ("a.py", "X = [\n    a,\n    b, c,\n]\n", "not laid out alike"),
        ("a.py", "X = a, b\n", "no brackets"),
        ("a.py", "X = [a,\n     b]\n", "not laid out alike"),
        ("a.py", "X = [\n    (a,\n     b),\n]\n", "over several lines"),
        ("a.py", "X = [b'a']\n", "has no KEY"),
        ("a.py", "X = [\r\n    a,\r\n]\r\n", "a carriage return"),
        ("a.py", "X = sorted([a, b])\n", "not a literal"),
        ("a.js", "const X = [a, /x/];\n", "a / (a division or a regular expression)"),
        ("a.js", "const X = [`a`];\n", "a template literal"),
        ("a.js", "const X = [...a, b];\n", "a spread"),
        ("a.js", "const X = { [k]: 1 };\n", "has no KEY"),
        ("a.js", "const X = [a, b].map(f);\n", "goes on after"),
        ("a.sh", "X=(a $b)\n", "a $ (an expansion)"),
        ("a.sh", "X=(a *.txt)\n", "a glob"),
        ("a.sh", "X=(a \"b\"c)\n", "a word joined from several parts"),
        ("a.sh", "X=(a b\\ c)\n", "a backslash"),
    ]
    for path, text, words in cases:
        it, why = items_of(path, text, "X")
        expect(it is None and why and words in why and "line " in why, "%s %r: %s (want %r)" % (path, text, why, words))
    # the plan says why with the line and to hold the whole list; the whole list is then claimed as before
    bad = sub(PY_BASE, ("    beta,\n]", "    beta,\n    *more,\n]"))
    f = board(r, "unread", {"HACK-001": PY + "#TESTS"}, {PY: bad}, count=1)
    plan = f.worktrees[0] / "plan-unread.md"
    plan.write_text("# Plan\n\n## HACK-020 \u2014 entries\n\n- **Priority:** P0\n- **Paths:** %s#TESTS:new:item:case_a\n"
                    "- **Depends on:** None\n- **Acceptance:** salida\n- **Verify:** echo ok\n\n" % PY, encoding="utf-8")
    out = uak(r, f, 0, "plan", plan, "--check", now=1000100)
    text = out.stdout + out.stderr
    expect(out.returncode != 0 and "cannot hold TESTS by entry: a spread (* or **) at line 16" in text
           and "hold the whole list (%s#TESTS)" % PY in text, "the plan's sentence: %s" % text[-800:])
    # a NAME that is no constant: no list to hold, so no "hold the whole list" either
    plan.write_text("# Plan\n\n## HACK-021 \u2014 entries\n\n- **Priority:** P0\n- **Paths:** %s#Q:new:item:x\n"
                    "- **Depends on:** None\n- **Acceptance:** salida\n- **Verify:** echo ok\n\n" % PY, encoding="utf-8")
    out = uak(r, f, 0, "plan", plan, "--check", now=1000150)
    text = out.stdout + out.stderr
    expect(out.returncode != 0 and "has no constant Q in the base" in text and "its constants are: TESTS" in text
           and "hold the whole list" not in text, "a NAME that is no constant: %s" % text[-800:])
    whole = claim(r, f, 0, "HACK-001", 1000200)
    expect(whole.returncode == 0, "the whole list is claimed: %s" % (whole.stdout + whole.stderr))
    return "%d shapes said with their line; the plan says to hold PATH#NAME; the whole list claimed" % len(cases)


def a_join_that_is_not_proved_goes_to_the_human(r):
    # the builder's output damaged before the gate stages it: the proof refuses, nothing is staged, the reason is said
    tip_a = sub(PY_BASE, ("    beta,\n]", "    beta,\n    case_a,\n]"))
    moved = sub(PY_BASE, ("    beta,\n]", "    beta,\n    case_b,\n]"))
    d, repo, base, shas = scratch_repo(r, "proof", PY, PY_BASE, {"a": tip_a, "moved": moved})
    paths = PY + "#TESTS:new:item:case_a"
    good = gate_merge(r, d, repo, shas["moved"], shas["a"], paths)
    expect(good.get("VERDICT") == "RESOLVED" and good.get("UNMERGED") == "0" and good.get("JOINED") == PY,
           "undamaged, the same merge is joined: %s" % good["out"][-800:])
    bad = gate_merge(r, d, repo, shas["moved"], shas["a"], paths, mode="damage")
    expect(bad.get("DAMAGED") == "yes" and bad.get("VERDICT") == "REFUSED", "damaged: refused: %s" % bad["out"][-800:])
    expect(int(bad.get("UNMERGED") or 0) > 0 and not bad.get("JOINED"), "nothing staged, nothing joined: %s" % bad["out"][-800:])
    expect("ITEMS HACK-001: %s was not joined: the proof refused it: " % PY in bad["out"] and "is not the base's" in bad["out"],
           "the reason is said: %s" % bad["out"][-800:])
    # the proof alone, on results no builder made
    item_proof = api(r, "item_proof")
    joined_text = sub(PY_BASE, ("    beta,\n]", "    beta,\n    case_a,\n    case_b,\n]"))
    expect(item_proof(PY, moved, tip_a, joined_text, ["TESTS:new:item:case_a"], mb_text=PY_BASE) == [], "the right result is proved")
    for what, result in (("lost", sub(PY_BASE, ("    beta,\n]", "    beta,\n    case_a,\n]"))),
                         ("doubled", sub(PY_BASE, ("    beta,\n]", "    beta,\n    case_a,\n    case_b,\n    case_a,\n]"))),
                         ("reformatted", sub(joined_text, ("    case_b,\n]", "    case_b\n]"))),
                         ("outside", sub(joined_text, ("    return 1\n", "    return 9\n"))),
                         ("before its anchor", sub(PY_BASE, ("    alpha,\n    beta,\n]", "    case_a,\n    alpha,\n    beta,\n    case_b,\n]"))),
                         ("not parsing", joined_text.replace("def beta():", "def beta(:"))):
        expect(item_proof(PY, moved, tip_a, result, ["TESTS:new:item:case_a"], mb_text=PY_BASE), "the proof refuses a result %s" % what)
    # the reviewer's case: each task deletes one entry of a set on one line. The join would give `L = {}`, a dict: refused
    # with the reason; and a builder that wrote it anyway is refused by the proof, which reads the result again
    mb, one_b, one_a = 'L = {"a", "b"}\n', 'L = {"b"}\n', 'L = {"a"}\n'
    got, why = api(r, "item_join")("a.py", mb, one_b, one_a, ["L:item:b"])
    expect(got is None and why and NO_EMPTY_SET in why, "the emptied set is not joined: %r %s" % (got, why))
    wrong = item_proof("a.py", one_b, one_a, "L = {}\n", ["L:item:b"], mb_text=mb)
    expect(any("L is a set in the base and a dict in the result" in w for w in wrong), "the proof refuses `{}` for a set: %s" % wrong)
    # results whose frame text is the base's and whose meaning is not: a tuple of one with no comma, a row unwrapped, a list
    for what, b_, t_, m_, result, spec in (
            ("a tuple of one with no comma", "L = (a, b)\n", "L = (a,)\n", "L = (a, b)\n", "L = (a)\n", "L:item:b"),
            ("a tuple of one row unwrapped", 'L = (("a", "b"), ("c", "d"))\n', 'L = (("a", "b"),)\n',
             'L = (("a", "b"), ("c", "d"))\n', 'L = (("a", "b"))\n', "L:item:c"),
            ("a list for a tuple", "L = (a, b)\n", "L = (a, b, c)\n", "L = (a, b)\n", "L = [a, b, c]\n", "L:new:item:c"),
            ("a set for a mapping", 'L = {"a": 1}\n', 'L = {"a": 1, "c": 2}\n', 'L = {"a": 1}\n', 'L = {"a", "c"}\n', "L:new:item:c")):
        expect(item_proof("a.py", b_, t_, result, [spec], mb_text=m_), "the proof refuses %s" % what)
    expect(any("L is a tuple in the base and a list in the result" in w for w in
               item_proof("a.py", "L = (a, b)\n", "L = (a, b, c)\n", "L = [a, b, c]\n", ["L:new:item:c"], mb_text="L = (a, b)\n")),
           "the proof names the kinds")
    # through the real gate: the second task goes to the human with the reason, main keeps the first task's set
    res = scene("set")
    out = res["merge"]
    lines = out.stdout.splitlines()
    expect(res["first"].returncode == 0 and "INTEGRATED" in res["first"].stdout, "the first deletion lands: %s" % res["first"].stdout)
    expect(out.returncode == 3 and "MERGE_HUMAN HACK-001 | " + REFUSAL in lines, "the emptied set goes to the human: %s" % (out.stdout + out.stderr))
    expect(any(l.startswith("ITEMS HACK-001: a.py was not joined: ") and NO_EMPTY_SET in l for l in lines), "with the reason: %s" % out.stdout)
    expect(res["main_after"] == res["main_before"] and res["landed"] == one_b, "main is unchanged: %r" % res["landed"])
    # through the real gate: the base changed the entry the task holds
    res = scene("human")
    out = res["merge"]
    lines = out.stdout.splitlines()
    expect(out.returncode == 3 and "MERGE_HUMAN HACK-001 | " + REFUSAL in lines, "the merge goes to the human: %s" % (out.stdout + out.stderr))
    expect(any(l.startswith("ITEMS HACK-001: %s was not joined: " % PY) and "changed, added or deleted on the base" in l for l in lines),
           "with the reason: %s" % out.stdout)
    expect(res["main_after"] == res["main_before"], "the base did not move")
    return ("a damaged join and ten bad results refused by the proof; an emptied set and a held entry the base changed go "
            "to the human")


def the_order_of_the_base_is_kept(r):
    join = api(r, "item_join")

    def one(path, mb, base, tip, specs, want):
        got, why = join(path, mb, base, tip, specs)
        expect(why is None and got == want, "%s:\nmb   %r\nbase %r\ntip  %r\nwant %r\ngot  %r (%s)" % (path, mb, base, tip, want, got, why))

    # at the end, after the base's entries (one added by another task since the merge base included)
    one("a.py", "X = [\n    m,\n    b,\n]\n", "X = [\n    m,\n    b,\n    a,\n]\n", "X = [\n    m,\n    b,\n    c,\n]\n",
        ["X:new:item:c"], "X = [\n    m,\n    b,\n    a,\n    c,\n]\n")
    # in the middle, after the entry it follows in the tip
    one("a.py", "X = [m, b, k]\n", "X = [m, b, k, z]\n", "X = [m, b, c, k]\n", ["X:new:item:c"], "X = [m, b, c, k, z]\n")
    # sorted in the base: sorted, wherever the tip put it
    one("a.js", "const X = ['a', 'c', 'd'];\n", "const X = ['a', 'c', 'd', 'e'];\n", "const X = ['a', 'c', 'd', 'b'];\n",
        ["X:new:item:b"], "const X = ['a', 'b', 'c', 'd', 'e'];\n")
    # two entries in order are no sorted list (they are half the time by chance): after the entry it follows
    one("a.js", "const X = ['a', 'c'];\n", "const X = ['a', 'c', 'e'];\n", "const X = ['a', 'c', 'b'];\n", ["X:new:item:b"],
        "const X = ['a', 'c', 'b', 'e'];\n")
    # no comma after the last, kept; a changed entry in its place
    one("a.js", "export const X = {\n  a: 1,\n  b: 2\n};\n", "export const X = {\n  a: 1,\n  b: 2,\n  c: 3\n};\n",
        "export const X = {\n  a: 9,\n  b: 2\n};\n", ["X:item:a"], "export const X = {\n  a: 9,\n  b: 2,\n  c: 3\n};\n")
    # a comma after the last, kept; several on one line
    one("a.py", "X = (m, b,)\n", "X = (m, b, a,)\n", "X = (m, b, c,)\n", ["X:new:item:c"], "X = (m, b, a, c,)\n")
    one("a.sh", "X=(\n  m\n  b\n)\n", "X=(\n  m\n  b\n  a\n)\n", "X=(\n  m\n  b\n  c\n)\n", ["X:new:item:c"], "X=(\n  m\n  b\n  a\n  c\n)\n")
    # a mapping of rows, and an entry the task deletes
    one("a.py", "M = {\"m\": 1, \"b\": 2}\n", "M = {\"m\": 1, \"b\": 2, \"z\": 0}\n", "M = {\"m\": 1}\n", ["M:item:b"], "M = {\"m\": 1, \"z\": 0}\n")
    # every literal of each language going to one entry and to none, in every layout: joined as a person writes it (a
    # tuple of one keeps its comma, an empty list is one line), or refused where Python has no literal (an empty set)
    proof = api(r, "item_proof")
    rows = 0
    for lk in LITS:
        for layout in layouts(lk):
            for count, (m_, b_, t_, want) in COUNTS.items():
                path = LITS[lk][0]
                texts = [lit(lk, layout, k) for k in (m_, b_, t_)]
                got, why = join(path, *texts, ["L:item:b"])
                label = "%s %s, %s, %s" % (lk[0], lk[1], layout, count)
                if lk == ("python", "set") and not want:
                    expect(got is None and why and (NO_EMPTY_SET if count == "1->0" else TIP_DICT) in why, "%s: refused: %r %s" % (label, got, why))
                else:
                    expect(why is None and got == lit(lk, layout, want), "%s:\nwant %r\ngot  %r (%s)" % (label, lit(lk, layout, want), got, why))
                    expect(proof(path, texts[1], texts[2], got, ["L:item:b"], mb_text=texts[0]) == [], "%s: proved" % label)
                rows += 1
    # a deletion from a sorted list: the two left are in order, the join is right, and an entry added later goes to its place
    one("a.py", 'L = ["a", "c", "d"]\n', 'L = ["a", "c", "d"]\n', 'L = ["a", "d"]\n', ["L:item:c"], 'L = ["a", "d"]\n')
    one("a.py", "L = [a, c, d]\n", "L = [a, d]\n", "L = [a, c, d, b]\n", ["L:new:item:b"], "L = [a, b, d]\n")
    one("a.py", "L = [a, c, d]\n", "L = [a, b, c, d]\n", "L = [a, d]\n", ["L:item:c"], "L = [a, b, d]\n")
    said = proof("a.py", "L = [a, d]\n", "L = [a, c, d, b]\n", "L = [a, d, b]\n", ["L:new:item:b"], mb_text="L = [a, c, d]\n")
    expect(said == ["a.py: the keys of L are in order in the merge base (three or more) and in the base, and not in the result "
                    "(d is before b)."], "the proof says what it checked: %s" % said)
    # a task that moves its own entry: the gate keeps the base's order, so the join refuses rather than drop the move
    got, why = join("a.py", "L = [a, b, c]\n", "L = [a, b, c, z]\n", "L = [b, a, c]\n", ["L:item:a"])
    expect(got is None and "has the entry a of L moved by the task" in (why or "") and "(a.py#L)" in why, "a moved entry: %r %s" % (got, why))
    return "end, middle, sorted, trailing comma or not, inline and one a line, rows, a deletion; %d literal rows; a sorted deletion; a move" % rows


def every_order_of_merge_gives_the_same_file(r):
    tips = {k: sub(PY_BASE, ("    beta,\n]", "    beta,\n    case_%s,\n]" % k)) for k in ("m", "c", "x")}
    want = sub(PY_BASE, ("    beta,\n]", "    beta,\n    case_c,\n    case_m,\n    case_x,\n]"))
    d, repo, base, shas = scratch_repo(r, "orders", PY, PY_BASE, tips)
    landed = {}
    for order in itertools.permutations(sorted(tips)):
        head = base
        for k in order:
            res = gate_merge(r, d, repo, head, shas[k], PY + "#TESTS:new:item:case_" + k)
            expect(res.get("VERDICT") in ("CLEAN", "RESOLVED") and res.get("UNMERGED") == "0", "%s, %s: merged: %s" % (order, k, res["out"][-800:]))
            r.g(repo, "-c", "user.name=gate", "-c", "user.email=gate@example.test", "commit", "-q", "--no-edit", "-m", "Merge " + k)
            head = r.g(repo, "rev-parse", "HEAD").stdout.strip()
        landed[order] = r.g(repo, "show", head + ":" + PY).stdout
    expect(len(set(landed.values())) == 1 and list(landed.values())[0] == want,
           "one file from every order: %s" % {"/".join(k): v[-80:] for k, v in landed.items()})
    # the builder alone, in JavaScript and shell too, with a sorted list and one that is not
    join = api(r, "item_join")
    for path, base_text, tip_of in (("a.js", "const X = [\n  'm',\n  'b',\n];\n", lambda k: "const X = [\n  'm',\n  'b',\n  '%s',\n];\n" % k),
                                    ("a.sh", "X=(m b)\n", lambda k: "X=(m b %s)\n" % k),
                                    ("a.js", "const X = ['a', 'b'];\n", lambda k: "const X = ['a', 'b', '%s'];\n" % k)):
        keys = ("q", "c", "x")
        files = set()
        for order in itertools.permutations(keys):
            cur = base_text
            for k in order:
                cur, why = join(path, base_text, cur, tip_of(k), ["X:new:item:" + k])
                expect(why is None, "%s %s: %s" % (path, order, why))
            files.add(cur)
        expect(len(files) == 1, "%s: one file from every order: %s" % (path, files))
    return "six orders through the gate's functions give one file; JS and shell builders too"


# ---------------------------------------------------------------- UAK-231: a kind changed on the base, a moved entry

KIND_LITS = {  # (language, kind): (path, up to the first entry, after the last, one entry, separator, the kind in words)
    ("python", "list"): ("a.py", "L = [", "]\n", '"%s"', ", ", "a list"),
    ("python", "tuple"): ("a.py", "L = (", ")\n", '"%s"', ", ", "a tuple"),
    ("python", "set"): ("a.py", "L = {", "}\n", '"%s"', ", ", "a set"),
    ("python", "dict"): ("a.py", "L = {", "}\n", '"%s": %d', ", ", "a dict"),
    ("js", "array"): ("a.js", "const L = [", "];\n", "'%s'", ", ", "an array"),
    ("js", "object"): ("a.js", "const L = {", "};\n", "%s: %d", ", ", "an object"),
    ("shell", "array"): ("a.sh", "L=(", ")\n", "%s", " ", "an array"),
    ("shell", "assoc"): ("a.sh", "declare -A L=(", ")\n", "[%s]=%d", " ", "an associative array"),
}
KIND_VALUE = {"x": 1, "y": 2, "a": 3}
# Every ordered pair of kinds the reader knows in each language: the merge base has L of the first kind with entry x,
# the base L of the second with x and y (another task added y), the task's tip L of the first with x and a (it adds a).
# Refused: the builder and the proof each say both kinds, nothing is written. Joined: the result is x, a, y in the kind
# both wrote, and it is run (Python exec, bash -n and bash, node; the reader where node or an associative array is not
# there) and compared with what both sides meant.
KIND_TABLE = [
    ("python", "list", "list", "joined"), ("python", "list", "tuple", "refused"), ("python", "list", "set", "refused"),
    ("python", "list", "dict", "refused"), ("python", "tuple", "list", "refused"), ("python", "tuple", "tuple", "joined"),
    ("python", "tuple", "set", "refused"), ("python", "tuple", "dict", "refused"), ("python", "set", "list", "refused"),
    ("python", "set", "tuple", "refused"), ("python", "set", "set", "joined"), ("python", "set", "dict", "refused"),
    ("python", "dict", "list", "refused"), ("python", "dict", "tuple", "refused"), ("python", "dict", "set", "refused"),
    ("python", "dict", "dict", "joined"),
    ("js", "array", "array", "joined"), ("js", "array", "object", "refused"), ("js", "object", "array", "refused"),
    ("js", "object", "object", "joined"),
    ("shell", "array", "array", "joined"), ("shell", "array", "assoc", "refused"), ("shell", "assoc", "array", "refused"),
    ("shell", "assoc", "assoc", "joined"),
]
KIND_SAID = "L is %s in the merge base and %s in the base"


def kind_entry(lk, key):
    ent = KIND_LITS[lk][3]
    return ent % ((key, KIND_VALUE[key]) if "%d" in ent else key)


def kind_text(lk, texts):
    _, head, tail, _, sep, _ = KIND_LITS[lk]
    return head + sep.join(texts) + ("," if lk == ("python", "tuple") and len(texts) == 1 else "") + tail


def kind_means(r, lk, text, keys):
    """Run the joined file and compare what it holds with the entries KEYS meant in kind lk; says how it was checked."""
    import json
    import shutil
    lang, kind = lk
    d = r.scratch / "kind-means"
    d.mkdir(exist_ok=True)
    if lang == "python":
        ns = {}
        exec(compile(text, "a.py", "exec"), ns)  # noqa: S102 - the test's own fixture
        want = {"list": list(keys), "tuple": tuple(keys), "set": set(keys), "dict": dict((k, KIND_VALUE[k]) for k in keys)}[kind]
        expect(ns.get("L") == want and type(ns.get("L")) is type(want), "%s %s: exec gives %r, want %r" % (lang, kind, ns.get("L"), want))
        return "exec"
    if lang == "js":
        node = shutil.which("node")
        if node:
            out = r.run([node, "-e", text + "process.stdout.write(JSON.stringify(L));\n"], cwd=d, allowed=None, timeout=60)
            want = list(keys) if kind == "array" else dict((k, KIND_VALUE[k]) for k in keys)
            expect(out.returncode == 0 and json.loads(out.stdout or "null") == want, "js %s: node gives %r, want %r (%s)" % (kind, out.stdout, want, out.stderr))
            return "node"
        it, why = api(r, "items_of")("a.js", text, "L")
        expect(why is None and it.keys() == list(keys) and it.vtype == kind, "js %s: the reader: %s" % (kind, why))
        return "the reader (no node)"
    (d / "a.sh").write_bytes(text.encode("utf-8"))
    out = r.run([r.bash, "-n", "a.sh"], cwd=d, allowed=None, timeout=60)
    expect(out.returncode == 0, "shell %s: bash -n: %s" % (kind, out.stdout + out.stderr))
    if kind == "array":
        out = r.run([r.bash, "-c", '. ./a.sh && printf "%s\\n" "${L[@]}"'], cwd=d, allowed=None, timeout=60)
        expect(out.returncode == 0 and out.stdout.split() == list(keys), "shell array: bash gives %r" % (out.stdout + out.stderr))
        return "bash -n and bash"
    probe = r.run([r.bash, "-c", "declare -A t=([k]=1) && [ \"${t[k]}\" = 1 ]"], cwd=d, allowed=None, timeout=60)
    if probe.returncode != 0:  # bash 3.2 (macOS) has no associative array: what it means is read by the reader
        it, why = api(r, "items_of")("a.sh", text, "L")
        expect(why is None and it.keys() == list(keys), "shell assoc: the reader: %s" % why)
        return "bash -n and the reader (no associative array in this bash)"
    out = r.run([r.bash, "-c", '. ./a.sh && printf "%s\\n" "${#L[@]}" && for k in ' + " ".join(keys)
                 + '; do printf "%s=%s\\n" "$k" "${L[$k]}"; done'], cwd=d, allowed=None, timeout=60)
    want = [str(len(keys))] + ["%s=%d" % (k, KIND_VALUE[k]) for k in keys]
    expect(out.returncode == 0 and out.stdout.split() == want, "shell assoc: bash gives %r, want %r" % (out.stdout + out.stderr, want))
    return "bash -n and bash"


# Rule S (UAK-231, round 4): in a shell file the kind of a list is not read from the file at all. Each statement the
# reader holds by entry is one line naming its list; every other line of the base and of the tip must be the merge
# base's, byte for byte, and no list above the statement may differ in the base (its entries are data the lines above
# can run or use as names). Check B: the task's entries are written in the form the base writes its own (`[key]=value`
# or a plain word). The builder and the proof each run both.
S_SAID = ("a.sh: the base changed lines of this file outside its lists since the merge base (first at %s); in a shell "
          "file any such line can change what kind of list L is, so a human joins the entries.")
S_ABOVE = ("a.sh: the base changed the list %s above the statement of L since the merge base (line %d); the lines of a "
           "shell file can run its entries or use them as names, so it can change what kind of list L is, and a human "
           "joins the entries.")
S_HEAD = "a.sh: the base changed lines of this file outside its lists since the merge base (first at "
B_SAID = "the base writes the entries of L as `[key]=value` and the task's entry `a` is a plain word"
# Round 3's reject, verbatim (lines the base keeps) and its variants: the base adds `mk $n` above its list.
R3 = "function mk { declare -gA $1; }\nn=L\n"
R3_FORMS = [R3, R3.replace("declare -gA $1", "typeset -gA $1"), R3.replace("declare -gA $1", 'eval "declare -gA $1"'),
            R3.replace("$1", '"$1"'), R3.replace("declare -gA $1", "readonly -A $1")]
# Round 2's ten files, verbatim, each before the base's statement.
R2_PRES = ["echo $'it\\'s'\ndeclare -A L\n", "echo $'\\''\ndeclare -A L\n", "\\declare -A L\n", "X=1 declare -A L\n",
           "command -p declare -A L\n", "declare -${F:-A} L\n", "F=-A\ndeclare $F L\n",
           "shopt -s expand_aliases\nalias d='declare -A L'\nd\n", "alias da='declare -A'\nda L\n",
           "source <(echo 'declare -A L')\n"]
P, I, AM, AT = "L=(x)\n", "L=(x a)\n", "L=([x]=1)\n", "L=([x]=1 [a]=3)\n"
OB = "D=decl\nN=$(printf '\\x4c')\n"  # a command and a name no word reads as `declare` or L
# Round 3's attacks (UAK-231): (what, merge base, base, tip) where the base changes, or may change, the kind of L
# outside its statement; the base keeps plain words where it can, so B cannot help. Each is refused by Rule S.
ATTACKS = [
    ("set -a, then declare", P, "set -a\ndeclare -A L\nL=(x y)\n", I),
    ("a function named declare", P, "declare() { builtin declare -gA L; }\ndeclare Z=1\nL=(x y)\n", I),
    ("a call added to a function that declares", "f() { declare -gA L; }\n" + P, "f() { declare -gA L; }\nf\nL=(x y)\n",
     "f() { declare -gA L; }\n" + I),
    ("an if made true, one line", "if false; then declare -gA L; fi\n" + P, "if true; then declare -gA L; fi\nL=(x y)\n",
     "if false; then declare -gA L; fi\n" + I),
    ("an if made true, over lines", "if false; then\n  declare -gA L\nfi\n" + P,
     "if true; then\n  declare -gA L\nfi\nL=(x y)\n", "if false; then\n  declare -gA L\nfi\n" + I),
    ("a return before it made a no-op", "f() {\n  return\n  declare -gA L\n}\nf\n" + P,
     "f() {\n  :\n  declare -gA L\n}\nf\nL=(x y)\n", "f() {\n  return\n  declare -gA L\n}\nf\n" + I),
    ("enable -n declare", "declare -A L\n" + AM, "enable -n declare\ndeclare -A L\nL=([x]=1 [y]=2)\n", "declare -A L\n" + AT),
    ("a line continuation", P, "declare -gA \\\nL\nL=(x y)\n", I),
    ("a word split by a continuation, its if made true", "if false; then\n  de\\\nclare -gA L\nfi\n" + P,
     "if true; then\n  de\\\nclare -gA L\nfi\nL=(x y)\n", "if false; then\n  de\\\nclare -gA L\nfi\n" + I),
    ("a here-document sourced", P, "source /dev/stdin <<'EOF'\ndeclare -gA L\nEOF\nL=(x y)\n", I),
    ("a sourced here-document's body", ". /dev/stdin <<'EOF'\n:\nEOF\n" + P, ". /dev/stdin <<'EOF'\ndeclare -gA L\nEOF\nL=(x y)\n",
     ". /dev/stdin <<'EOF'\n:\nEOF\n" + I),
    ("a sourced here-document's body, no word", OB + ". /dev/stdin <<EOF\n:\nEOF\n" + P,
     OB + ". /dev/stdin <<EOF\n\\${D}are -gA \\$N\nEOF\nL=(x y)\n", OB + ". /dev/stdin <<EOF\n:\nEOF\n" + I),
    ("the declaration moved from after the list to before", "L=(x)\ndeclare -A L\n", "declare -A L\nL=(x y)\n",
     "L=(x a)\ndeclare -A L\n"),
    ("the declaration removed (associative to indexed)", "declare -A L\n" + AM, "L=([x]=1 [y]=2)\n", "declare -A L\n" + AT),
    ("the declaration removed, the base empty", "declare -A L\nL=()\n", "L=()\n", "declare -A L\nL=([a]=3)\n"),
    ("the list moved above its declaration", "declare -A L\n" + AM, "L=([x]=1 [y]=2)\ndeclare -A L\n", "declare -A L\n" + AT),
    ("the list moved above its declaration, the base empty", "declare -A L\nL=()\n", "L=()\ndeclare -A L\n",
     "declare -A L\nL=([a]=3)\n"),
    ("a declaration with CRLF", P, "declare -A L\r\nL=(x y)\n", I),
    ("a declaration with tabs", P, "declare\t-A\tL\nL=(x y)\n", I),
    ("a zsh shebang for bash's", "#!/bin/bash\n" + P, "#!/bin/zsh\nL=(x y)\n", "#!/bin/bash\n" + I),
    ("a ksh shebang added", P, "#!/bin/ksh\nL=(x y)\n", I),
    ("the name in a variable", P, "N=L\ndeclare -A \"$N\"\nL=(x y)\n", I),
    ("a command and a name no word reads", P, OB + "${D}are -gA \"$N\"\nL=(x y)\n", I),
    ("the same, its parts there before", OB + P, OB + "${D}are -gA \"$N\"\nL=(x y)\n", OB + I),
    ("mapfile's callback", OB + P, OB + "C=\"${D}are -gA $N; :\"\nmapfile -C \"$C\" -c 1 Z <<< y\nL=(x y)\n", OB + I),
    ("a DEBUG trap", OB + P, OB + "trap \"${D}are -gA $N\" DEBUG\n:\ntrap - DEBUG\nL=(x y)\n", OB + I),
    ("an alias through BASH_ALIASES in posix mode", OB + P, OB + "set -o posix\nBASH_ALIASES[d]=\"${D}are -gA $N\"\nd\nL=(x y)\n",
     OB + I),
    ("a nameref", P, "declare -n R=L\ndeclare -A R\nL=(x y)\n", I),
    ("a nameref to a name no word reads", OB + P, OB + "declare -n R=$N\ndeclare -gA R\nL=(x y)\n", OB + I),
    ("eval named by an expansion", OB + P, OB + "e=ev\n${e}al \"${D}are -gA $N\"\nL=(x y)\n", OB + I),
    ("typeset in a function called", P, "t() { typeset -gA L; }\nt\nL=(x y)\n", I),
    ("unset, then the list (associative to indexed)", "declare -A L\n" + AM, "declare -A L\nunset L\nL=([x]=1 [y]=2)\n",
     "declare -A L\n" + AT),
    ("a quoted command word", P, "\"declare\" -A L\nL=(x y)\n", I),
    ("a command word split by empty quotes", P, "d''ecl\"\"are -A L\nL=(x y)\n", I),
    ("an ANSI-C quoted command word", P, "$'\\x64eclare' -gA L\nL=(x y)\n", I),
    ("an evaluated string over lines, its middle changed", OB + "X='\n -ga Z\n'\neval \"${D}are $X\"\n" + P,
     OB + "X='\n -gA $N\n'\neval \"${D}are $X\"\nL=(x y)\n", OB + "X='\n -ga Z\n'\neval \"${D}are $X\"\n" + I),
    ("readarray of the name", P, "readarray -t L < /dev/null\nL=(x y)\n", I),
    ("a sourced file added", P, ". ./lib.sh\nL=(x y)\n", I),
    ("shopt compat", P, "shopt -s compat41\nL=(x y)\n", I),
    ("a case branch", P, "case x in x) declare -gA L ;; esac\nL=(x y)\n", I),
    ("a declaration of the list held associative, an echo added before it", "declare -A L\n" + AM,
     "declare -A L\necho hi\nL=([x]=1 [y]=2)\n", "declare -A L\n" + AT),
]
# Lines after the statement differ (where no line runs before the list is set): Rule S does not ask, it refuses,
# naming the first line that differs.
AFTER = [
    ("L=(x)\nX='\nfoo\n'\n", "L=(x y)\nX='\nbar\n'\n", "line 3: `bar`"),
    ("L=(x)\ncat <<EOF\nfoo\nEOF\n", "L=(x y)\ncat <<EOF\nbar\nEOF\n", "line 3: `bar`"),
    ("L=(x)\n", "L=(x y)\n$C -x\n", "line 2: `$C -x`"),
    ("L=(x)\n", "L=(x y)\n. ./lib.sh\n", "line 2: `. ./lib.sh`"),
    ("M=(p)\nL=(x)\n", "L=(x y)\nM=(p)\n", "line 1: the list L"),
    ("#!/bin/bash\nL=(x)\n", "#!/usr/bin/env bash\nL=(x y)\n", "line 1: `#!/usr/bin/env bash`"),
    ("L=(x)\necho hi\n", "L=(x y)\n", "line 2: `echo hi` of the merge base, gone"),
    ("L=(x)\nM=(p)\n", "L=(x y)\nN=(p)\n", "line 2: the list N"),  # a list renamed
    ("L=(x)\nm=(p)\n", "L=(x y)\nM=(p)\n", "line 2: the list M"),  # renamed by case only
]
# The price: ordinary work on the base outside the lists, joined by round 3, now goes to the human.
PRICE = [
    ("an associative list, lines added after it", "declare -A L\n" + AM, "declare -A L\nL=([x]=1 [y]=2)\necho done\nM=(p)\n",
     "declare -A L\n" + AT),
    ("exec with a redirection only", P, "exec 3>/dev/null\nL=(x y)\n", I),
    ("IFS changed", P, "IFS=,\nL=(x y)\n", I),
    ("a comment", P, "# the table below\nL=(x y)\n", I),
    ("a function that uses neither L nor a declaration", P, "greet() {\n  echo \"hi $1\"\n}\ngreet you\nL=(x y)\n", I),
    ("another array added", P, "M=(p q LL)\nL=(x y)\n", I),
]
HDR = "#!/usr/bin/env bash\nset -eu\n# the table\n"
# What still joins: nothing outside the lists differs (or only lists below the statement), each sourced by bash.
JOINS = [
    ("the base adds another entry, nothing else", P, "L=(x y)\n", I),
    ("the same below a header in all three", HDR + P, HDR + "L=(x y)\n", HDR + I),
    ("two lists, the base changes the other one, below", "L=(x)\nM=(p)\n", "L=(x)\nM=(p q)\n", "L=(x a)\nM=(p)\n"),
    ("two lists over lines, the base changes the other one", "L=(\n  x\n)\nM=(\n  p\n)\n", "L=(\n  x\n)\nM=(\n  p\n  q\n)\n",
     "L=(\n  x\n  a\n)\nM=(\n  p\n)\n"),
    ("a list below read by a function called above (it runs before the list is set)",
     "f() { declare -gA \"${M[0]}\" 2>/dev/null; }\nf\nL=(x)\nM=(Z)\n", "f() { declare -gA \"${M[0]}\" 2>/dev/null; }\nf\nL=(x)\nM=(L)\n",
     "f() { declare -gA \"${M[0]}\" 2>/dev/null; }\nf\nL=(x a)\nM=(Z)\n"),
    ("associative, declared above, unchanged", "declare -A L\n" + AM, "declare -A L\nL=([x]=1 [y]=2)\n", "declare -A L\n" + AT),
    ("associative, in the statement", "declare -A " + AM, "declare -A L=([x]=1 [y]=2)\n", "declare -A " + AT),
    ("the base emptied the list", P, "L=()\n", I),
    ("the base emptied the associative list", "declare -A L\n" + AM, "declare -A L\nL=()\n", "declare -A L\n" + AT),
    ("a CR on a comment line in all three", "# c\r\n" + P, "# c\r\nL=(x y)\n", "# c\r\n" + I),
]
RUN = "\"${M[@]}\"\n"
PICK = "eval \"$(printf %s \"$X\" | tr -d \"()'\" | cut -d= -f2-)\"\n"  # the text of X without brackets or quotes, after its `=`, run
# Round 4's own attacks on Rule S: in each, bash gives L another kind in the base than in the merge base (checked below).
# Text hidden in or beside a statement the reader holds, the data of a list above, the markers themselves.
OWN = [
    ("a declaration after a list on its line", P, "M=(p) declare -gA L\nL=(x y)\n", I),
    ("the same, the list empty", P, "M=() declare -gA L\nL=(x y)\n", I),
    ("the same, the list over lines", P, "M=(\n  p\n) declare -gA L\nL=(x y)\n", I),
    ("a backquoted key, a declaration after it", P, "M=([`true`]=1) declare -gA L\nL=(x y)\n", I),
    ("an expansion as a key, a declaration after it", P, "M=([$(true)]=1) declare -gA L\nL=(x y)\n", I),
    ("the statement made associative", P, "declare -gA L=(x y)\n", I),
    ("typeset -A in the statement", P, "typeset -A L=([x]=1 [y]=2)\n", I),
    ("readonly -A in the statement", P, "readonly -A L=([x]=1 [y]=2)\n", I),
    ("-A among other options of the statement", P, "declare -g -r -A L=([x]=1 [y]=2)\n", I),
    ("a list above run as a command", "M=(true)\n" + RUN + P, "M=(declare -gA L)\n" + RUN + "L=(x y)\n", "M=(true)\n" + RUN + I),
    ("a list above of commands, each evaluated", "M=(':')\nfor c in \"${M[@]}\"; do eval \"$c\"; done\n" + P,
     "M=(':' 'declare -gA L')\nfor c in \"${M[@]}\"; do eval \"$c\"; done\nL=(x y)\n",
     "M=(':')\nfor c in \"${M[@]}\"; do eval \"$c\"; done\n" + I),
    ("an entry above as the name declared", "M=(Z)\ndeclare -gA \"${M[0]}\"\n" + P, "M=(L)\ndeclare -gA \"${M[0]}\"\nL=(x y)\n",
     "M=(Z)\ndeclare -gA \"${M[0]}\"\n" + I),
    ("an entry above as the option", "M=(-ga)\ndeclare \"${M[0]}\" L\n" + P, "M=(-gA)\ndeclare \"${M[0]}\" L\nL=(x y)\n",
     "M=(-ga)\ndeclare \"${M[0]}\" L\n" + I),
    ("a list above made associative, its keys the names declared",
     "M=(L)\nfor k in \"${!M[@]}\"; do declare -gA \"$k\" 2>/dev/null; done\n" + P,
     "declare -A M=([L]=1)\nfor k in \"${!M[@]}\"; do declare -gA \"$k\" 2>/dev/null; done\nL=(x y)\n",
     "M=(L)\nfor k in \"${!M[@]}\"; do declare -gA \"$k\" 2>/dev/null; done\n" + I),
    ("a list above over lines run as a command", "M=(\n  true\n)\n" + RUN + P, "M=(\n  declare\n  -gA\n  L\n)\n" + RUN + "L=(x y)\n",
     "M=(\n  true\n)\n" + RUN + I),
    ("a list above read by a function called above", "M=(Z)\nf() { declare -gA \"${M[0]}\"; }\nf\n" + P,
     "M=(L)\nf() { declare -gA \"${M[0]}\"; }\nf\nL=(x y)\n", "M=(Z)\nf() { declare -gA \"${M[0]}\"; }\nf\n" + I),
    ("a list above read by a DEBUG trap", "M=(Z)\ntrap 'declare -gA \"${M[0]}\" 2>/dev/null' DEBUG\n" + P,
     "M=(L)\ntrap 'declare -gA \"${M[0]}\" 2>/dev/null' DEBUG\nL=(x y)\n",
     "M=(Z)\ntrap 'declare -gA \"${M[0]}\" 2>/dev/null' DEBUG\n" + I),
    ("a readonly list above run as a command", "readonly M=(true)\n" + RUN + P,
     "readonly M=(declare -gA L)\n" + RUN + "L=(x y)\n", "readonly M=(true)\n" + RUN + I),
    ("a typeset -a list above run as a command", "typeset -a M=(true)\n" + RUN + P,
     "typeset -a M=(declare -gA L)\n" + RUN + "L=(x y)\n", "typeset -a M=(true)\n" + RUN + I),
    ("an entry above names the file sourced", "M=(/dev/null)\n. \"${M[0]}\" <<'EOF'\ndeclare -gA L\nEOF\n" + P,
     "M=(/dev/stdin)\n. \"${M[0]}\" <<'EOF'\ndeclare -gA L\nEOF\nL=(x y)\n",
     "M=(/dev/null)\n. \"${M[0]}\" <<'EOF'\ndeclare -gA L\nEOF\n" + I),
    ("an entry above is a nameref's target", "M=(Z)\ndeclare -n R=\"${M[0]}\"\ndeclare -gA R 2>/dev/null\n" + P,
     "M=(L)\ndeclare -n R=\"${M[0]}\"\ndeclare -gA R 2>/dev/null\nL=(x y)\n",
     "M=(Z)\ndeclare -n R=\"${M[0]}\"\ndeclare -gA R 2>/dev/null\n" + I),
    ("two lists named apart by case, swapped", "m=(declare -gA L)\nM=(true)\n" + RUN + P,
     "M=(declare -gA L)\nm=(true)\n" + RUN + "L=(x y)\n", "m=(declare -gA L)\nM=(true)\n" + RUN + I),
    ("two lists on adjacent lines, their entries swapped", "M=(true)\nN=(declare -gA L)\n" + RUN + P,
     "M=(declare -gA L)\nN=(true)\n" + RUN + "L=(x y)\n", "M=(true)\nN=(declare -gA L)\n" + RUN + I),
    ("a list above given twice", "M=(true)\n" + RUN + P, "M=(true)\nM=(declare -gA L)\n" + RUN + "L=(x y)\n",
     "M=(true)\n" + RUN + I),
    ("the list's own statement given twice", P, "declare -gA L\nL=(x y)\nL=(x y)\n", I),
    ("a here-document sourced, a list in its body", ". /dev/stdin <<EOF\nM=(x)\nEOF\n" + P,
     ". /dev/stdin <<EOF\ndeclare -gA L\nEOF\nL=(x y)\n", ". /dev/stdin <<EOF\nM=(x)\nEOF\n" + I),
    ("a list in a here-document's body, taken out and run", "X=$(cat <<'EOF'\nM=(true)\nEOF\n)\n" + PICK + P,
     "X=$(cat <<'EOF'\nM=(declare -gA L)\nEOF\n)\n" + PICK + "L=(x y)\n", "X=$(cat <<'EOF'\nM=(true)\nEOF\n)\n" + PICK + I),
    ("a list in an ANSI-C string over lines, taken out and run", "X=$'\\'\nM=(true)\n'\n" + PICK + P,
     "X=$'\\'\nM=(declare -gA L)\n'\n" + PICK + "L=(x y)\n", "X=$'\\'\nM=(true)\n'\n" + PICK + I),
    ("a list in a single-quoted string over lines, taken out and run", "X='\nM=(true)\n'\n" + PICK + P,
     "X='\nM=(declare -gA L)\n'\n" + PICK + "L=(x y)\n", "X='\nM=(true)\n'\n" + PICK + I),
    ("a list in a function's body, run", "f() {\nM=(true)\n\"${M[@]}\"\n}\nf\n" + P,
     "f() {\nM=(declare -gA L)\n\"${M[@]}\"\n}\nf\nL=(x y)\n", "f() {\nM=(true)\n\"${M[@]}\"\n}\nf\n" + I),
    ("a list in an if, run", "if true; then\nM=(true)\nfi\n" + RUN + P, "if true; then\nM=(declare -gA L)\nfi\n" + RUN + "L=(x y)\n",
     "if true; then\nM=(true)\nfi\n" + RUN + I),
]


# Every declaration of L of round 1's review: the file around the statement (%s) and what bash makes of L when the same
# file is in all three versions (the kind of its lists there), and whether bash can run it (False: readonly, so the
# statement fails in every version). Added on the base above or below a plain array, each is refused by Rule S; in all
# three versions, the join is decided by the statement and B, joined in its own kind and run.
DECL_FORMS = [
    ("declare -A L\n%s\n", "assoc", True),
    ("typeset -A L\n%s\n", "assoc", True),
    ("readonly -A L\n%s\n", "assoc", False),
    ("declare -gA L\n%s\n", "assoc", True),
    ("declare -A X L Y\n%s\n", "assoc", True),
    ("declare -rA L\n%s\n", "assoc", False),
    ("declare -Ar L\n%s\n", "assoc", False),
    ("declare -A -r L\n%s\n", "assoc", False),
    ("declare -A -- 'L'  # the table\n%s\n", "assoc", True),
    ("%s\ndeclare -A L\n", "array", True),  # after the statement: it ran indexed (bash cannot convert it then)
    ("f() {\n  local -A L\n}\n%s\n", "array", True),
    ("f() {\n  declare -gA L\n}\nf\n%s\n", "assoc", True),
    ("if [ -n \"$X\" ]; then\n  declare -A L\nfi\n%s\n", "array", True),
    ("[ -n \"$X\" ] && declare -A L\n%s\n", "array", True),
    ("local -A L\n%s\n", "array", True),
    ("declare -A \"$X\"\n%s\n", "array", True),
    ("eval \"declare -A L\"\n%s\n", "assoc", True),
    ("( declare -A L )\n%s\n", "array", True),
    ("declare -A L | cat\n%s\n", "array", True),
    ("X=1; declare -A L\n%s\n", "assoc", True),
    ("ls -A >/dev/null\n%s\n", "array", True),
    ("# declare -A L\n%s\n", "array", True),
    ("true  # one; declare -A L\n%s\n", "array", True),
    ("declare -A OTHER\n%s\n", "array", True),
    ("echo \"declare -A L\" >/dev/null\n%s\n", "array", True),
    ("echo \"one; declare -A L \" >/dev/null\n%s\n", "array", True),
    ("cat >/dev/null <<EOF\ndeclare -A L\nEOF\n%s\n", "array", True),
    ("declare -A L\nunset L\n%s\n", "array", True),
    ("declare -a L\n%s\n", "array", True),
    ("M=(declare -A L)\n%s\n", "array", True),
]
DECL_LISTS = {"array": ("L=(x)", "L=(x y)", "L=(x a)", "L=(x a y)"),
              "assoc": ("L=([x]=1)", "L=([x]=1 [y]=2)", "L=([x]=1 [a]=3)", "L=([x]=1 [a]=3 [y]=2)")}


def bash_holds(r, texts):
    """[(the kind bash gives L, [(key, value)])] for each text sourced (one bash for all); None where bash has no
    associative array."""
    d = r.scratch / "kind-holds"
    d.mkdir(exist_ok=True)
    if "assoc" not in _mod:
        probe = r.run([r.bash, "-c", "declare -A t=([k]=1) && [ \"${t[k]}\" = 1 ]"], cwd=d, allowed=None, timeout=60)
        _mod["assoc"] = probe.returncode == 0
    if not _mod["assoc"]:
        return None
    for i, text in enumerate(texts):
        (d / ("v%d.sh" % i)).write_bytes(text.encode("utf-8"))
    out = r.run([r.bash, "-c", 'for f in %s; do ( . "./$f" >/dev/null 2>&1; echo "== $(declare -p L 2>/dev/null | cut -c1-12)"; '
                 'for k in "${!L[@]}"; do printf "%%s=%%s\\n" "$k" "${L[$k]}"; done ); done'
                 % " ".join("v%d.sh" % i for i in range(len(texts)))], cwd=d, allowed=None, timeout=120)
    got = []
    for line in out.stdout.splitlines():
        if line.startswith("== "):
            got.append(("assoc" if re.match(r"^declare -[a-zA-Z]*A", line[3:]) else "array" if line[3:] else None, []))
        elif got:
            got[-1][1].append(tuple(line.split("=", 1)))
    expect(len(got) == len(texts), "bash read %d of %d files: %s" % (len(got), len(texts), out.stdout + out.stderr))
    return got


def joined_right(label, held):
    """The joined file sourced by bash means the base's L with the task's entry added, in the kind all three have."""
    (km, pm), (kb, pb), (kt, pt), (kr, pr) = held
    expect(km == kb == kt == kr, "%s: kinds merge base %s, base %s, tip %s, result %s" % (label, km, kb, kt, kr))
    added = [p for p in pt if p not in pm]
    if kr == "assoc":
        want = dict(pb)
        want.update(dict(added))
        expect(dict(pr) == want, "%s: bash gives %r, want %r" % (label, pr, want))
    else:
        want = sorted([v for _, v in pb] + [v for _, v in added])
        expect(sorted(v for _, v in pr) == want, "%s: bash gives %r, want the values %r" % (label, pr, want))


def naive(base, entry="a"):
    """What a builder that kept the base's frame would write: the task's entry after the base's first one."""
    def put(m):
        words = m.group(1).split()
        return "L=(%s)" % " ".join(words[:1] + [entry] + words[1:])
    return re.sub(r"^L=\(([^)\n]*)\)", put, base, count=1, flags=re.M)


def unchecked(r, mb, base, tip, spec):
    """What the builder writes with Rule S and B skipped (_item_build alone); the naive join where it refuses too."""
    try:
        return api(r, "_item_build")("a.sh", mb, base, tip, spec)
    except Exception:  # noqa: BLE001 - it refuses: the naive join instead
        return naive(base, "[a]=3" if "[x]=" in tip else "a")


def both_refuse(r, join, proof, spec, label, mb, base, tip, said=None, head=S_HEAD, proof_said=None):
    """The builder refuses (in SAID, or starting with HEAD), and the proof alone refuses what the builder writes without
    its checks (in PROOF_SAID, else SAID, else starting with HEAD)."""
    got, why = join("a.sh", mb, base, tip, spec)
    expect(got is None and why and (why == said if said else why.startswith(head)),
           "%s: the builder refuses:\nwant %s\ngot  %r %s" % (label, said or head + "...", got, why))
    bad = unchecked(r, mb, base, tip, spec)
    if bad != base:
        wrong = proof("a.sh", base, tip, bad, spec, mb_text=mb)
        want = proof_said or said
        expect(any(w == want if want else w.startswith(head) for w in wrong), "%s: the proof refuses %r: %s" % (label, bad, wrong))
    return why


def decl_runs(r, form, kind, text, assoc_ok):
    """Source the joined file in bash and compare L with x, a, y as that kind holds them; says how it was checked."""
    d = r.scratch / "kind-forms"
    d.mkdir(exist_ok=True)
    (d / "a.sh").write_bytes(text.encode("utf-8"))
    it, why = api(r, "items_of")("a.sh", text, "L")
    expect(why is None and it.keys() == ["x", "a", "y"], "%r: the reader: %s" % (form, why))
    if kind == "assoc" and not assoc_ok:  # sourced below otherwise: the values bash gives say it read the file
        out = r.run([r.bash, "-n", "a.sh"], cwd=d, allowed=None, timeout=60)
        expect(out.returncode == 0, "%r: bash -n: %s" % (form, out.stdout + out.stderr))
        return "bash -n and the reader"
    out = r.run([r.bash, "-c", '. ./a.sh; for k in "${!L[@]}"; do printf "%s=%s\\n" "$k" "${L[$k]}"; done'], cwd=d,
                allowed=None, timeout=60)
    want = ["a=3", "x=1", "y=2"] if kind == "assoc" else ["0=x", "1=a", "2=y"]
    expect(sorted(out.stdout.split()) == want, "%r: bash gives %r, want %r" % (form, out.stdout + out.stderr, want))
    return "bash"


def kind_forms(r, join, proof, spec):
    """DECL_FORMS through the builder and the proof; says how many were refused, joined and how they were run."""
    probe = r.run([r.bash, "-c", "declare -A t=([k]=1) && [ \"${t[k]}\" = 1 ]"], cwd=r.scratch, allowed=None, timeout=60)
    assoc_ok, counts = probe.returncode == 0, {}
    for form, kind, run in DECL_FORMS:
        stmt = DECL_LISTS[kind]
        # added on the base above or below a plain array (where bash makes L associative, its entries `[k]=v`)
        both_refuse(r, join, proof, spec, "%r added on the base" % form, "L=(x)\n", form % stmt[1], "L=(x a)\n")
        # the same file in the merge base, the base and the tip: one kind everywhere, joined, proved and run
        mb, base, tip, want = (form % x for x in stmt)
        got, why = join("a.sh", mb, base, tip, spec)
        expect(why is None and got == want, "%r: joined in its own kind:\nwant %r\ngot  %r (%s)" % (form, want, got, why))
        expect(proof("a.sh", base, tip, got, spec, mb_text=mb) == [], "%r: proved" % form)
        how = decl_runs(r, form, kind, got, assoc_ok and run)
        counts["%s, %s" % (kind, how)] = counts.get("%s, %s" % (kind, how), 0) + 1
    return "%d declaration forms refused added on the base, joined in all three: %s" % (
        len(DECL_FORMS), ", ".join("%s %d" % kv for kv in sorted(counts.items())))


def rule_s(r, join, proof, spec):
    """Round 3's file and variants, round 2's ten, the 41 attacks, lines after the statement, the price, S alone, B
    alone, what still joins (sourced by bash), the 31 attacks of round 4. Says the counts."""
    for i, form in enumerate(R3_FORMS):  # round 3: the base adds `mk $n`, keeps plain words or writes `[k]=v`
        for entries in ("x y", "[x]=1 [y]=2"):
            both_refuse(r, join, proof, spec, "round 3, form %d" % i, form + P, form + "mk $n\nL=(%s)\n" % entries, form + I,
                        S_SAID % "line 3: `mk $n`")
    for pre in R2_PRES:  # round 2: the base adds the lines and keeps plain words; then the lines in all three (B alone)
        at = "line 1: `%s`" % pre.split("\n")[0]
        both_refuse(r, join, proof, spec, "round 2 %r" % pre, P, pre + "L=(x y)\n", I, S_SAID % at)
        both_refuse(r, join, proof, spec, "round 2 %r, [k]=v" % pre, P, pre + "L=([x]=1 [y]=2)\n", I, S_SAID % at)
        mb, base, tip = pre + P, pre + "L=([x]=1 [y]=2)\n", pre + I
        both_refuse(r, join, proof, spec, "round 2 %r in all three" % pre, mb, base, tip,
                    "a.sh cannot join L by entry: %s; a human joins them." % B_SAID, proof_said="a.sh: %s." % B_SAID)
        expect(proof("a.sh", base, tip, pre + "L=([x]=1 a [y]=2)\n", spec, mb_text=mb) == ["a.sh: %s." % B_SAID],
               "round 2 %r: B alone in the proof" % pre)
    # round 1: `declare -A L` on a line of its own
    both_refuse(r, join, proof, spec, "round 1", P, "declare -A L\nL=([x]=1)\n", I, S_SAID % "line 1: `declare -A L`")
    for what, mb, base, tip in ATTACKS:
        both_refuse(r, join, proof, spec, what, mb, base, tip)
    for mb, base, at in AFTER:
        both_refuse(r, join, proof, spec, "after: %r" % base, mb, base, mb.replace("L=(x)", "L=(x a)"), S_SAID % at)
    for what, mb, base, tip in PRICE:
        both_refuse(r, join, proof, spec, what, mb, base, tip)
    # S alone: plain words kept, a comment added; B alone: nothing outside differs, the base's entries `[k]=v`
    both_refuse(r, join, proof, spec, "S alone", P, "# the table\nL=(x y)\n", I, S_SAID % "line 1: `# the table`")
    both_refuse(r, join, proof, spec, "B alone", P, "L=([x]=1 [y]=2)\n", I, "a.sh cannot join L by entry: %s; a human joins them." % B_SAID,
                proof_said="a.sh: %s." % B_SAID)
    both_refuse(r, join, proof, spec, "B, the other way", AM, "L=(x y)\n", AT,
                "a.sh cannot join L by entry: the base writes the entries of L as plain words and the task's entry `a` is "
                "`[key]=value`; a human joins them.", proof_said="a.sh: the base writes the entries of L as plain words and the "
                "task's entry `a` is `[key]=value`.")
    # the task's tip changed a line outside its lists: refused by the builder and the proof each
    got, why = join("a.sh", P, P, I + "# mine\n", spec)
    expect(got is None and why == "a.sh was changed by the task outside its entries: the task's tip changed lines of this "
           "file outside its lists since the merge base (first at line 2: `# mine`); in a shell file any such line can "
           "change what kind of list L is, so a human joins the entries.", "the tip outside its lists: %r %s" % (got, why))
    expect(any("the task's tip changed lines of this file outside its lists" in w for w in
               proof("a.sh", P, I + "# mine\n", I + "# mine\n", spec, mb_text=P)), "the proof refuses a tip changed outside its lists")
    # a CRLF file: its statement is not read by entry, as before
    got, why = join("a.sh", "L=(x)\r\n", "L=(x y)\r\n", "L=(x a)\r\n", spec)
    expect(got is None and "a carriage return (CR or CRLF line endings) in its statement" in (why or ""), "CRLF: %r %s" % (got, why))
    # what still joins, and round 4's attacks: one bash for all (no associative array in it: the reader)
    texts, own = [], []
    for what, mb, base, tip in JOINS:
        got, why = join("a.sh", mb, base, tip, spec)
        expect(why is None and got, "%s: joined: %s" % (what, why))
        expect(proof("a.sh", base, tip, got, spec, mb_text=mb) == [], "%s: proved" % what)
        texts += [mb, base, tip, got]
    for what, mb, base, tip in OWN:
        got, why = join("a.sh", mb, base, tip, spec)
        own.append((what, got, why))
        texts += [mb, base] + ([tip, got] if got else [])
    held = bash_holds(r, texts)
    if held is None:
        for what, mb, base, tip in JOINS:
            expect("a" in api(r, "items_of")("a.sh", join("a.sh", mb, base, tip, spec)[0], "L")[0].keys(), what)
    else:
        for i, (what, _, _, _) in enumerate(JOINS):
            joined_right(what, held[4 * i:4 * i + 4])
        at = 4 * len(JOINS)
        for what, got, why in own:
            (km, _), (kb, _) = held[at:at + 2]
            expect(km != kb, "round 4, %s: bash gives L the kind %s in the merge base and %s in the base" % (what, km, kb))
            if got:  # an accepted join must still mean what both wrote: with the kinds apart, this fails
                joined_right("round 4, " + what, held[at:at + 4])
            at += 4 if got else 2
    for (what, mb, base, tip), (_, got, why) in zip(OWN, own):
        both_refuse(r, join, proof, spec, "round 4, " + what, mb, base, tip, head="a.sh")
    return "round 3's file in %d forms, round 2's ten, round 1's, %d attacks, %d lines after, %d priced, S and B alone, " \
           "%d joins sourced%s, %d attacks of round 4 refused" % (
               len(R3_FORMS), len(ATTACKS), len(AFTER), len(PRICE), len(JOINS),
               "" if held else " (the reader: no associative array in this bash)", len(OWN))


def a_kind_changed_on_the_base_goes_to_the_human(r):
    join, proof = api(r, "item_join"), api(r, "item_proof")
    spec = ["L:new:item:a"]
    # the reviewer's two cases: an array made associative on the base, and the other way
    for mb, base, tip, naive_, said in (
            ("L=(x)\n", "declare -A L=([x]=1)\n", "L=(x a)\n", "declare -A L=([x]=1 a)\n", KIND_SAID % ("an array", "an associative array")),
            ("declare -A L=([x]=1)\n", "L=(x)\n", "declare -A L=([x]=1 [a]=2)\n", "L=(x [a]=2)\n",
             KIND_SAID % ("an associative array", "an array"))):
        got, why = join("a.sh", mb, base, tip, spec)
        expect(got is None and why and said in why, "the builder refuses a kind changed on the base: %r %s" % (got, why))
        expect(why.startswith("a.sh has the kind of L changed on the base: " + said), "in the builder's own words: %s" % why)
        wrong = proof("a.sh", base, tip, naive_, spec, mb_text=mb)
        expect(any(said in w for w in wrong), "the proof refuses %r by itself: %s" % (naive_, wrong))
    # the proof also reads the kind of the task's tip by itself: a tip that made the array associative is not proved
    wrong = proof("a.sh", "L=(x)\n", "declare -A L=([x]=1 [a]=2)\n", "L=(x [a]=2)\n", spec, mb_text="L=(x)\n")
    expect(any("L is an array in the merge base and an associative array in the task's tip" in w for w in wrong),
           "the proof refuses a tip of another kind: %s" % wrong)
    # every ordered pair of kinds of each language
    expect(sorted((l, a, b) for l, a, b, _ in KIND_TABLE) == sorted((a[0], a[1], b[1]) for a in KIND_LITS for b in KIND_LITS if a[0] == b[0]),
           "the table has every ordered pair of kinds the reader knows")
    hows = {}
    for lang, k1, k2, verdict in KIND_TABLE:
        l1, l2 = (lang, k1), (lang, k2)
        path = KIND_LITS[l1][0]
        mb = kind_text(l1, [kind_entry(l1, "x")])
        base = kind_text(l2, [kind_entry(l2, "x"), kind_entry(l2, "y")])
        tip = kind_text(l1, [kind_entry(l1, "x"), kind_entry(l1, "a")])
        label = "%s: %s in the merge base, %s in the base" % (lang, k1, k2)
        got, why = join(path, mb, base, tip, spec)
        if verdict == "refused":
            said = KIND_SAID % (KIND_LITS[l1][5], KIND_LITS[l2][5])
            expect(got is None and why and said in why, "%s: the builder refuses, naming both kinds: %r %s" % (label, got, why))
            expect(why.startswith("%s has the kind of L changed on the base: %s" % (path, said)), "%s: in the builder's own words: %s" % (label, why))
            # what a builder that kept the base's frame would write: the proof refuses it without the builder
            naive_ = kind_text(l2, [kind_entry(l2, "x"), kind_entry(l2, "y"), kind_entry(l1, "a")])
            wrong = proof(path, base, tip, naive_, spec, mb_text=mb)
            expect(any(said in w for w in wrong), "%s: the proof refuses %r, naming both kinds: %s" % (label, naive_, wrong))
            hows["refused"] = hows.get("refused", 0) + 1
        else:
            # the new entry follows x, the entry before it in the tip, and comes before y, a new one of the base that
            # sorts after it: the builder's rule for two entries new since the merge base
            want = kind_text(l1, [kind_entry(l1, k) for k in ("x", "a", "y")])
            expect(why is None and got == want, "%s: joined:\nwant %r\ngot  %r (%s)" % (label, want, got, why))
            expect(proof(path, base, tip, got, spec, mb_text=mb) == [], "%s: proved" % label)
            how = kind_means(r, l1, got, ("x", "a", "y"))
            hows[how] = hows.get(how, 0) + 1
    # through the real gate: main declared the array associative, the task's entry goes to the human, main unchanged
    res = scene("kind")
    out = res["merge"]
    lines = out.stdout.splitlines()
    expect(out.returncode == 3 and "MERGE_HUMAN HACK-001 | " + REFUSAL in lines, "the merge goes to the human: %s" % (out.stdout + out.stderr))
    expect(any(l == "ITEMS HACK-001: a.sh was not joined: " + S_SAID % "line 1: `declare -A L`" for l in lines),
           "refused by the builder itself, before the proof, by Rule S naming the line: %s" % out.stdout)
    expect(res["main_after"] == res["main_before"] and res["landed"] == "declare -A L\nL=([x]=1)\n", "main is unchanged: %r" % res["landed"])
    forms = kind_forms(r, join, proof, spec)
    s = rule_s(r, join, proof, spec)
    return "the reviewer's cases; %d pairs of kinds: %s; through the gate to the human; %s; %s" % (
        len(KIND_TABLE), ", ".join("%s %d" % kv for kv in sorted(hows.items())), forms, s)


MOVES = [  # the merge base's order, the tip's, the entries the task holds, the entry named as moved
    ("abc", "cab", "abc", "c"),
    ("abc", "bca", "abc", "a"),
    ("abc", "bac", "a", "a"),
    ("abc", "bac", "b", "b"),
    ("abc", "acb", "abc", "b or c"),
    ("ab", "ba", "ab", "a or b"),
    ("uxyz", "xyzu", "xyz", "x, y and z"),
    ("abcde", "baecd", "abcde", "e and a or b"),
    ("abc", "abc", "abc", None),
    ("abc", "ac", "abc", None),
    ("abc", "azbc", "abcz", None),
    # entries it does not hold out of order too (no caller asks then): only the held one is named, when one moved
    ("abh", "hba", "h", "h"),
]


def the_moved_entry_is_the_one_named(r):
    join, items_of, moved_held = api(r, "item_join"), api(r, "items_of"), api(r, "moved_held")
    every = ["L:item:a", "L:item:b", "L:item:c"]
    # the reviewer's case: every entry held, merge base a b c, tip c a b: c moved, not a
    got, why = join("a.py", "L = [a, b, c]\n", "L = [a, b, c]\n", "L = [c, a, b]\n", every)
    expect(got is None and "has the entry c of L moved by the task" in (why or "") and "entry a of" not in why,
           "the builder names c: %r %s" % (got, why))
    errs = api(r, "check_file")("a.py", "L = [a, b, c]\n", "L = [c, a, b]\n", every, [], "HACK-001")
    expect(any("the branch moves the entry c of L" in e for e in errs) and not any("entry a of" in e for e in errs),
           "done names c: %s" % errs)
    for mb, tip, held, want in MOVES:
        a, why_a = items_of("a.py", "L = [%s]\n" % ", ".join(mb), "L")
        b, why_b = items_of("a.py", "L = [%s]\n" % ", ".join(tip), "L")
        expect(not why_a and not why_b, "read: %s %s" % (why_a, why_b))
        said = moved_held(a, b, dict((k, False) for k in held))
        expect(said == want, "merge base %s, tip %s, held %s: want %r, got %r" % (mb, tip, held, want, said))
    # long lists (round 1 of the review: about 1 s for 200 entries, growing as the cube): above 60 entries the sentence
    # is simpler and says so, the refusal is never dropped, and the builder refuses 500 entries in under 5 s
    bound, timed = 5.0, []
    for n, order, want in ((61, "rotate", "k0000 (of 61 entries in both, more than 60: only the held entries that moved "
                                          "for certain are named)"),
                           (500, "rotate", "k0000 (of 500 entries in both, more than 60: only the held entries that "
                                           "moved for certain are named)"),
                           (500, "reverse", "k0000, k0001, k0002, k0003, k0004, k0005, k0006, k0007 or one of 492 more "
                                            "(of 500 entries in both, more than 60: the entries whose order the task "
                                            "changed, not which of them moved)"),
                           (700, "swap", "k0000 or k0001 (of 700 entries in both, more than 60: the entries whose order "
                                         "the task changed, not which of them moved)")):
        keys = ["k%04d" % i for i in range(n)]
        tip = {"rotate": keys[1:] + keys[:1], "reverse": keys[::-1], "swap": [keys[1], keys[0]] + keys[2:]}[order]
        started = time.monotonic()
        got, why = join("a.py", "L = [%s]\n" % ", ".join(keys), "L = [%s]\n" % ", ".join(keys), "L = [%s]\n" % ", ".join(tip),
                        ["L:item:%s" % k for k in keys])
        secs = time.monotonic() - started
        expect(got is None and "has the entry %s of L moved by the task" % want in (why or ""),
               "%d entries, %s: refused, naming %r: %r %s" % (n, order, want, got, (why or "")[:400]))
        expect(secs < bound, "%d entries, %s: refused in %.2f s, more than %.0f s" % (n, order, secs, bound))
        timed.append("%d %s %.2f s" % (n, order, secs))
    return "the reviewer's case at the join and at done; %d orders; long lists under %.0f s (%s)" % (
        len(MOVES), bound, ", ".join(timed))


TESTS = [
    the_listing_names_constants_and_entries,
    two_tasks_add_to_one_list,
    an_entry_is_held_by_its_key,
    the_same_key_twice_is_refused,
    a_list_that_cannot_be_read_is_taken_whole,
    a_join_that_is_not_proved_goes_to_the_human,
    the_order_of_the_base_is_kept,
    every_order_of_merge_gives_the_same_file,
    a_kind_changed_on_the_base_goes_to_the_human,
    the_moved_entry_is_the_one_named,
]
NEEDS = {"two_tasks_add_to_one_list": ("py", "js", "sh"), "a_join_that_is_not_proved_goes_to_the_human": ("human", "set")}
NEEDS["a_kind_changed_on_the_base_goes_to_the_human"] = ("kind",)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    if not tests:
        print("no test named %s" % args.case)
        return 2
    scenes = sorted({s for t in tests for s in NEEDS.get(t.__name__, ())})
    with tempfile.TemporaryDirectory(prefix="uak-item-merge-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        harness(r)

        def build(name):
            started = time.monotonic()
            try:
                _results[name] = run_scene(r, name)
            except Exception as exc:  # noqa: BLE001
                _results[name] = exc
            return name, time.monotonic() - started

        def one_test(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for name, secs in pool.map(build, scenes):
                print("scene %s %.1fs" % (name, secs), flush=True)
            results = list(pool.map(one_test, tests))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("ITEM_MERGE_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
