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
  no_pilot_is_the_whole_repository         `Pilot-Paths: -`, `.` and no key: plan --check, claim and extend let web/ through
  a_pilot_that_cannot_be_read_stops_the_plan  a Pilot-Paths no Paths reader accepts is said, never read as the whole repository

Real Git, real `uak` on local bare remotes (the way test_region_claims and test_extend make them). Standard library only.
Run: python3 kit/.uak/tests/test_pilot_paths.py [--case NAME]."""
import argparse
import concurrent.futures
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Runner, expect, resolve_binary  # noqa: E402
from test_region_claims import CORE, PROJECT, board, both, plan, plan_task, rmtree, uak  # noqa: E402

PILOT = "server/"
WHY = "the fix needs one more file"
FILES = {"server/a.js": "a\n", "server/core.py": CORE, "server/extra.js": "e\n", "web/b.js": "b\n", "serverx/c.js": "c\n"}


def sentence(task, path, pilot=PILOT):
    return "%s writes %s, outside Pilot-Paths (%s): keep it inside, or a human widens Pilot-Paths in .uak/PROJECT.md" % (task, path, pilot)


def project(pilot):
    return PROJECT if pilot is None else PROJECT + "Pilot-Paths: %s\n" % pilot


def make(r, name, pilot, paths=None, count=2):
    return board(r, "pilot-" + name, paths or {"HACK-001": "server/a.js", "HACK-002": "server/extra.js"}, count, files=FILES,
                 project=project(pilot))


def set_pilot(r, f, pilot):
    """The human's own edit of PROJECT.md on main, taken by every worktree."""
    (f.seed / ".uak/PROJECT.md").write_text(project(pilot), encoding="utf-8")
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-q", "-m", "Set Pilot-Paths")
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
    expect(obj.get("exit") == 3 and obj.get("code") == "outside-pilot", "extend to web/ is refused with outside-pilot: %s %s" % (obj.get("code"), text[-800:]))
    expect(sentence("HACK-001", "web/b.js") in text, "the sentence: " + text[-800:])
    expect(refs(r, f) == before, "nothing was written")
    obj, text = extend_json(r, f, 0, "HACK-001", "server/core.py#alpha")
    expect(obj.get("exit") == 0, "extend inside the pilot works: %s" % text[-800:])
    return "web/ refused; a region inside added"


def no_pilot_is_the_whole_repository(r):
    done = []
    for name, pilot in (("dash", "-"), ("absent", None), ("dot", ".")):
        f = make(r, "no-" + name, pilot, paths={"HACK-001": "web/b.js", "HACK-002": "server/a.js"})
        out = plan(r, f, plan_task("HACK-050", "web/b.js") + plan_task("HACK-051", "serverx/c.js") + plan_task("HACK-052", "."), "--check")
        expect(out.returncode == 0 and "OK plan --check" in out.stdout and "Pilot-Paths" not in both(out), "%s: plan --check passes: %s" % (name, both(out)[-800:]))
        obj, text = claim_json(r, f, 0, "HACK-001")
        expect(obj.get("exit") == 0, "%s: claim on web/ works: %s" % (name, text[-800:]))
        obj, text = extend_json(r, f, 0, "HACK-001", "serverx/c.js")
        expect(obj.get("exit") == 0, "%s: extend to another folder works: %s" % (name, text[-800:]))
        done.append(name)
    return "both " + " and ".join(done)


BAD_PILOTS = ["server/, ../x", "server/ # comment", "server/ web/", "", "-, server/", "server/,", ",server/", "server/,,web/", "server/#alpha",
              "{server,web}/", "server/ ,", "web/../server/"]
GOOD_PILOTS = ["server/", "server/,web/", "server/, web/", "`server/`", "server/**", "SERVER/", "server/a.js, serverx/"]


def a_pilot_that_cannot_be_read_stops_the_plan(r):
    f = make(r, "bad", "server/")
    for pilot in BAD_PILOTS:
        set_pilot(r, f, pilot)
        out = plan(r, f, plan_task("HACK-060", "server/a.js"), "--check")
        text = both(out)
        expect(out.returncode != 0 and "OK plan --check" not in out.stdout, "pilot %r fails the check: rc %d %s" % (pilot, out.returncode, text[-800:]))
        expect("not a clean list of Paths" in text and 'its value "%s"' % pilot in text and "A human fixes it" in text,
               "pilot %r: it says the value as written and who fixes it: %s" % (pilot, text[-800:]))
        expect(pilot != "" or "it is empty" in text, "an empty value says it is empty: " + text[-500:])
        expect("writes server/a.js" not in text, "pilot %r: a task inside is never told it is outside: %s" % (pilot, text[-800:]))
        pub = plan(r, f, plan_task("HACK-060", "server/a.js"))
        expect(pub.returncode != 0 and "not a clean list of Paths" in both(pub), "pilot %r: the publish refuses too: %s" % (pilot, both(pub)[-500:]))
        obj, text = claim_json(r, f, 0, "HACK-001")
        expect(obj.get("exit") == 3 and obj.get("code") == "outside-pilot" and "not a clean list of Paths" in text and "writes server/a.js" not in text,
               "pilot %r: the claim stops, naming the value: %s %s" % (pilot, obj.get("code"), text[-600:]))
    for pilot in GOOD_PILOTS:
        set_pilot(r, f, pilot)
        out = plan(r, f, plan_task("HACK-061", "server/a.js"), "--check")
        expect(out.returncode == 0 and "OK plan --check" in out.stdout, "pilot %r reads cleanly: rc %d %s" % (pilot, out.returncode, both(out)[-600:]))
    return "%d unreadable values refused in plan, publish and claim; %d clean ones read" % (len(BAD_PILOTS), len(GOOD_PILOTS))


