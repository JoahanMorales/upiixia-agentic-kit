#!/usr/bin/env python3
"""UAK-207: the read footprint. A task may carry `Reads:` next to `Paths:` (files or regions `PATH#NAME` it depends on and
does not change); `uak done`, `uak status --task` and the merge gate say when one of them changed, and by whom.

  reads_never_block_a_claim                 two tasks read a region a third one writes: all three claim, and a
                                            fourth writes it later while both readers are live
  a_missing_read_region_is_refused_at_plan  a read region the base lacks, a `new:` read, a file with no parser, an
                                            escaping path: refused at plan --check; a good one publishes, status shows
                                            it once (not as a criterion) and lint has nothing to say about it
  done_reports_a_read_region_that_changed   READ-CHANGED with the command that shows it, a deleted region is a change,
                                            an unchanged file is silent; the hand-in is not refused and its record and
                                            worklog list them; status --task said the same before; ten regions are cheap
  done_names_who_changed_it                 the task whose merge changed it, a commit no task merged (said as such), and
                                            two tasks when two merges changed it
  the_gate_records_reads_changed_after_approval   a region changed after the approval: Reads-Changed in the record of
                                            the merge, one message to the reviewer and one to the author
  the_merge_is_not_refused                  that merge lands, smoke and Verify ran on the merged result
  undeclared_reads_are_suggested            a diff that calls functions outside its Paths and Reads: at most five
                                            READS? lines, never a declared one; Python here, shell and JavaScript too;
                                            the task is not changed
  a_task_without_reads_is_unchanged         no READ line, no new record field, no message, regions.py never started

Real Git, real `uak` (claims review mode) on local bare remotes. Standard library only.
Run: python3 kit/.uak/tests/test_read_footprint.py [--case NAME]."""
import argparse
import concurrent.futures
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402
from test_region_claims import PR, PROJECT, both, claim, field, py_shim, uak, write  # noqa: E402

LIB = '''"""Shared library."""


def helper():
    return "helper"


def stable():
    return "stable"


def gone():
    return "gone"


def other():
    return "other"
'''
MORE = "".join('def extra%d():\n    return %d\n\n\n' % (i, i) for i in range(1, 7))
CORE = '''"""Fixture module."""


def alpha():
    return "alpha"


def beta():
    return "beta"
'''
SMOKE = ("#!/usr/bin/env bash\nset -eu\ncd \"$(dirname \"$0\")/../..\"\nbash -n .uak/bin/uak\n"
         "python3 -c 'import ast; ast.parse(open(\"app/core.py\").read())' 2>/dev/null || "
         "python -c 'import ast; ast.parse(open(\"app/core.py\").read())'\necho FIXTURE_PRODUCT_PASS\n")
READS2 = "app/lib.py#helper, app/lib.py#stable, #gone, app/data.txt"
PATHS = {"HACK-001": "app/lib.py#helper",
         "HACK-002": "app/core.py#alpha\n- **Reads:** " + READS2,
         "HACK-003": "app/core.py#beta\n- **Reads:** app/lib.py#helper",
         "HACK-004": "src/four.txt",
         "HACK-005": "app/lib.py#helper"}
VERIFY = {"HACK-001": "grep -q ready-helper app/lib.py", "HACK-002": "grep -q ready-alpha app/core.py",
          "HACK-003": "grep -q ready-beta app/core.py", "HACK-004": "grep -q ready-four src/four.txt",
          "HACK-005": "grep -q ready-helper-2 app/lib.py"}
ALPHA = ('def alpha():\n    helper()\n    other()\n    extra1(); extra2(); extra3()\n    extra4(); extra5(); extra6()\n'
         '    return "ready-alpha"\n')

_lock = threading.Lock()
_results = {}


