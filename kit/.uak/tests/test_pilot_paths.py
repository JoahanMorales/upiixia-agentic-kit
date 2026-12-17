#!/usr/bin/env python3
"""UAK-340: `Pilot-Paths:` in .uak/PROJECT.md keeps the plan and the claims inside one part of an existing repository until
a human widens it. A comma-separated list in the syntax of Paths (folders end in `/`); `-` or no key is the whole repository.

  a_task_outside_the_pilot_fails_the_plan_check  `plan FILE --check` with `Pilot-Paths: server/`: a task on server/a.js, one on
                                           a region of a file inside and one on a folder inside pass; web/b.js, a folder that
                                           only starts with the pilot's name (serverx/), the whole repository and one outside
                                           entry among inside ones fail, each with the sentence naming the task, the path and
                                           the pilot; the publish of the same file is refused and writes nothing
  amend_cannot_leave_the_pilot             `--amend` (and `--amend --check`) adding web/b.js to a published task is refused
                                           with the sentence and writes nothing; an amend that stays inside passes
  claim_refuses_outside_the_pilot          a task published before the pilot was set, on web/, is refused at claim (code
                                           outside-pilot, the sentence); one inside the pilot is claimed
  extend_refuses_outside_the_pilot         `extend` to web/b.js is refused (code outside-pilot) and writes nothing; one to a
                                           file inside the pilot is added
  no_pilot_is_the_whole_repository         `Pilot-Paths: -`, `-` and a tab, and no key: plan --check, claim and extend let web/
                                           through (one board, the value changed by the human's commit between them)
  a_pilot_that_cannot_be_used_stops_every_caller  values the pilot cannot use (wrapped in quotes, a comment, a blank, empty,
                                           a folder the base lacks) stop plan --check, the publish, the claim and extend with
                                           ONE sentence that quotes the value as written, a plain conflict (never
                                           outside-pilot) and never "outside"; values that read cleanly pass
  a_task_entry_is_shown_as_written         task entries Paths reads as nothing (`..`, a root path, `**/a.js`) are refused at
                                           check, publish and amend with the entry as written; an outside entry is shown as
                                           written with "(read as X)" when that differs; an entry with a tab inside a name is
                                           refused at check and amend, with and without a pilot
  the_pilot_table                          the engine's own plan_pilot_check on 57 PROJECT.md lines (a scratch base, no
                                           board): each accepted (whole repository, or a list with server/a.js inside or
                                           outside) or refused with its exact reason, and the exact sentence every caller says
  task_entries_as_written                  plan_pilot_check on Paths written in a plan file: the entry as written, its
                                           reading when it differs (`**` dropped by the plan reader, case, braces, a note)
  no_pilot_starts_no_process               no key, `-` or `-` and a tab: plan_pilot_check, plan_regions_check and check_pilot
                                           run with PATH emptied and under `set -x` with $BASH_SUBSHELL in PS4: no command is
                                           missing and no line runs in a subshell, for 1 and for 4 tasks
  every_refusal_says_outside_only_when_outside  (run last, over what the cases above saw) every refusal of a task that is
                                           inside the pilot, or of a pilot that cannot be used, holds no "outside"

Real Git, real `uak` on local bare remotes (the way test_region_claims and test_extend make them) for the end-to-end cases;
the tables source the engine's libraries in one bash. Standard library only.
Run: python3 kit/.uak/tests/test_pilot_paths.py [--case NAME] [--package KIT]."""
import argparse
import concurrent.futures
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Runner, expect, resolve_binary  # noqa: E402
from test_region_claims import CORE, PROJECT, board, both, plan, plan_task, rmtree, uak  # noqa: E402

PILOT = "server/"
WHY = "the fix needs one more file"
FILES = {"server/a.js": "a\n", "server/core.py": CORE, "server/extra.js": "e\n", "web/b.js": "b\n", "serverx/c.js": "c\n"}
HUMAN_FIX = "A human fixes it there, or sets it to - for the whole repository."

# Every refusal a case saw, with whether the task it names is in fact inside the pilot (or the pilot cannot be used):
# (case, text, inside). The last check walks them all.
SEEN = []
_seen_lock = threading.Lock()


def saw(case, text, inside):
    with _seen_lock:
        SEEN.append((case, text, inside))


def sentence(task, path, pilot=PILOT):
    return "%s writes %s, outside Pilot-Paths (%s): keep it inside, or a human widens Pilot-Paths in .uak/PROJECT.md" % (task, path, pilot)


def unusable(task, raw, why):
    return '%s cannot be checked against Pilot-Paths in .uak/PROJECT.md ("%s"): %s. %s' % (task, raw, why, HUMAN_FIX)


def project(pilot):
    return PROJECT if pilot is None else PROJECT + "Pilot-Paths: %s\n" % pilot