def an_entry_read_as_nothing_is_refused(r):
    f = make(r, "empty", PILOT)
    entries = ["server/../web/a.js", "server//../web", "/etc/a.js"]
    for entry in entries:
        out = plan(r, f, plan_task("HACK-070", entry), "--check")
        text = both(out)
        expect(out.returncode != 0 and "OK plan --check" not in out.stdout, "%s fails the check: rc %d %s" % (entry, out.returncode, text[-600:]))
        expect("HACK-070 writes %s, which cannot be read as a path inside Pilot-Paths (server/)" % entry in text, "%s is named as written: %s" % (entry, text[-600:]))
    before = refs(r, f)
    pub = plan(r, f, plan_task("HACK-071", "server/../web/a.js") + plan_task("HACK-072", "server/a.js"))
    expect(pub.returncode != 0 and "HACK-071 writes server/../web/a.js, which cannot be read" in both(pub) and refs(r, f) == before, "the publish refuses and writes nothing: %s" % both(pub)[-500:])
    # one entry that is read, one that is read as nothing: the second is named
    mixed = plan(r, f, plan_task("HACK-073", "server/a.js, /etc/a.js"), "--check")
    expect(mixed.returncode != 0 and "HACK-073 writes /etc/a.js, which cannot be read" in both(mixed) and "writes server/a.js" not in both(mixed), "only the unreadable entry is named: " + both(mixed)[-500:])
    published = plan(r, f, plan_task("HACK-074", "server/a.js"))
    expect(published.returncode == 0, "a task inside is published: " + both(published)[-400:])
    amend = plan(r, f, plan_task("HACK-074", "server/a.js, /etc/a.js"), "--amend")
    expect(amend.returncode != 0 and "HACK-074 writes /etc/a.js, which cannot be read" in both(amend), "amend refuses it too: " + both(amend)[-500:])
    return "3 shapes read as nothing refused in check, publish and amend"


def a_refusal_shows_the_path_as_written(r):
    f = make(r, "shown", PILOT)
    out = plan(r, f, plan_task("HACK-080", "./web/a.js") + plan_task("HACK-081", "*") + plan_task("HACK-082", "web/"), "--check")
    text = both(out)
    for words in ("HACK-080 writes ./web/a.js (read as web/a.js), outside Pilot-Paths (server/)", "HACK-081 writes * (read as .), outside Pilot-Paths (server/)",
                  "HACK-082 writes web/, outside Pilot-Paths (server/)"):
        expect(words in text, "%r is said: %s" % (words, text[-1000:]))
    return "the written form, and its reading when it differs"


def a_pilot_folder_the_base_lacks_is_said(r):
    f = make(r, "missing", "nowhere/")
    out = plan(r, f, plan_task("HACK-090", "server/a.js"), "--check")
    text = both(out)
    expect(out.returncode != 0 and "Pilot-Paths in .uak/PROJECT.md names nowhere, which does not exist in the base (main)" in text, "the folder is named: " + text[-800:])
    expect("outside Pilot-Paths" not in text, "no 'outside' sentence for it: " + text[-800:])
    set_pilot(r, f, "SERVER/")
    ok = plan(r, f, plan_task("HACK-090", "Server/a.js"), "--check")
    expect(ok.returncode == 0, "names are compared folded: " + both(ok)[-600:])
    return "the missing folder is said at the plan check; case is folded"


TESTS = [a_task_outside_the_pilot_fails_the_plan_check, amend_cannot_leave_the_pilot, claim_refuses_outside_the_pilot,
         extend_refuses_outside_the_pilot, no_pilot_is_the_whole_repository, a_pilot_that_cannot_be_read_stops_the_plan,
         an_entry_read_as_nothing_is_refused, a_refusal_shows_the_path_as_written, a_pilot_folder_the_base_lacks_is_said]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    tmp = tempfile.mkdtemp(prefix="uak-pilot-")
    try:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.1fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:3000]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, selected))
    finally:
        rmtree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("PILOT_PATHS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