def regions_py(r, *args):
    return subprocess.run([sys.executable, str(r.package / ".uak/bin/lib/regions.py"), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)


def lines_with(text, prefix):
    return [l for l in text.splitlines() if l.startswith(prefix)]


def commit_push(r, wt, branch, files, message):
    for rel, text in files.items():
        write(wt, rel, text)
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-q", "-m", message)
    r.g(wt, "push", "-q", "origin", branch)
    return r.g(wt, "rev-parse", "HEAD").stdout.strip()


def sync(r, wt):
    r.g(wt, "fetch", "-q", "origin", "main")
    r.g(wt, "merge", "-q", "--no-edit", "origin/main")


def fixture(r):
    f = r.fixture("rf-reads", paths=PATHS, count=5)
    text = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    parts = text.split("## ")
    for i, part in enumerate(parts):
        for t, v in VERIFY.items():
            if part.startswith(t + " "):
                parts[i] = part.replace(".uak/bin/smoke --package-only", v)
    (f.seed / ".uak/TASKS.md").write_text("## ".join(parts), encoding="utf-8")
    (f.seed / ".uak/PROJECT.md").write_text(PROJECT, encoding="utf-8")
    (f.seed / ".uak/bin/smoke").write_text(SMOKE, encoding="utf-8", newline="\n")
    for rel, data in (("app/lib.py", LIB), ("app/more.py", MORE), ("app/core.py", CORE), ("app/data.txt", "data\n"),
                      ("src/four.txt", "four\n")):
        write(f.seed, rel, data)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-q", "-m", "Configure the fixture")
    r.g(f.seed, "push", "-q", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "-q", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    judge(f)
    return f


def land(r, f, index, task, files, now, pre_sync=False):
    """Claim (if needed), commit, done, approve, merge: the task is INTEGRATED."""
    if pre_sync:
        sync(r, f.worktrees[index])
    out = claim(r, f, index, task, now=now)
    expect(out.returncode == 0, "claim %s: %s" % (task, both(out)))
    tip = commit_push(r, f.worktrees[index], f.branches[index], files, "Implement " + task)
    done = uak(r, f, index, "done", task, "--pr", PR, "--evidence", "Fixture acceptance", now=now + 10)
    expect(done.returncode == 0, "done %s: %s" % (task, both(done)))
    approve(f, task, tip, now=now + 20)
    m = uak(r, f, index, "merge", task, now=now + 30)
    expect(m.returncode == 0 and "OK merge " + task in m.stdout, "merge %s: %s" % (task, both(m)))
    return tip


def scene_reads(r):
    f = fixture(r)
    res = {"f": f}
    # Two readers and a writer of app/lib.py#helper, claimed side by side.
    res["c1"] = claim(r, f, 0, "HACK-001", now=1000000)
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000001)
    res["c3"] = claim(r, f, 2, "HACK-003", now=1000002)
    res["base2"] = field(f.show("tasks/HACK-002.md"), "Task-Base")
    helper1 = LIB.replace('return "helper"', 'return "ready-helper"')
    tip1 = commit_push(r, f.worktrees[0], f.branches[0], {"app/lib.py": helper1}, "Implement HACK-001")
    d1 = uak(r, f, 0, "done", "HACK-001", "--pr", PR, "--evidence", "Fixture acceptance", now=1000010)
    expect(d1.returncode == 0, "done HACK-001: " + both(d1))
    approve(f, "HACK-001", tip1, now=1000020)
    res["m1"] = uak(r, f, 0, "merge", "HACK-001", now=1000030)
    expect(res["m1"].returncode == 0, "merge HACK-001: " + both(res["m1"]))
    # A direct push to main (no task): stable changes, gone is deleted.
    r.g(f.seed, "pull", "-q", "--no-rebase", "origin", "main")
    lib = (f.seed / "app/lib.py").read_text(encoding="utf-8")
    lib = lib.replace('return "stable"', 'return "stable-2"').replace('def gone():\n    return "gone"\n\n\n', "")
    write(f.seed, "app/lib.py", lib)
    r.g(f.seed, "commit", "-q", "-am", "Direct push")
    r.g(f.seed, "push", "-q", "origin", "main")
    res["direct"] = r.g(f.seed, "rev-parse", "HEAD").stdout.strip()
    res["status2"] = uak(r, f, 1, "status", "--task", "HACK-002", now=1000040)
    # The reader syncs, calls helper (declared) and seven functions it did not declare, and hands in.
    wt2 = f.worktrees[1]
    sync(r, wt2)
    core = CORE.replace('def alpha():\n    return "alpha"\n', ALPHA)
    tip2 = commit_push(r, wt2, f.branches[1], {"app/core.py": core}, "Implement HACK-002")
    res["done2"] = uak(r, f, 1, "done", "HACK-002", "--pr", PR, "--evidence", "Fixture acceptance", now=1000050)
    res["rec2_done"] = f.show("tasks/HACK-002.md")
    res["wl2"] = f.show(f.worklog("HACK-002"))
    res["backlog_paths2"] = uak(r, f, 1, "status", "--task", "HACK-002", now=1000055).stdout
    approve(f, "HACK-002", tip2, now=1000060)
    # After the approval another task changes helper again, while both readers are live.
    sync(r, f.worktrees[3])
    res["c5"] = claim(r, f, 3, "HACK-005", now=1000070)
    expect(res["c5"].returncode == 0, "claim HACK-005: " + both(res["c5"]))
    tip5 = commit_push(r, f.worktrees[3], f.branches[3],
                       {"app/lib.py": (f.worktrees[3] / "app/lib.py").read_text(encoding="utf-8").replace("ready-helper", "ready-helper-2")},
                       "Implement HACK-005")
    d5 = uak(r, f, 3, "done", "HACK-005", "--pr", PR, "--evidence", "Fixture acceptance", now=1000080)
    expect(d5.returncode == 0, "done HACK-005: " + both(d5))
    approve(f, "HACK-005", tip5, now=1000090)
    m5 = uak(r, f, 3, "merge", "HACK-005", now=1000100)
    expect(m5.returncode == 0, "merge HACK-005: " + both(m5))
    # The gate lands HACK-002 on a base whose helper changed after the approval.
    res["m2"] = uak(r, f, 1, "merge", "HACK-002", now=1000200)
    res["rec2"] = f.show("tasks/HACK-002.md")
    res["main_core"] = r.g(f.remote, "show", "main:app/core.py").stdout
    res["main_lib"] = r.g(f.remote, "show", "main:app/lib.py").stdout
    res["main_head"] = r.g(f.remote, "rev-parse", "main").stdout.strip()
    # The second reader never synced: helper was changed by two merges since its claim.
    tip3 = commit_push(r, f.worktrees[2], f.branches[2], {"app/core.py": CORE.replace('return "beta"', 'return "ready-beta"')},
                       "Implement HACK-003")
    res["done3"] = uak(r, f, 2, "done", "HACK-003", "--pr", PR, "--evidence", "Fixture acceptance", now=1000300)
    # A task with no Reads, with the python shim: nothing of this starts regions.py.
    shim, log = py_shim(r)
    res["c4"] = claim(r, f, 4, "HACK-004", now=1000400, env=shim)
    tip4 = commit_push(r, f.worktrees[4], f.branches[4], {"src/four.txt": "ready-four\n"}, "Implement HACK-004")
    res["done4"] = uak(r, f, 4, "done", "HACK-004", "--pr", PR, "--evidence", "Fixture acceptance", now=1000410, env=shim)
    res["status4"] = uak(r, f, 4, "status", "--task", "HACK-004", now=1000415, env=shim)
    res["shim_log"] = log.read_text(encoding="utf-8") if log.exists() else ""
    approve(f, "HACK-004", tip4, now=1000420)
    res["m4"] = uak(r, f, 4, "merge", "HACK-004", now=1000430)
    res["rec4"] = f.show("tasks/HACK-004.md")
    res["wl4"] = f.show(f.worklog("HACK-004"))
    res["log"] = f.show("inbox/log.md")
    res["merges"] = {t: field(f.show("tasks/%s.md" % t), "Merge-Commit") for t in ("HACK-001", "HACK-005")}
    # Ten read regions between the claim base and main now, timed (the cost criterion: 300 ms).
    specs = r.scratch / "ten-specs"
    specs.write_text("".join("%s\t%s\n" % p for p in (
        ("app/lib.py", "helper"), ("app/lib.py", "stable"), ("app/lib.py", "other"), ("app/core.py", "beta"),
        *(("app/more.py", "extra%d" % i) for i in range(1, 7)))), encoding="utf-8", newline="\n")
    merges = r.scratch / "ten-merges"
    merges.write_text("", encoding="utf-8")
    best = None
    for _ in range(3):
        started = time.monotonic()
        out = regions_py(r, "reads", "--repo", f.remote.as_posix(), "--old", res["base2"], "--new", "main",
                         "--specs", specs.as_posix(), "--merges", merges.as_posix())
        took = time.monotonic() - started
        best = took if best is None else min(best, took)
    res["ten"] = (out, best)
    return res


def scene_plan(r):
    f = r.fixture("rf-plan", paths={"HACK-001": "app/lib.py#helper"}, count=1)
    (f.seed / ".uak/PROJECT.md").write_text(PROJECT, encoding="utf-8")
    for rel, data in (("app/lib.py", LIB), ("app/data.txt", "data\n"), ("notes.md", "# Notes\n")):
        write(f.seed, rel, data)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-q", "-m", "Configure the fixture")
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(f.worktrees[0], "fetch", "-q", "origin", "main")
    r.g(f.worktrees[0], "merge", "-q", "--ff-only", "origin/main")
    res = {"f": f}

    def task(tid, reads):
        return ("## %s — a task\n\n- **Priority:** P1\n- **Paths:** src/%s.txt\n- **Reads:** %s\n- **Depends on:** None\n"
                "- **Verify:** .uak/bin/smoke --package-only\n- **Acceptance:** something checkable\n\n" % (tid, tid.lower(), reads))

    def plan(body, *flags, now):
        path = f.worktrees[0] / ("plan-%d.md" % time.monotonic_ns())
        path.write_text("# Wave\n\n" + body, encoding="utf-8")
        return uak(r, f, 0, "plan", path.as_posix(), *flags, now=now, env={"UAK_HUMAN": "joahan"})

    res["bad"] = plan(task("HACK-020", "app/lib.py#nope") + task("HACK-021", "app/lib.py#new:thing") +
                      task("HACK-022", "notes.md#intro") + task("HACK-023", "../escape.py#x"), "--check", now=1000100)
    res["good"] = plan(task("HACK-024", "app/lib.py#helper, app/data.txt"), now=1000110)
    res["status24"] = uak(r, f, 0, "status", "--task", "HACK-024", now=1000120)
    res["claim24"] = uak(r, f, 0, "claim", "HACK-001", "--branch", f.branches[0], "--worktree", f.worktrees[0].as_posix(),
                         "--next", "Implement it", now=1000130)
    res["lint"] = uak(r, f, 0, "lint", now=1000140)
    return res


def scene_suggest(r):
    """regions.py suggest on a scratch repository: shell and JavaScript callers inside their own regions."""
    repo = r.scratch / "suggest"
    repo.mkdir()
    r.g(repo, "init", "-q")
    r.g(repo, "config", "user.name", "Fixture")
    r.g(repo, "config", "user.email", "fixture@example.invalid")
    files = {"lib.sh": "sh_helper() {\n  echo help\n}\nsh_other() {\n  echo other\n}\n",
             "lib.js": "function jsHelper() {\n  return 1;\n}\nconst jsArrow = (x) => x;\n",
             "main.sh": "main_fn() {\n  echo main\n}\n",
             "main.js": "function run() {\n  return 0;\n}\n"}
    for rel, text in files.items():
        write(repo, rel, text)
    r.g(repo, "add", "-A")
    r.g(repo, "commit", "-q", "-m", "base")
    old = r.g(repo, "rev-parse", "HEAD").stdout.strip()
    write(repo, "main.sh", "main_fn() {\n  sh_helper\n  sh_other x\n}\n")
    write(repo, "main.js", "function run() {\n  return jsHelper() + jsArrow(2);\n}\n")
    r.g(repo, "commit", "-q", "-am", "calls")
    new = r.g(repo, "rev-parse", "HEAD").stdout.strip()
    ff = r.scratch / "suggest-files"
    ff.write_text("main.sh\tmain.sh\nmain.js\tmain.js\n", encoding="utf-8", newline="\n")
    sp = r.scratch / "suggest-specs"
    sp.write_text("self\tmain.sh\tmain_fn\nself\tmain.js\trun\nheld\tlib.sh\tsh_other\n", encoding="utf-8", newline="\n")
    return {"out": regions_py(r, "suggest", "--repo", repo.as_posix(), "--old", old, "--new", new,
                              "--files", ff.as_posix(), "--specs", sp.as_posix())}


def scene_edges(r):
    """regions.py reads on a scratch repository: what "changed" means at its edges."""
    repo = r.scratch / "edges"
    repo.mkdir()
    r.g(repo, "init", "-q")
    r.g(repo, "config", "user.name", "Fixture")
    r.g(repo, "config", "user.email", "fixture@example.invalid")
    r.g(repo, "config", "core.autocrlf", "false")
    revs = {}

    def commit(key, data):
        if data is None:
            r.g(repo, "rm", "-q", "lib.py")
        else:
            write(repo, "lib.py", data)
            r.g(repo, "add", "-A")
        r.g(repo, "commit", "-q", "--allow-empty", "-m", key)
        revs[key] = r.g(repo, "rev-parse", "HEAD").stdout.strip()

    v1 = LIB.encode()
    commit("v1", v1)
    commit("moved", v1.replace(b'def other():\n    return "other"\n', b"").replace(b'def helper():', b'def other():\n    return "other"\n\n\ndef helper():'))
    commit("crlf", v1.replace(b'def helper():\n    return "helper"\n', b'def helper():\r\n    return "helper"\r\n'))
    commit("broken", v1 + b"def broken(:\n")
    commit("deleted", None)
    r.g(repo, "checkout", "-q", "--orphan", "other-root")
    commit("orphan", v1)
    specs = r.scratch / "edges-specs"
    specs.write_text("lib.py\thelper\nlib.py\tother\n", encoding="utf-8", newline="\n")
    merges = r.scratch / "edges-merges"
    merges.write_text("", encoding="utf-8")

    def reads(old, new):
        return regions_py(r, "reads", "--repo", repo.as_posix(), "--old", old, "--new", new, "--specs", specs.as_posix(),
                          "--merges", merges.as_posix())
    v = revs["v1"]
    return {"moved": reads(v, revs["moved"]), "crlf": reads(v, revs["crlf"]), "broken": reads(v, revs["broken"]),
            "deleted": reads(v, revs["deleted"]), "orphan": reads(v, revs["orphan"]),
            "missing": reads("0" * 40, revs["moved"]), "option": reads("--output=x", revs["moved"])}


SCENES = {"reads": scene_reads, "plan": scene_plan, "suggest": scene_suggest, "edges": scene_edges}


def scene(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:3000]))
    return res


