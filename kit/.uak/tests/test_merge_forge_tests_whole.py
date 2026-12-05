#!/usr/bin/env python3
"""UAK-281: when the forge tests the candidate whole, the gate's local smoke runs what the change touches.

With `Merge-Engine: ci` and no `Merge-Smoke` line in the base's PROJECT.md, the base moves only to a candidate commit whose
required checks are green on the forge (rm_train_ci). The gate's local smoke is then a filter that saves a forge run, never
the proof: it hands the project's smoke (UAK_SMOKE_TESTS) only the test files `smoke --affected` would choose
(tf_affected_select over the files the candidate changes on its base), and says so in one line and in the record's
`Smoke` field. Whenever the gate cannot tell what the change touches (a diff it cannot read, a changed file no test file
names, a file the selector cannot place, a selector that fails, answers something else or runs over its time) the whole
local smoke runs, as today. `Merge-Engine: human`, `Merge-Smoke: full` and any other value keep the whole suite;
`Merge-Smoke: affected` keeps today's meaning.

  the_ci_engine_runs_only_affected_tests_locally   a real merge on a forge: the smoke gets the one test file that names the
                                                   changed file, Verify runs, the forge's green lands that exact commit
  the_human_engine_runs_the_whole_local_smoke      Merge-Engine human (or none): the whole smoke, no list, no line
  merge_smoke_full_keeps_the_whole_local_suite     Merge-Smoke full (or a typo) under ci: the whole smoke; affected:
                                                   today's choice and words
  the_gate_says_the_forge_tests_the_rest           the line and the note, for a single merge and for a train's commit
  an_all_answer_runs_the_added_tests_and_verify    a file the whole suite depends on: only the test files the candidate
                                                   adds or edits (none: the gate's none-token), each other changed file
                                                   still placed one by one; a real merge shows Verify runs
  a_candidate_red_on_the_forge_does_not_land       the local step passed, the forge red (and red again after its re-run):
                                                   the base never moves, the task is not INTEGRATED
  a_change_the_kit_cannot_place_runs_the_whole_local_smoke  an unreadable diff, no changed file, a file no test names, a
                                                   file the selector cannot place, no test file, test files in two folders
  a_selector_that_fails_or_hangs_runs_the_whole_local_smoke a selector that fails, cannot be loaded, answers garbage or
                                                   an unknown test file, or runs over UAK_SMOKE_SELECT_SECONDS

Real Git. The two real merges reuse test_merge_train's board and forge stand-in; they take over a minute each on Windows
and skip there (the result line says so), as most of test_merge_train does; every other case runs everywhere.
Standard library only. Run: python3 kit/.uak/tests/test_merge_forge_tests_whole.py [--case NAME] [--package KIT]."""
import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_merge_train as mt  # noqa: E402
from test_hack import Failure, expect  # noqa: E402
from test_region_claims import both, field, rmtree, write  # noqa: E402

WINDOWS = os.name == "nt"
PACKAGE = Path(__file__).resolve().parents[2]
_skips = []

# The engine's scope function alone, on a candidate repository: $1 the engine's .uak/bin, $2 the candidate, $3 RM_ENGINE.
# FX_MERGE_SMOKE is the base's Merge-Smoke value (unset: no line); FX_FROM a train's base commit (RM_SMOKE_FROM).
HARNESS = r'''UAK_BIN=$1
. "$UAK_BIN/lib/review-merge.sh" || exit 9
say() { printf 'SAID=%s\n' "$*"; }
coord_source_field() { if [ -n "${FX_MERGE_SMOKE:-}" ]; then printf '%s\n' "$FX_MERGE_SMOKE"; else printf '%s\n' "$2"; fi; }
RM_BUILD=$2 TXROOT=$(mktemp -d)
[ -z "${3:-}" ] || RM_ENGINE=$3
RM_SMOKE_FROM=${FX_FROM:-}
rm_smoke_scope
printf 'NOTE=%s\nTESTS=%s\nNONE=%s\n' "$RM_SMOKE_NOTE" "${RM_SMOKE_TESTS-UNSET}" "${RM_SMOKE_NONE:+token:$(cat "$RM_SMOKE_NONE" 2>/dev/null)}"
rm -rf "$TXROOT"
'''
# A kit laid out as this repository is: the test files under kit/.uak/tests, the gate's smoke at the top.
KIT_FILES = {
    "kit/.uak/bin/lib/core.sh": "# shared by every command\n",
    "kit/.uak/docs/GUIDE.md": "# guide\n",
    "kit/.uak/docs/NOBODY.md": "# no test file names this one\n",
    "kit/.uak/tests/test_names_guide.py": "# reads .uak/docs/GUIDE.md\n",
    "kit/.uak/tests/test_other.py": "# nothing\n",
    "kit/.uak/tests/test_third.py": "# nothing\n",
    "kit/.uak/tests/test_fourth.py": "# nothing\n",
    "src/app.c": "int main(void) { return 0; }\n",
}
AFFECTED_ONE = "affected 1 of 4 test files; the forge tests the candidate whole"