def make(r, name, pilot, paths=None, count=2):
    return board(r, "pilot-" + name, paths or {"HACK-001": "server/a.js", "HACK-002": "server/extra.js"}, count, files=FILES,
                 project=project(pilot))


def set_pilot(r, f, pilot):
    """The human's own edit of PROJECT.md on main, taken by every worktree."""
    (f.seed / ".uak/PROJECT.md").write_bytes(project(pilot).encode("utf-8"))
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-q", "--allow-empty", "-m", "Set Pilot-Paths")
    r.g(f.seed, "push", "-q", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "-q", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")


def refs(r, f):
    return r.g(f.remote, "for-each-ref", "--format=%(refname) %(objectname)").stdout


def claim_json(r, f, index, task):
    out = uak(r, f, index, "--json", "claim", task, "--branch", f.branches[index], "--worktree", f.worktrees[index].as_posix(),
              "--next", "Implement it", now=1000000)
    try:
        obj = json.loads(out.stdout)
    except ValueError:
        obj = {}
    return obj, both(out)


def extend_json(r, f, index, task, entry):
    out = uak(r, f, index, "--json", "extend", task, "--add", entry, "--why", WHY, now=1000100)
    try:
        obj = json.loads(out.stdout)
    except ValueError:
        obj = {}
    return obj, both(out)


def a_task_outside_the_pilot_fails_the_plan_check(r):
    f = make(r, "plan", PILOT)
    ok = plan(r, f, plan_task("HACK-010", "server/a.js") + plan_task("HACK-011", "server/core.py#alpha") +
              plan_task("HACK-012", "server/") + plan_task("HACK-013", "server/new.js"), "--check")
    expect(ok.returncode == 0 and "OK plan --check" in ok.stdout, "inside the pilot passes: rc %d %s" % (ok.returncode, both(ok)[-800:]))
    expect("Pilot-Paths" not in both(ok), "nothing is said about the pilot when all is inside: " + both(ok)[-500:])
    body = (plan_task("HACK-020", "web/b.js") + plan_task("HACK-021", "serverx/c.js") + plan_task("HACK-022", ".") +
            plan_task("HACK-023", "server/a.js, web/b.js") + plan_task("HACK-024", "server/a.js") + plan_task("HACK-025", "Web/B.js"))
    before = refs(r, f)
    bad = plan(r, f, body, "--check")
    text = both(bad)
    saw("plan-outside", text, False)
    expect(bad.returncode != 0 and "OK plan --check" not in bad.stdout, "outside tasks fail the check: rc %d %s" % (bad.returncode, text[-800:]))
    for task, path in (("HACK-020", "web/b.js"), ("HACK-021", "serverx/c.js"), ("HACK-022", "."), ("HACK-023", "web/b.js"),
                       ("HACK-025", "Web/B.js (read as web/b.js)")):
        expect(sentence(task, path) in text, "the sentence for %s: %s" % (task, text[-1800:]))
    expect("HACK-024 writes" not in text, "a task inside is not named: " + text[-1800:])
    expect(sentence("HACK-023", "server/a.js") not in text, "only the entry outside is named: " + text[-1800:])
    pub = plan(r, f, body)
    expect(pub.returncode != 0 and "outside Pilot-Paths (server/)" in both(pub), "the publish refuses too: rc %d %s" % (pub.returncode, both(pub)[-800:]))
    expect(refs(r, f) == before, "the refused plan wrote nothing")
    return "inside passes; 5 outside shapes named (a path as written); publish refused"


def amend_cannot_leave_the_pilot(r):
    f = make(r, "amend", None)
    pub = plan(r, f, plan_task("HACK-030", "server/a.js"))
    expect(pub.returncode == 0 and "OK plan" in pub.stdout, "published before the pilot: %s" % both(pub)[-600:])
    set_pilot(r, f, PILOT)
    before = refs(r, f)
    for flags in (("--amend", "--check"), ("--amend",)):
        out = plan(r, f, plan_task("HACK-030", "server/a.js, web/b.js"), *flags)
        expect(out.returncode != 0 and sentence("HACK-030", "web/b.js") in both(out), "amend %s is refused with the sentence: rc %d %s" % (flags, out.returncode, both(out)[-800:]))
    expect(refs(r, f) == before, "the refused amend wrote nothing")
    inside = plan(r, f, plan_task("HACK-030", "server/a.js, server/extra.js"), "--amend")
    expect(inside.returncode == 0, "an amend inside the pilot passes: %s" % both(inside)[-600:])
    return "check and publish refused; inside amend passes"


def claim_refuses_outside_the_pilot(r):
    f = make(r, "claim", None, paths={"HACK-001": "server/a.js", "HACK-002": "web/b.js"})
    pub = plan(r, f, plan_task("HACK-040", "web/b.js") + plan_task("HACK-041", "server/extra.js"))
    expect(pub.returncode == 0, "published before the pilot: %s" % both(pub)[-600:])
    set_pilot(r, f, PILOT)
    for task, path in (("HACK-002", "web/b.js"), ("HACK-040", "web/b.js")):
        obj, text = claim_json(r, f, 0, task)
        saw("claim-outside", text, False)
        expect(obj.get("exit") == 3 and obj.get("code") == "outside-pilot", "%s is refused with outside-pilot: %s %s" % (task, obj.get("code"), text[-800:]))
        expect(sentence(task, path) in text, "the sentence names it: " + text[-800:])
    obj, text = claim_json(r, f, 0, "HACK-001")
    expect(obj.get("exit") == 0, "a task inside the pilot is claimed: %s" % text[-800:])
    return "web/ tasks refused (outside-pilot); the server/ task claimed"


def extend_refuses_outside_the_pilot(r):
    f = make(r, "extend", PILOT)
    obj, text = claim_json(r, f, 0, "HACK-001")
    expect(obj.get("exit") == 0, "claimed: " + text[-600:])
    before = refs(r, f)
    obj, text = extend_json(r, f, 0, "HACK-001", "web/b.js")
    saw("extend-outside", text, False)
    expect(obj.get("exit") == 3 and obj.get("code") == "outside-pilot", "extend to web/ is refused with outside-pilot: %s %s" % (obj.get("code"), text[-800:]))
    expect(sentence("HACK-001", "web/b.js") in text, "the sentence: " + text[-800:])
    expect(refs(r, f) == before, "nothing was written")
    obj, text = extend_json(r, f, 0, "HACK-001", "server/core.py#alpha")
    expect(obj.get("exit") == 0, "extend inside the pilot works: %s" % text[-800:])
    return "web/ refused; a region inside added"


def no_pilot_is_the_whole_repository(r):
    f = make(r, "none", "-", paths={"HACK-001": "web/b.js", "HACK-002": "web/x.js", "HACK-003": "web/y.js"}, count=3)
    done = []
    for i, (name, pilot) in enumerate((("dash", "-"), ("dash-tab", "-\t"), ("absent", None))):
        if i:
            set_pilot(r, f, pilot)
        out = plan(r, f, plan_task("HACK-05%d" % i, "web/b.js, serverx/c.js, ."), "--check")
        expect(out.returncode == 0 and "OK plan --check" in out.stdout and "Pilot-Paths" not in both(out), "%s: plan --check passes: %s" % (name, both(out)[-800:]))
        task = "HACK-00%d" % (i + 1)
        obj, text = claim_json(r, f, i, task)
        expect(obj.get("exit") == 0, "%s: claim on web/ works: %s" % (name, text[-800:]))
        obj, text = extend_json(r, f, i, task, ("serverx/c.js", "server/a.js", "server/extra.js")[i])
        expect(obj.get("exit") == 0, "%s: extend to another folder works: %s" % (name, text[-800:]))
        done.append(name)
    return " and ".join(done) + ": plan, claim and extend let everything through"


# Values the pilot cannot use, end to end: (value, the reason as said). The table below has many more.
UNUSABLE = [('"server/"', "it is wrapped in quotes: write it bare"),
            ("server/ # comment", '"server/ # comment" holds a blank: entries are separated by commas, and a folder or file name with a space or a tab cannot be a pilot entry'),
            ("", "it is empty: write the folders, or - for the whole repository"),
            ("nowhere/", 'it names "nowhere/", which does not exist in the base (main): nothing can be inside a folder or file that is not there')]


def a_pilot_that_cannot_be_used_stops_every_caller(r):
    f = make(r, "bad", PILOT, paths={"HACK-001": "server/a.js", "HACK-002": "server/extra.js"})
    obj, text = claim_json(r, f, 1, "HACK-002")
    expect(obj.get("exit") == 0, "a task inside is claimed while the pilot is clean: " + text[-600:])
    for n, (raw, why) in enumerate(UNUSABLE):
        set_pilot(r, f, raw)
        out = plan(r, f, plan_task("HACK-060", "server/a.js") + plan_task("HACK-061", "web/b.js"), "--check")
        text = both(out)
        saw("unusable-check %r" % raw, text, True)
        expect(out.returncode != 0 and "OK plan --check" not in out.stdout, "pilot %r fails the check: rc %d %s" % (raw, out.returncode, text[-800:]))
        for task in ("HACK-060", "HACK-061"):
            expect(unusable(task, raw, why) in text, "pilot %r: %s is told the one sentence: %s" % (raw, task, text[-900:]))
        if n % 2 == 0:  # the publish runs the check's own function: two of the four values are enough there
            pub = plan(r, f, plan_task("HACK-060", "server/a.js"))
            saw("unusable-publish %r" % raw, both(pub), True)
            expect(pub.returncode != 0 and unusable("HACK-060", raw, why) in both(pub), "pilot %r: the publish refuses with it: %s" % (raw, both(pub)[-500:]))
        obj, text = claim_json(r, f, 0, "HACK-001")
        saw("unusable-claim %r" % raw, text, True)
        expect(obj.get("exit") == 3 and obj.get("code") == "conflict" and unusable("HACK-001", raw, why) == obj.get("message"),
               "pilot %r: the claim stops with the sentence, code conflict: %s %s" % (raw, obj.get("code"), text[-600:]))
        obj, text = extend_json(r, f, 1, "HACK-002", "server/core.py#alpha")
        saw("unusable-extend %r" % raw, text, True)
        expect(obj.get("exit") == 3 and obj.get("code") == "conflict" and unusable("HACK-002", raw, why) == obj.get("message"),
               "pilot %r: extend stops with the sentence: %s %s" % (raw, obj.get("code"), text[-600:]))
    for raw in ("`server/`", "SERVER/, web/"):
        set_pilot(r, f, raw)
        out = plan(r, f, plan_task("HACK-062", "server/a.js"), "--check")
        expect(out.returncode == 0 and "OK plan --check" in out.stdout, "pilot %r reads cleanly: rc %d %s" % (raw, out.returncode, both(out)[-600:]))
    return "%d values refused by check, publish, claim and extend with one sentence; 2 clean ones read" % len(UNUSABLE)


def a_task_entry_is_shown_as_written(r):
    f = make(r, "shown", PILOT)
    for entry, shown in (("server/../web/a.js", "server/../web/a.js"), ("server//../web", "server//../web"), ("/etc/a.js", "/etc/a.js"),
                         ("**/a.js", "**/a.js (read as /a.js)")):
        out = plan(r, f, plan_task("HACK-070", entry), "--check")
        text = both(out)
        saw("nothing %r" % entry, text, True)
        expect(out.returncode != 0 and "OK plan --check" not in out.stdout, "%s fails the check: rc %d %s" % (entry, out.returncode, text[-600:]))
        expect("HACK-070 writes %s, which cannot be read as a path inside Pilot-Paths (server/)" % shown in text, "%s is named as written: %s" % (entry, text[-600:]))
    before = refs(r, f)
    pub = plan(r, f, plan_task("HACK-071", "server/../web/a.js") + plan_task("HACK-072", "server/a.js"))
    expect(pub.returncode != 0 and "HACK-071 writes server/../web/a.js, which cannot be read" in both(pub) and refs(r, f) == before, "the publish refuses and writes nothing: %s" % both(pub)[-500:])
    mixed = plan(r, f, plan_task("HACK-073", "server/a.js, /etc/a.js"), "--check")
    expect(mixed.returncode != 0 and "HACK-073 writes /etc/a.js, which cannot be read" in both(mixed) and "writes server/a.js" not in both(mixed), "only the unreadable entry is named: " + both(mixed)[-500:])
    out = plan(r, f, plan_task("HACK-080", "./web/a.js") + plan_task("HACK-081", "*") + plan_task("HACK-082", "web/") +
               plan_task("HACK-083", "web/**/x.js") + plan_task("HACK-084", "server/**"), "--check")
    text = both(out)
    saw("shown", text, False)
    for words in ("HACK-080 writes ./web/a.js (read as web/a.js), outside Pilot-Paths (server/)", "HACK-081 writes * (read as .), outside Pilot-Paths (server/)",
                  "HACK-082 writes web/, outside Pilot-Paths (server/)", "HACK-083 writes web/**/x.js (read as web/x.js), outside Pilot-Paths (server/)"):
        expect(words in text, "%r is said: %s" % (words, text[-1000:]))
    expect("HACK-084" not in text, "server/** is inside: " + text[-1000:])
    tabbed = "server/a.js\tweb/b.js"
    told = 'HACK-074 writes "%s", which holds a tab inside a name' % tabbed
    published = plan(r, f, plan_task("HACK-074", "server/a.js"))
    expect(published.returncode == 0, "a task inside is published: " + both(published)[-400:])
    for flags in (("--amend", "--check"), ("--amend",)):
        amend = plan(r, f, plan_task("HACK-074", "server/a.js, /etc/a.js"), *flags)
        expect(amend.returncode != 0 and "HACK-074 writes /etc/a.js, which cannot be read" in both(amend), "amend %s refuses it too: %s" % (flags, both(amend)[-500:]))
        amend = plan(r, f, plan_task("HACK-074", tabbed), *flags)
        saw("tab %s" % (flags,), both(amend), True)
        expect(amend.returncode != 0 and told in both(amend), "amend %s refuses a tab inside a name: %s" % (flags, both(amend)[-500:]))
    set_pilot(r, f, None)
    for flags in (("--check",), ("--amend", "--check"), ("--amend",)):
        out = plan(r, f, plan_task("HACK-074" if "--amend" in flags else "HACK-075", tabbed), *flags)
        expect(out.returncode != 0 and ("writes \"%s\", which holds a tab inside a name" % tabbed) in both(out) and "Pilot-Paths" not in both(out),
               "no pilot: %s refuses a tab inside a name: %s" % (flags, both(out)[-500:]))
    return "4 entries read as nothing and 4 outside shapes shown as written; a tab inside a name refused with and without a pilot"


# ------------------------------------------------------------------ the engine's own function, in one bash

HARNESS = r'''# $1 the engine's .uak/bin, $2 the scratch base (a Git repo with refs/uak/config), $3 the rows folder (rows/N/...).
# Per row: coord-source = rows/N/project.md; then plan_pilot_check on rows/N/plan.md's task (or HACK-001 on server/a.js),
# writing rows/N/state, rows/N/out, rows/N/rc. A row with rows/N/noproc runs the three callers with PATH emptied and under
# set -x (PS4 shows $BASH_SUBSHELL) into rows/N/trace, for rows/N/tasks tasks.
UAK_BIN=$1; TX=$2; ROWS=$3; BASE=main
. "$UAK_BIN/lib/core.sh" && . "$UAK_BIN/lib/config.sh" && . "$UAK_BIN/lib/backlog.sh" && . "$UAK_BIN/lib/plan.sh" &&
  . "$UAK_BIN/lib/claim.sh" || exit 9
n=1
while [ -d "$ROWS/$n" ]; do
  d=$ROWS/$n; TXROOT=$d/tmp; mkdir -p "$TXROOT"; cp "$d/project.md" "$TXROOT/coord-source"; unset PILOT_FOR; TX=$2
  [ ! -f "$d/nobase" ] || TX=$d/no-such-base
  if [ -f "$d/noproc" ]; then
    k=$(cat "$d/tasks"); BACKLOG=$d/plan.md; PLAN_FILE=$d/plan.md; keep=$PATH; i=1
    { PS4='+[${BASH_SUBSHELL}] '; PATH=/nonexistent-uak-path; set -x
      while [ "$i" -le "$k" ]; do
        ID=HACK-00$i; PATHS="web/b.js, serverx/c.js"
        plan_pilot_check "$ID" "$PATHS" "$PLAN_FILE"; plan_regions_check "$ID" "$PATHS"; check_pilot; i=$((i + 1))
      done
      set +x; PATH=$keep; } 2> "$d/trace"
    printf '%s' "${PILOT_STATE:-}" > "$d/state"
  else
    if [ -f "$d/plan.md" ]; then ID=$(cat "$d/id"); P=$(BACKLOG=$d/plan.md task_field Paths); plan_pilot_check "$ID" "$P" "$d/plan.md"
    else plan_pilot_check HACK-001 "server/a.js" ""; fi
    printf '%s' "$?" > "$d/rc"; printf '%s' "$PILOT_STATE" > "$d/state"; printf '%s' "$PILOT_OUT" > "$d/out"
  fi
  n=$((n + 1))
done
'''

BASE_FILES = dict(FILES, **{"my folder/x.js": "x\n", "BOTÓN/z.js": "z\n", "docs/readme.md": "r\n"})
OUT_SERVER = "outside"  # the row expects the sentence that server/a.js is outside


def scratch_base(r, name):
    """A small Git repository whose refs/uak/config is the base, as coord_init leaves it in a transaction."""
    base = r.scratch / name
    tx = base / "tx"
    tx.mkdir(parents=True)
    r.g(tx, "init", "-q")
    for rel, text in BASE_FILES.items():
        p = tx / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
    r.g(tx, "add", "-A")
    r.g(tx, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "base")
    r.g(tx, "update-ref", "refs/uak/config", "HEAD")
    return base, tx


def run_rows(r, name, rows):
    """rows: list of dicts {project: bytes, plan: str|None, id: str, noproc: int}. Returns per row (state, out, rc, trace)."""
    base, tx = scratch_base(r, name)
    folder = base / "rows"
    for n, row in enumerate(rows, 1):
        d = folder / str(n)
        d.mkdir(parents=True)
        (d / "project.md").write_bytes(row["project"])
        if row.get("plan") is not None:
            (d / "plan.md").write_bytes(row["plan"].encode("utf-8"))
            (d / "id").write_text(row.get("id", "HACK-010"), encoding="utf-8")
        if row.get("nobase"):
            (d / "nobase").write_text("1", encoding="utf-8")
        if row.get("noproc"):
            (d / "noproc").write_text("1", encoding="utf-8")
            (d / "tasks").write_text(str(row["noproc"]), encoding="utf-8")
    script = base / "harness.sh"
    script.write_bytes(HARNESS.encode("utf-8"))
    out = r.run([r.bash, script.as_posix(), (r.package / ".uak/bin").as_posix(), tx.as_posix(), folder.as_posix()], allowed=None, timeout=300)
    expect(out.returncode == 0, "the harness ran: rc %d %s" % (out.returncode, both(out)[-1500:]))
    res = []
    for n in range(1, len(rows) + 1):
        d = folder / str(n)

        def get(f, d=d):
            p = d / f
            return p.read_bytes().decode("utf-8") if p.exists() else ""
        res.append((get("state"), get("out"), get("rc"), get("trace")))
    return res


def pilot_line(line):
    return (PROJECT + line + "\n").encode("utf-8") if line is not None else PROJECT.encode("utf-8")


BLANK = '"%s" holds a blank: entries are separated by commas, and a folder or file name with a space or a tab cannot be a pilot entry'
PATTERN = '"%s" is a pattern (* ? [): a pilot entry is one folder or file, and - alone is the whole repository'
NOTHING = "\"%s\" is read by Paths as no path of the repository (an absolute path, a drive or ..): write it from the repository's top folder"
# (the PROJECT.md line, the value as the sentences quote it, what it is): "all", "in" (a list, server/a.js inside), OUT_SERVER
# (a list, server/a.js outside) or the exact reason of a value the pilot cannot use.
TABLE = [
    (None, None, "all"),
    ("Pilot-Paths: -", None, "all"),
    ("Pilot-Paths: -\t", None, "all"),
    ("Pilot-Paths:\t-\r", None, "all"),
    ("**Pilot-Paths:** -", None, "all"),
    ("Pilot-Paths: `-`", None, "all"),
    ("Pilot-Paths : server/", None, "all"),  # the key reader takes no space before the colon: no key, as for every key
    ("Pilot-Paths: server/", "server/", "in"),
    ("**Pilot-Paths:** server/", "server/", "in"),
    ("- **Pilot-Paths:** server/, web/", "server/, web/", "in"),
    ("Pilot-Paths: server/,web/\t", "server/,web/", "in"),
    ("Pilot-Paths: `server/`", "`server/`", "in"),
    ("Pilot-Paths: `server/, web/`", "`server/, web/`", "in"),
    ("Pilot-Paths: `server/`, `web/`", "`server/`, `web/`", "in"),
    ("Pilot-Paths: SERVER/", "SERVER/", "in"),
    ("Pilot-Paths: ./server/", "./server/", "in"),
    ("Pilot-Paths: server/a.js, web/b.js\r", "server/a.js, web/b.js", "in"),
    ("Pilot-Paths: web/", "web/", OUT_SERVER),
    ("Pilot-Paths: BOTÓN/", "BOTÓN/", OUT_SERVER),
    ("Pilot-Paths: serverx/", "serverx/", OUT_SERVER),
    ("Pilot-Paths: botón/", "botón/", OUT_SERVER),  # the base has BOTÓN/: folded as Paths fold, beyond ASCII too
    ('Pilot-Paths: "server/"', '"server/"', "it is wrapped in quotes: write it bare"),
    ("Pilot-Paths: 'server/'", "'server/'", "it is wrapped in quotes: write it bare"),
    ("Pilot-Paths: <server/>", "<server/>", "it is wrapped in angle brackets: write it bare"),
    ("Pilot-Paths: (server/)", "(server/)", "it is wrapped in parentheses: write it bare"),
    ('Pilot-Paths: "server/", web/', '"server/", web/', 'the entry "server/" is wrapped in quotes: write it bare'),
    ("Pilot-Paths: web/, <server/>", "web/, <server/>", "the entry <server/> is wrapped in angle brackets: write it bare"),
    ("Pilot-Paths: **", "**", PATTERN % "**"),
    ("**Pilot-Paths:** **", "**", PATTERN % "**"),
    ("Pilot-Paths: *", "*", PATTERN % "*"),
    ("Pilot-Paths: server/?", "server/?", PATTERN % "server/?"),
    ("Pilot-Paths:", "", "it is empty: write the folders, or - for the whole repository"),
    ("Pilot-Paths: \t ", "", "it is empty: write the folders, or - for the whole repository"),
    ("Pilot-Paths: server/ # comment", "server/ # comment", BLANK % "server/ # comment"),
    ("Pilot-Paths: server/ web/", "server/ web/", BLANK % "server/ web/"),
    ("Pilot-Paths: my folder/", "my folder/", BLANK % "my folder/"),
    ("Pilot-Paths: server/\tweb/", "server/\tweb/", BLANK % "server/\tweb/"),
    ("Pilot-Paths: -, server/", "-, server/", '"-" (the whole repository) stands among other entries: write - alone, or only the folders'),
    ("Pilot-Paths: server/,", "server/,", "it has an empty entry (a comma with nothing on one side)"),
    ("Pilot-Paths: server/,,web/", "server/,,web/", "it has an empty entry (a comma with nothing on one side)"),
    ("Pilot-Paths: server/#alpha", "server/#alpha", '"server/#alpha" holds a #: a pilot entry is a whole folder or file, never a region or a comment'),
    ("Pilot-Paths: {server,web}/", "{server,web}/", "it holds a brace: a pilot entry is one folder or file, not a set of them"),
    ("Pilot-Paths: web/../server/", "web/../server/", NOTHING % "web/../server/"),
    ("Pilot-Paths: /server/", "/server/", NOTHING % "/server/"),
    ("Pilot-Paths: .", ".", '"." is read as the whole repository: write - alone for that'),
    ("Pilot-Paths: nowhere/", "nowhere/", 'it names "nowhere/", which does not exist in the base (main): nothing can be inside a folder or file that is not there'),
    ("Pilot-Paths: server/, Nowhere/", "server/, Nowhere/", 'it names "Nowhere/", which does not exist in the base (main): nothing can be inside a folder or file that is not there'),
    ("Pilot-Paths: server\\a.js", "server\\a.js", '"server\\a.js" holds a backslash: write / between folders'),
    ("Pilot-Paths: serv`er/", "serv`er/", '"serv`er/" holds a backtick inside it: write the name bare'),
    ("Pilot-Paths: ser\x01ver/", "ser\x01ver/", '"ser\x01ver/" holds a control character'),
    ('Pilot-Paths: ser"ver/', 'ser"ver/', '"ser"ver/" holds a quote, an angle bracket or a parenthesis: write the name bare'),
    ("Pilot-Paths: web/, (server/)", "web/, (server/)", "the entry (server/) is wrapped in parentheses: write it bare"),
    ("Pilot-Paths: web/, 'server/'", "web/, 'server/'", "the entry 'server/' is wrapped in quotes: write it bare"),
]


def the_pilot_table(r):
    rows = [{"project": pilot_line(line)} for line, _, _ in TABLE]
    # Two Pilot-Paths lines: the first is the one the key reader takes, so the one judged.
    rows.append({"project": pilot_line("Pilot-Paths: web/\nPilot-Paths: server/")})
    # A base that cannot be read: said, never taken as a list whose entries exist.
    rows.append({"project": pilot_line("Pilot-Paths: server/"), "nobase": 1})
    res = run_rows(r, "table", rows)
    refused = accepted = 0
    extra = [("two lines", "web/", OUT_SERVER), ("no base", "server/", "the base (main) could not be read to see that its entries exist there")]
    for (line, raw, what), (state, out, rc, _) in zip(TABLE + extra, res):
        saw("table %r" % line, out, what != OUT_SERVER)
        if what == "all":
            expect(state == "all" and rc == "0" and out == "", "%r is the whole repository: %s %s %r" % (line, state, rc, out))
            accepted += 1
        elif what == "in":
            expect(state == "list" and rc == "0" and out == "", "%r is a list with server/a.js inside: %s %s %r" % (line, state, rc, out))
            accepted += 1
        elif what == OUT_SERVER:
            expect(state == "list" and rc == "1" and out == sentence("HACK-001", "server/a.js", raw), "%r: server/a.js is outside: %s %r" % (line, state, out))
            accepted += 1
        else:
            expect(state == "bad" and rc == "1" and out == unusable("HACK-001", raw, what), "%r is refused with its reason:\n  got  %r\n  want %r" % (line, out, unusable("HACK-001", raw, what)))
            refused += 1
    expect(len(TABLE) >= 25, "the table holds at least 25 values")
    return "%d values: %d accepted, %d refused with their exact reason" % (len(TABLE) + len(extra), accepted, refused)


def section(paths):
    if paths.startswith("- "):  # a whole Paths line, as written
        return "# Wave\n\n## HACK-010 — a task\n\n- **Priority:** P1\n%s\n- **Depends on:** None\n- **Verify:** true\n" % paths
    return "# Wave\n\n" + plan_task("HACK-010", paths)


# (pilot line, Paths as written in the plan, the exact PILOT_OUT; "" = nothing said)
ENTRIES = [
    ("Pilot-Paths: server/", "**/a.js", "HACK-010 writes **/a.js (read as /a.js), which cannot be read as a path inside Pilot-Paths (server/): Paths reads it as no path of the repository (an absolute path, a drive or ..); write a folder or file from the repository's top folder."),
    ("Pilot-Paths: server/", "server/**", ""),
    ("Pilot-Paths: server/", "web/**/x.js", sentence("HACK-010", "web/**/x.js (read as web/x.js)")),
    ("Pilot-Paths: server/", "`web/b.js` (the page)", sentence("HACK-010", "`web/b.js` (the page)")),
    ("Pilot-Paths: server/", "Web/B.js", sentence("HACK-010", "Web/B.js (read as web/b.js)")),
    ("Pilot-Paths: server/", "server/a.js, web/{b,c}.js", sentence("HACK-010", "web/{b,c}.js (read as web/b.js)") + "\n" + sentence("HACK-010", "web/{b,c}.js (read as web/c.js)")),
    ("Pilot-Paths: server/", "web/b.js#alpha", sentence("HACK-010", "web/b.js#alpha")),
    ("Pilot-Paths: server/", "server/core.py#alpha, server/a.js", ""),
    ("Pilot-Paths: server/", "server/a.js\tweb/b.js", 'HACK-010 writes "server/a.js\tweb/b.js", which holds a tab inside a name: write the entries separated by commas (the kit reads a tab as the end of a file name).'),
    ("Pilot-Paths: server/", "server/a.js\t(the server)", ""),
    (None, "server/a.js\tweb/b.js", 'HACK-010 writes "server/a.js\tweb/b.js", which holds a tab inside a name: write the entries separated by commas (the kit reads a tab as the end of a file name).'),
    (None, "**/a.js", ""),
    (None, "web/b.js\t(the page)", ""),
    ("Pilot-Paths: -", "web/b.js", ""),
    ("Pilot-Paths: server/", "server/core.py#alpha,#beta", ""),
    # A line the plan reader reads but whose written form cannot be lined up with it: the reading is shown.
    ("Pilot-Paths: server/", "- **Pa**ths:** web/b.js", sentence("HACK-010", "web/b.js")),
]


def task_entries_as_written(r):
    rows = [{"project": pilot_line(p), "plan": section(paths)} for p, paths, _ in ENTRIES]
    res = run_rows(r, "entries", rows)
    for (p, paths, want), (state, out, rc, _) in zip(ENTRIES, res):
        saw("entry %r" % paths, out, "outside" not in want)
        expect(out == want and rc == ("1" if want else "0"), "%r under %r:\n  got  %r\n  want %r" % (paths, p, out, want))
    return "%d Paths shown as written, with their reading when it differs" % len(ENTRIES)


def no_pilot_starts_no_process(r):
    rows = []
    for line in (None, "Pilot-Paths: -", "Pilot-Paths: -\t"):
        for k in (1, 4):
            plan_md = "# Wave\n\n" + "".join(plan_task("HACK-00%d" % i, "web/b.js, serverx/c.js") for i in range(1, k + 1))
            rows.append({"project": pilot_line(line), "plan": plan_md, "noproc": k})
    res = run_rows(r, "noproc", rows)
    for row, (state, _, _, trace) in zip(rows, res):
        lines = [x for x in trace.splitlines() if x.startswith("+")]
        calls = sum(1 for x in lines if x.split("] ", 1)[-1].startswith("plan_pilot_check "))
        expect(state == "all", "the state is the whole repository: %r" % state)
        expect(calls == 3 * row["noproc"], "each caller ran plan_pilot_check (%d tasks): %d calls\n%s" % (row["noproc"], calls, trace[-1500:]))
        expect("not found" not in trace and "No such file" not in trace, "no command was run (PATH is empty): " + trace[-1500:])
        sub = [x for x in lines if not x.startswith("+[0] ")]
        expect(not sub, "no line ran in a subshell: %s" % sub[:5])
    return "no key, - and -<TAB>: 3 callers x 1 and 4 tasks, no command and no subshell"


TESTS = [a_task_outside_the_pilot_fails_the_plan_check, amend_cannot_leave_the_pilot, claim_refuses_outside_the_pilot,
         extend_refuses_outside_the_pilot, no_pilot_is_the_whole_repository, a_pilot_that_cannot_be_used_stops_every_caller,
         a_task_entry_is_shown_as_written, the_pilot_table, task_entries_as_written, no_pilot_starts_no_process]


def every_refusal_says_outside_only_when_outside(seen):
    """Over every refusal the cases saw: one of a task inside the pilot, or of a pilot that cannot be used, never says
    "outside"; and the walk is not empty (each kind was seen)."""
    inside = [(c, t) for c, t, i in seen if i and t]
    outside = [(c, t) for c, t, i in seen if not i and t]
    expect(len(inside) >= 20 and len(outside) >= 5, "the walk saw refusals of both kinds: %d inside, %d outside" % (len(inside), len(outside)))
    wrong = [(c, t[-300:]) for c, t in inside if "outside" in t.lower()]
    expect(not wrong, "an inside task (or an unusable pilot) was told 'outside': %s" % wrong[:3])
    expect(all("outside Pilot-Paths" in t for _, t in outside), "each outside case says it")
    return "%d refusals of inside tasks or unusable pilots without 'outside', %d outside ones with it" % (len(inside), len(outside))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    tmp = tempfile.mkdtemp(prefix="uak-pilot-")
    try:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test, *extra):
            started = time.monotonic()
            try:
                note = test(*(extra or (runner,)))
                return test.__name__, True, "%s, %.1fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:3000]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, selected))
        if len(selected) == len(TESTS) or (args.case and "every_refusal_says_outside_only_when_outside" in args.case):
            results.append(one(every_refusal_says_outside_only_when_outside, list(SEEN)))
    finally:
        rmtree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("PILOT_PATHS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