# ---------------------------------------------------------------- tests

def reads_never_block_a_claim(r):
    res = scene("reads")
    for k in ("c1", "c2", "c3", "c5"):
        out = res[k]
        expect(out.returncode == 0, "%s refused: %s" % (k, both(out)))
        expect("overlap" not in both(out).lower(), "%s speaks of an overlap: %s" % (k, both(out)))
    p = scene("plan")
    expect(p["claim24"].returncode == 0, "the writer of a region a published task reads was refused: " + both(p["claim24"]))
    return "two readers and two writers of app/lib.py#helper claimed"


def a_missing_read_region_is_refused_at_plan(r):
    p = scene("plan")
    bad = both(p["bad"])
    expect(p["bad"].returncode != 0, "a plan with bad Reads passed --check: " + bad)
    expect("app/lib.py#nope" in bad and "Reads" in bad and "has no region nope in the base" in bad,
           "the missing read region is not named as a Reads problem: " + bad)
    expect("helper" in bad, "the refusal does not list the names the file has: " + bad)
    expect("HACK-021" in bad and "new:thing" in bad, "a new: read was not refused: " + bad)
    expect("notes.md#intro" in bad and "no parser" in bad, "a function read in a file with no parser was not refused: " + bad)
    expect("HACK-023" in bad, "an escaping Reads path was not refused: " + bad)
    expect(p["good"].returncode == 0, "a plan with good Reads was refused: " + both(p["good"]))
    st = p["status24"].stdout
    expect(st.count("Reads: app/lib.py#helper, app/data.txt") == 1,
           "status --task does not show Reads once (a field, not a criterion): " + st)
    lint = both(p["lint"])
    expect("Reads" not in lint and "HACK-024" not in lint, "lint complains about the Reads field: " + lint)
    return "missing, new:, no parser and escaping reads refused; a good one published"