def candidate(r, name, files=None):
    base = Path(tempfile.mkdtemp(prefix="fw-" + name + "-", dir=str(r.scratch)))
    repo = base / "candidate"
    repo.mkdir()
    r.g(repo, "init", "-q")
    r.g(repo, "config", "user.name", "t")
    r.g(repo, "config", "user.email", "t@example.test")
    for rel, text in (files or KIT_FILES).items():
        write(repo, rel, text)
    r.g(repo, "add", "-A")
    r.g(repo, "commit", "-q", "-m", "base")
    (base / "harness.sh").write_text(HARNESS, encoding="utf-8", newline="\n")
    return base, repo


def stage(r, repo, changed=(), added=None):
    """The candidate as the single merge leaves it: the change staged on the base commit."""
    r.g(repo, "reset", "-q", "--hard")
    r.g(repo, "clean", "-q", "-fd")
    for rel in changed:
        p = repo / rel
        p.write_text(p.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
        r.g(repo, "add", "--", rel)
    for rel, text in (added or {}).items():
        write(repo, rel, text)
        r.g(repo, "add", "--", rel)


def scope(r, base, repo, engine="ci", merge_smoke=None, bindir=None, env=None):
    e = {"FX_MERGE_SMOKE": merge_smoke or "", "FX_FROM": ""}
    e.update(env or {})
    bindir = bindir or (r.package / ".uak" / "bin").as_posix()
    out = r.run([r.bash, (base / "harness.sh").as_posix(), bindir, repo.as_posix(), engine], cwd=base, env=e, allowed=None)
    expect(out.returncode == 0, "the harness ran: rc %d %s" % (out.returncode, both(out)[-800:]))
    got = {"SAID": []}
    for line in out.stdout.splitlines():
        k, _, v = line.partition("=")
        if k == "SAID":
            got["SAID"].append(v)
        elif k in ("NOTE", "TESTS", "NONE"):
            got[k] = v
    got["raw"] = out.stdout
    return got


def is_whole(got, label, note_starts="full"):
    expect(got["NOTE"].startswith(note_starts) and got["TESTS"] == "UNSET" and got["NONE"] == "" and not got["SAID"],
           "%s: the whole local smoke, no list, no line: %s" % (label, got["raw"]))


# ------------------------------------------------------------------------------------------------- engine cases
def the_human_engine_runs_the_whole_local_smoke(r):
    base, repo = candidate(r, "human")
    stage(r, repo, ["kit/.uak/docs/GUIDE.md"])
    got = scope(r, base, repo, engine="human")
    is_whole(got, "Merge-Engine human")
    expect(got["NOTE"] == "full", "today's note: " + got["raw"])
    got = scope(r, base, repo, engine="")
    is_whole(got, "no Merge-Engine read")
    expect(got["NOTE"] == "full", "today's note: " + got["raw"])
    # The same change under ci is chosen: the engine, nothing else, makes the difference.
    expect(scope(r, base, repo)["NOTE"] == AFFECTED_ONE, "under ci the same change is affected")
    return "human: full, no list"


def merge_smoke_full_keeps_the_whole_local_suite(r):
    base, repo = candidate(r, "full")
    stage(r, repo, ["kit/.uak/docs/GUIDE.md"])
    for value in ("full", "Full", "fulll", "all"):
        got = scope(r, base, repo, merge_smoke=value)
        is_whole(got, "Merge-Smoke: %s under ci" % value)
        expect(got["NOTE"] == "full", "today's note for %s: %s" % (value, got["raw"]))
    got = scope(r, base, repo, merge_smoke="affected")
    expect(got["NOTE"] == "affected 1 of 4 test files" and got["TESTS"] == "test_names_guide" and not got["SAID"],
           "Merge-Smoke: affected keeps today's choice and words under ci: " + got["raw"])
    got = scope(r, base, repo, engine="human", merge_smoke="affected")
    expect(got["NOTE"] == "affected 1 of 4 test files", "and under human: " + got["raw"])
    return "full, typos and other words keep the whole suite; affected as today"


def the_gate_says_the_forge_tests_the_rest(r):
    base, repo = candidate(r, "says")
    stage(r, repo, ["kit/.uak/docs/GUIDE.md"])
    got = scope(r, base, repo)
    expect(got["NOTE"] == AFFECTED_ONE and got["TESTS"] == "test_names_guide" and got["NONE"] == "",
           "the note is the record's Smoke value and the list goes to smoke: " + got["raw"])
    expect(got["SAID"] == ["Smoke: " + AFFECTED_ONE], "one line in the gate's output: %s" % got["SAID"])
    # A train's commit: what it changes on the train's base (RM_SMOKE_FROM), two commits deep.
    r.g(repo, "commit", "-q", "-m", "first task")
    first = r.g(repo, "rev-parse", "HEAD~1").stdout.strip()
    write(repo, "kit/.uak/tests/test_other.py", "# nothing\n# second task\n")
    r.g(repo, "commit", "-q", "-am", "second task")
    got = scope(r, base, repo, env={"FX_FROM": first})
    expect(got["NOTE"] == "affected 2 of 4 test files; the forge tests the candidate whole" and
           got["TESTS"] == "test_names_guide test_other", "a train's commit, from the train's base: " + got["raw"])
    return got["SAID"][0]


def an_all_answer_runs_the_added_tests_and_verify(r):
    base, repo = candidate(r, "all")
    rest = "(the ones the candidate adds or edits: it changes a file the whole suite depends on); the forge runs the rest and tests the candidate whole"
    stage(r, repo, ["kit/.uak/bin/lib/core.sh", "kit/.uak/tests/test_other.py"], added={"kit/.uak/tests/test_new_one.py": "# new\n"})
    got = scope(r, base, repo)
    expect(got["NOTE"] == "affected 2 of 5 test files " + rest and got["TESTS"] == "test_new_one test_other",
           "the added and the edited test files only: " + got["raw"])
    expect(got["SAID"] == ["Smoke: " + got["NOTE"]], "said in one line: %s" % got["SAID"])
    stage(r, repo, ["kit/.uak/bin/lib/core.sh"])
    got = scope(r, base, repo)
    expect(got["NOTE"] == "affected 0 of 4 test files " + rest and got["TESTS"] == "UNSET" and got["NONE"] == "token:affected-none",
           "no test file added or edited: the gate's none-token, no list: " + got["raw"])
    # Each other changed file is still placed: one the gate cannot place, or that no test names, runs the whole smoke.
    for other in ("kit/.uak/docs/NOBODY.md", "src/app.c"):
        stage(r, repo, ["kit/.uak/bin/lib/core.sh", other])
        is_whole(scope(r, base, repo), "a shared file with %s" % other)
    # A guide change with a shared file: the shared file wins (the added/edited rule), the guide is placed and passes.
    stage(r, repo, ["kit/.uak/bin/lib/core.sh", "kit/.uak/docs/GUIDE.md"])
    got = scope(r, base, repo)
    expect(got["NOTE"] == "affected 0 of 4 test files " + rest, "a placed file beside a shared one: " + got["raw"])
    if WINDOWS:
        _skips.append("an_all_answer_runs_the_added_tests_and_verify real merge")
        print("SKIP an_all_answer_runs_the_added_tests_and_verify real merge (over a minute on Windows; runs on Linux and macOS)", flush=True)
        return "engine cases; real merge skipped on Windows"
    f, out, logs = real_merge(r, "fw-all", ".uak/tests/zq-data.txt")
    seen = logs["smoke"].read_text(encoding="utf-8")
    expect("TESTS=UNSET NONE=set" in seen, "the gate's smoke got the none-token: " + seen)
    expect(logs["verify"].exists() and "verified" in logs["verify"].read_text(encoding="utf-8"), "Verify ran: " + both(out)[-600:])
    expect("Smoke: affected 0 of " in both(out) and "the forge runs the rest and tests the candidate whole" in both(out), "the line: " + both(out)[-800:])
    _real["all"] = f
    return "added/edited only; none-token; Verify ran on a real merge"


# ------------------------------------------------------------------------------------------------- the safe side
def a_change_the_kit_cannot_place_runs_the_whole_local_smoke(r):
    base, repo = candidate(r, "place")
    stage(r, repo, ["kit/.uak/docs/GUIDE.md"])
    got = scope(r, base, repo, env={"FX_FROM": "0123456789abcdef0123456789abcdef01234567"})
    is_whole(got, "a diff that cannot be read")
    expect(got["NOTE"] == "full (changed files not readable)", got["raw"])
    stage(r, repo)
    is_whole(scope(r, base, repo), "no changed file read")
    stage(r, repo, ["kit/.uak/docs/NOBODY.md"])
    got = scope(r, base, repo)
    is_whole(got, "a changed file no test file names")
    stage(r, repo, ["kit/.uak/docs/GUIDE.md", "kit/.uak/docs/NOBODY.md"])
    is_whole(scope(r, base, repo), "a named file beside one no test names")
    stage(r, repo, ["src/app.c"])
    is_whole(scope(r, base, repo), "a file the selector cannot place")
    stage(r, repo, ["kit/.uak/docs/GUIDE.md"], added={"web/.uak/tests/test_web.py": "# GUIDE.md\n"})
    is_whole(scope(r, base, repo), "test files in two folders")
    # The second folder already on the base, the change only a guide its tests name: still the whole smoke.
    base3, repo3 = candidate(r, "twofolders", dict(KIT_FILES, **{"web/.uak/tests/test_web.py": "# GUIDE.md\n"}))
    stage(r, repo3, ["kit/.uak/docs/GUIDE.md"])
    got = scope(r, base3, repo3)
    is_whole(got, "test files in two folders on the base")
    expect(got["NOTE"] == "full (test files in more than one folder)", got["raw"])
    base2, repo2 = candidate(r, "notests", {"kit/.uak/docs/GUIDE.md": "# guide\n", "src/app.c": "int x;\n"})
    stage(r, repo2, ["kit/.uak/docs/GUIDE.md"])
    is_whole(scope(r, base2, repo2), "no test file")
    return "unreadable diff, none changed, no test names it, cannot place, two folders, no tests: full"


def a_selector_that_fails_or_hangs_runs_the_whole_local_smoke(r):
    base, repo = candidate(r, "selector")
    stage(r, repo, ["kit/.uak/docs/GUIDE.md"])
    real = r.package / ".uak" / "bin" / "lib"
    cases = {
        "fails": "tf_affected_select() { printf 'test_names_guide.py\\tnames it\\n'; return 4; }\n",
        "garbage": "tf_affected_select() { printf 'the selector says something else\\n'; }\n",
        "unknown": "tf_affected_select() { printf 'test_not_here.py\\tnames it\\n'; }\n",
        "no reason": "tf_affected_select() { printf 'test_names_guide.py\\n'; }\n",
        "hangs": "tf_affected_select() { sleep 20; printf 'test_names_guide.py\\tnames it\\n'; }\n",
        "missing": None,
    }
    for label, body in cases.items():
        bindir = base / ("bin-" + label.replace(" ", "-"))
        (bindir / "lib").mkdir(parents=True)
        shutil.copy2(str(real / "review-merge.sh"), str(bindir / "lib" / "review-merge.sh"))
        if body is not None:
            text = (real / "tests.sh").read_text(encoding="utf-8")
            (bindir / "lib" / "tests.sh").write_text(text + "\n" + body, encoding="utf-8", newline="\n")
        t0 = time.monotonic()
        got = scope(r, base, repo, bindir=bindir.as_posix(), env={"UAK_SMOKE_SELECT_SECONDS": "2"})
        took = time.monotonic() - t0
        is_whole(got, "a selector that %s" % label)
        if label == "hangs":
            expect(took < 15, "stopped at its bound, not after 20 s: %.1fs" % took)
    # The bound read from the environment: a word is the default (the real selector is fast), never 0 s.
    got = scope(r, base, repo, env={"UAK_SMOKE_SELECT_SECONDS": "soon"})
    expect(got["NOTE"] == AFFECTED_ONE, "a bound that is not a number is the default: " + got["raw"])
    return "failed, unloadable, garbage, unknown file, no reason, over its bound: full"


# ------------------------------------------------------------------------------------------------- real merges
_real = {}
SMOKE_LOGGING = ("#!/usr/bin/env bash\nset -eu\ncd \"$(dirname \"$0\")/../..\"\n"
                 "printf 'TESTS=%%s NONE=%%s\\n' \"${UAK_SMOKE_TESTS-UNSET}\" \"${UAK_SMOKE_GATE_NONE:+set}\" >> '%s'\n"
                 "echo FIXTURE_PRODUCT_PASS\n")


def real_merge(r, name, path, extra_seed=None):
    """One task on a forge (Merge-Engine: ci, no Merge-Smoke line) changes PATH; the gate's smoke and the task's Verify
    write what they got outside the repository. Returns after the first merge (the forge tests the candidate)."""
    logs = {"smoke": r.scratch / (name + "-smoke.log"), "verify": r.scratch / (name + "-verify.log")}
    seed = {".uak/bin/smoke": SMOKE_LOGGING % logs["smoke"].as_posix()}
    seed.update(extra_seed or {})
    verify = {"HACK-001": "grep -q ready-HACK-001 %s && echo verified >> '%s'" % (path, logs["verify"].as_posix())}
    f = mt.board(r, name, 1, verify=verify, project=mt.CI_PROJECT, forge=True, paths={"HACK-001": path}, seed=seed)
    f.pr = mt.GH_PR
    f.total = len([p for p in (f.seed / ".uak" / "tests").iterdir() if p.name.startswith("test_") and p.name.endswith(".py")])
    mt.ship(r, f, 0, "HACK-001", 1000100, files={path: "ready-HACK-001\n"}, approve_now=1000200)
    out = mt.merge(r, f, 0, "HACK-001", now=1003000)
    expect(out.returncode == 3 and "MERGE_WAIT HACK-001 | TRAIN: candidate" in both(out), "the forge tests it: " + both(out)[-800:])
    expect(mt.main_of(r, f) == f.main_head, "the base stays while the forge runs")
    return f, out, logs


def the_ci_engine_runs_only_affected_tests_locally(r):
    if WINDOWS:
        _skips.append("the_ci_engine_runs_only_affected_tests_locally")
        print("SKIP the_ci_engine_runs_only_affected_tests_locally (a real merge: over a minute on Windows; runs on Linux and macOS)", flush=True)
        return "skipped on Windows"
    # The names are built here so that this file, copied into the fixture with the kit's tests, does not name them.
    doc = "docs/" + "zq" + "-forge-" + "guide.md"
    named = "test_" + "zq" + "_names_guide"
    f, out, logs = real_merge(r, "fw-ci", doc, {doc: "base of the guide\n", ".uak/tests/%s.py" % named: "# reads %s\n" % doc})
    seen = logs["smoke"].read_text(encoding="utf-8")
    expect(seen.splitlines() == ["TESTS=%s NONE=" % named], "the smoke got the one test file that names the change: " + seen)
    expect("verified" in logs["verify"].read_text(encoding="utf-8"), "Verify ran")
    note = "affected 1 of %d test files; the forge tests the candidate whole" % f.total
    expect(("Smoke: " + note) in out.stdout.splitlines(), "the gate's line: " + out.stdout[-800:])
    cand = field(mt.show(r, f, "queue/train.md"), "Candidate")
    (Path(r.env["MOCK_DIR"]) / ("checks-" + cand)).write_text("build|completed|success\n", encoding="utf-8")
    out = mt.merge(r, f, 0, "HACK-001", now=1003100)
    expect(out.returncode == 0 and mt.main_of(r, f) == cand, "the forge's green lands that exact commit: " + both(out)[-800:])
    rec = mt.show(r, f, "tasks/HACK-001.md")
    expect(field(rec, "State") == "INTEGRATED" and field(rec, "Smoke") == note, "the record's Smoke field: " + rec[-800:])
    return "smoke got %s; %s" % (named, note)


def a_candidate_red_on_the_forge_does_not_land(r):
    if WINDOWS:
        _skips.append("a_candidate_red_on_the_forge_does_not_land")
        print("SKIP a_candidate_red_on_the_forge_does_not_land (a real merge: over a minute on Windows; runs on Linux and macOS)", flush=True)
        return "skipped on Windows"
    f = _real.get("all")
    if f is None:
        f = real_merge(r, "fw-red", ".uak/tests/zq-data.txt")[0]
    mock = Path(r.env["MOCK_DIR"])
    cand = field(mt.show(r, f, "queue/train.md"), "Candidate")
    expect(cand, "a candidate on the forge")
    (mock / ("checks-" + cand)).write_text("build|completed|failure\n", encoding="utf-8")
    (mock / "rerun-sha").write_text(cand, encoding="utf-8")
    texts = []
    for now in (1003200, 1003300, 1003400):
        out = mt.merge(r, f, 0, "HACK-001", now=now)
        texts.append(both(out))
        expect(mt.main_of(r, f) == f.main_head, "the base never moves to a candidate red on the forge: " + both(out)[-800:])
        expect(mt.state(r, f, "HACK-001") != "INTEGRATED", "not INTEGRATED: " + both(out)[-800:])
    expect(any("MERGE_RETURNED HACK-001" in t for t in texts), "red again after its re-run: sent back: " + texts[-1][-800:])
    return "the local step passed, the forge red: nothing landed, sent back"


CASES = [the_human_engine_runs_the_whole_local_smoke, merge_smoke_full_keeps_the_whole_local_suite,
         the_gate_says_the_forge_tests_the_rest, a_change_the_kit_cannot_place_runs_the_whole_local_smoke,
         a_selector_that_fails_or_hangs_runs_the_whole_local_smoke, an_all_answer_runs_the_added_tests_and_verify,
         a_candidate_red_on_the_forge_does_not_land, the_ci_engine_runs_only_affected_tests_locally]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", action="append")
    parser.add_argument("--package", type=Path, default=PACKAGE)
    args = parser.parse_args()
    mt.PACKAGE = args.package.resolve()
    failed = 0
    scratch = Path(tempfile.mkdtemp(prefix="uak-forge-whole-"))
    try:
        r = mt.runner(scratch)
        for case in CASES:
            if args.case and case.__name__ not in args.case:
                continue
            t0 = time.monotonic()
            try:
                said = case(r)
                print("PASS %s (%.1fs): %s" % (case.__name__, time.monotonic() - t0, said), flush=True)
            except Failure as e:
                failed += 1
                print("FAIL %s (%.1fs): %s" % (case.__name__, time.monotonic() - t0, str(e)[:3000]), flush=True)
    finally:
        rmtree(scratch)
    print("MERGE_FORGE_WHOLE_RESULT %s failed=%d skipped=%d%s" % (
        "PASS" if not failed else "FAIL", failed, len(_skips), (" (%s)" % "; ".join(_skips)) if _skips else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