def done_reports_a_read_region_that_changed(r):
    res = scene("reads")
    out = both(res["done2"])
    expect(res["done2"].returncode == 0, "a hand-in with changed reads was refused: " + out)
    expect("State: REVIEW" in res["rec2_done"], "HACK-002 did not reach REVIEW: " + res["rec2_done"])
    changed = lines_with(res["done2"].stdout, "READ-CHANGED ")
    names = sorted(l.split()[1] for l in changed)
    expect(names == ["app/lib.py#gone", "app/lib.py#helper", "app/lib.py#stable"],
           "done does not report exactly helper, stable and gone: %r\n%s" % (names, out))
    for l in changed:
        expect(re.search(r"git diff [0-9a-f]{12} [0-9a-f]{12} -- 'app/lib\.py'", l), "no command that shows the change: " + l)
    gone = [l for l in changed if "#gone" in l][0]
    expect("no longer" in gone, "a deleted region is not said to be gone: " + gone)
    expect("data.txt" not in out, "an unchanged read file was reported: " + out)
    rec = field(res["rec2_done"], "Reads-Changed-Since-Claim")
    for n in ("app/lib.py#helper", "app/lib.py#stable", "app/lib.py#gone"):
        expect(n in rec, "the record of the hand-in does not list %s: %s" % (n, res["rec2_done"]))
    expect(re.search(r"done; .*reads changed: .*app/lib\.py#helper", res["wl2"]), "the worklog's done event does not list them: " + res["wl2"])
    st = lines_with(res["status2"].stdout, "READ-CHANGED ")
    expect(sorted(l.split()[1] for l in st) == names, "status --task did not show the same: " + both(res["status2"]))
    expect("Reads: " + READS2 in res["status2"].stdout, "status --task does not show the task's Reads: " + res["status2"].stdout)
    e = scene("edges")
    for k, out in e.items():
        expect(out.returncode == 0 and not out.stderr.strip(), "edges %s: regions.py failed: %s%s" % (k, out.stdout, out.stderr))
    expect(e["moved"].stdout == "", "a region moved but identical was reported: " + e["moved"].stdout)
    expect([l.split()[1] for l in lines_with(e["crlf"].stdout, "READ-CHANGED ")] == ["lib.py#helper"],
           "a line-ending change is not a change of that region only: " + e["crlf"].stdout)
    expect(len(lines_with(e["broken"].stdout, "READ-UNKNOWN ")) == 2 and "does not parse" in e["broken"].stdout
           and "READ-CHANGED" not in e["broken"].stdout, "a version that does not parse is not unknown: " + e["broken"].stdout)
    expect(len(lines_with(e["deleted"].stdout, "READ-CHANGED ")) == 2 and "the file is no longer in the base" in e["deleted"].stdout,
           "a deleted file is not a change: " + e["deleted"].stdout)
    for k, why in (("orphan", "not an ancestor"), ("missing", "not in this repository"), ("option", "is not known")):
        got = e[k].stdout
        expect(len(lines_with(got, "READ-UNKNOWN ")) == 2 and why in got and "READ-CHANGED" not in got,
               "%s base: not two READ-UNKNOWN lines saying %r: %s" % (k, why, got))
    ten, took = res["ten"]
    expect(ten.returncode == 0, "regions.py reads failed on ten regions: " + ten.stdout + ten.stderr)
    expect(sorted(l.split()[1] for l in lines_with(ten.stdout, "READ-CHANGED ")) == ["app/lib.py#helper", "app/lib.py#stable"],
           "ten regions: not exactly helper and stable changed: " + ten.stdout + ten.stderr)
    expect(not lines_with(ten.stdout, "READ-UNKNOWN"), "ten regions: an unknown: " + ten.stdout)
    limit = 1.5 if os.name == "nt" else 0.3
    expect(took < limit, "ten read regions took %.3f s (limit %.1f s)" % (took, limit))
    return "helper, stable and gone reported; ten regions in %.0f ms" % (took * 1000)


def done_names_who_changed_it(r):
    res = scene("reads")
    changed = {l.split()[1]: l for l in lines_with(res["done2"].stdout, "READ-CHANGED ")}
    expect(" by HACK-001 (agent-1) " in changed.get("app/lib.py#helper", ""), "helper not attributed to HACK-001: %r" % changed)
    direct = res["direct"][:12]
    for n in ("app/lib.py#stable", "app/lib.py#gone"):
        l = changed.get(n, "")
        expect(direct in l and "no task" in l and "HACK-" not in l.split(" · ")[0],
               "%s: the direct push is not said to be a commit no task merged: %s" % (n, l))
    three = [l for l in lines_with(res["done3"].stdout, "READ-CHANGED ") if "#helper" in l]
    expect(res["done3"].returncode == 0, "done HACK-003 refused: " + both(res["done3"]))
    expect(len(three) == 1 and " by HACK-001 (agent-1), HACK-005 (agent-4) " in three[0],
           "two merges that changed helper are not both named: %r\n%s" % (three, both(res["done3"])))
    return "HACK-001, a direct push and two tasks named"


def the_gate_records_reads_changed_after_approval(r):
    res = scene("reads")
    rec = res["rec2"]
    rc = field(rec, "Reads-Changed")
    expect("app/lib.py#helper by HACK-005 (agent-4)" in rc, "no Reads-Changed for helper by HACK-005: " + rec)
    expect("stable" not in rc, "Reads-Changed lists a change the reviewed code already had: " + rc)
    # gone was deleted before the code was reviewed: in neither base now, so it can only be unknown, never silent.
    expect("unknown: app/lib.py#gone: has no region gone in either base" in rc, "a read that names nothing is silent: " + rc)
    msgs = [l for l in res["log"].splitlines() if l.startswith("- ") and "| HACK-002 |" in l and "READ-CHANGED" in l]
    to = sorted(l.split(" | ")[3] for l in msgs)
    expect(to == ["agent:agent-2", "agent:judge"], "not one message to the reviewer and one to the author: %r\n%s" % (to, "\n".join(msgs)))
    for l in msgs:
        expect("app/lib.py#helper" in l and "HACK-005" in l, "the message does not say what changed: " + l)
    return "Reads-Changed recorded; one message each"


def the_merge_is_not_refused(r):
    res = scene("reads")
    m = res["m2"]
    expect(m.returncode == 0 and "OK merge HACK-002 | INTEGRATED" in m.stdout, "the merge was refused: " + both(m))
    expect(field(res["rec2"], "State") == "INTEGRATED", "HACK-002 is not INTEGRATED: " + res["rec2"])
    expect(field(res["rec2"], "Smoke"), "no smoke on the merged result: " + res["rec2"])
    expect("ready-alpha" in res["main_core"] and "ready-helper-2" in res["main_lib"], "main lacks the merged result")
    return "landed with smoke and Verify"


def undeclared_reads_are_suggested(r):
    res = scene("reads")
    sug = lines_with(res["done2"].stdout, "READS? ")
    names = [l.split()[1] for l in sug]
    expect(names == ["app/lib.py#other", "app/more.py#extra1", "app/more.py#extra2", "app/more.py#extra3", "app/more.py#extra4"],
           "not the first five undeclared functions: %r\n%s" % (names, both(res["done2"])))
    expect("Reads: " + READS2 in res["backlog_paths2"] and "Paths: app/core.py#alpha" in res["backlog_paths2"],
           "the task was changed: " + res["backlog_paths2"])
    s = scene("suggest")["out"]
    got = [l.split()[1] for l in lines_with(s.stdout, "READS? ")]
    expect(s.returncode == 0 and got == ["lib.sh#sh_helper", "lib.js#jsHelper", "lib.js#jsArrow"],
           "shell and JavaScript calls not suggested (or a held one was): %r\n%s%s" % (got, s.stdout, s.stderr))
    return "five Python suggestions; shell and JavaScript found"


def a_task_without_reads_is_unchanged(r):
    res = scene("reads")
    for k in ("c4", "done4", "status4", "m4"):
        out = both(res[k])
        expect(res[k].returncode == 0, "%s failed: %s" % (k, out))
        expect("READ" not in out and "Reads" not in out, "%s mentions reads: %s" % (k, out))
    expect("Reads" not in res["rec4"], "the record of a task with no Reads has a Reads field: " + res["rec4"])
    expect("reads" not in res["wl4"].lower(), "the worklog of a task with no Reads mentions reads: " + res["wl4"])
    starts = [l.split() for l in res["shim_log"].splitlines() if "regions.py" in l]
    expect(not [a for a in starts if "reads" in a], "a task with no Reads started the check of Reads: " + res["shim_log"])
    expect(all("written" in a for a in starts), "a task with no Reads started regions.py for more than written: " + res["shim_log"])
    msgs = [l for l in res["log"].splitlines() if "| HACK-004 |" in l and "READ" in l]
    expect(not msgs, "messages about reads for a task with no Reads: %r" % msgs)
    return "no line, field, message or regions.py"


TESTS = [reads_never_block_a_claim, a_missing_read_region_is_refused_at_plan, done_reports_a_read_region_that_changed,
         done_names_who_changed_it, the_gate_records_reads_changed_after_approval, the_merge_is_not_refused,
         undeclared_reads_are_suggested, a_task_without_reads_is_unchanged]
NEEDS = {"reads_never_block_a_claim": ("reads", "plan"), "a_missing_read_region_is_refused_at_plan": ("plan",),
         "done_reports_a_read_region_that_changed": ("reads", "edges"), "done_names_who_changed_it": ("reads",),
         "the_gate_records_reads_changed_after_approval": ("reads",), "the_merge_is_not_refused": ("reads",),
         "undeclared_reads_are_suggested": ("reads", "suggest"), "a_task_without_reads_is_unchanged": ("reads",)}


def rmtree(path):
    """Windows: a file Git left read-only, or one a process still holds for a moment, must not fail the run."""
    def onerror(func, p, _):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    for _ in range(3):
        shutil.rmtree(path, onerror=onerror)
        if not os.path.exists(path):
            return
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]})
    tmp = tempfile.mkdtemp(prefix="uak-read-footprint-")
    try:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def build(name):
            started = time.monotonic()
            try:
                _results[name] = SCENES[name](r)
            except Exception as exc:  # noqa: BLE001
                _results[name] = exc
            return name, time.monotonic() - started

        def one_test(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:3000]

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for name, secs in pool.map(build, scenes):
                print("scene %s %.1fs" % (name, secs), flush=True)
            results = list(pool.map(one_test, tests))
    finally:
        rmtree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("READ_FOOTPRINT_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
