#!/usr/bin/env python3
"""UAK-420: the name of an unstable job is text from the forge: the merge train shows and records it cleaned.
A check's name (`x(log:`, one with a backtick pair or an ESC byte) went as it is into the UNSTABLE: lines, the TRAIN: line
and the claims' meta/unstable.md. Each name now goes through rm_reason_text; the decisions stay on the raw names.

  unstable_job_names_are_shown_cleaned  a whole `uak merge` with the engine ci (the stand-in gh of test_merge_train.py): the
                                        red check runs again, passes, the candidate lands and the name is shown cleaned. Not
                                        on Windows (its real merges take minutes there); the same lines from the harness are
  unstable_md_holds_the_cleaned_name    rm_train_run on a candidate already built and tested: the record holds the cleaned
                                        name, once per candidate, and a raw name an older uak recorded is shown cleaned
  ordinary_names_give_mains_lines       names with nothing to clean: every line and the record as main wrote them"""
import argparse
import os
import tempfile
from pathlib import Path

import test_merge_train as train
from test_hack import Runner, expect, resolve_binary

TICK, ESC, MARK = chr(96), chr(27), "(log" + ":"
DIRTY = "x" + TICK + "uak integrate" + TICK + ESC + "[31m" + MARK
# What rm_reason_text makes of it: the pair as quotes, the ESC byte a ?, the marker closed.
CLEAN = "x'uak integrate'?[31m(log):"
RAW = (TICK, ESC, MARK + " ", MARK + ",")
HEAD = "# Unstable jobs: failed, then passed when run again alone with no change (uak merge, UAK-228)"
# $1 the kit's bin, $2 a work dir, $3 the unstable names joined with |, $4 the candidate. rm_train_run with what builds, tests
# and publishes replaced: it says its lines, and the claims' transaction writes its records in $2/tx.
HARNESS = r'''UAK_BIN=$1 W=$2 NAMES=$3 CAND=$4
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/done.sh lib/github.sh; do
  . "$UAK_BIN/$l" || exit 9
done
ID=HACK-001 AGENT=agent-1 BASE=main NOW=1003100 TX=$W/tx TXROOT=$W/txroot RM_ENGINE=local RM_HELD=yes RM_TRAIN_FIRST=HACK-001
mkdir -p "$TX/tasks" "$TX/claims" "$TX/queue" "$TXROOT/train" || exit 8
printf '%s\n' 'ID: HACK-001' 'State: INTEGRATED' > "$TX/tasks/HACK-001.md"
printf '%s\n' 'Approved-By: judge' "Commit: $CAND" > "$TXROOT/train/HACK-001.md"
clock_now() { :; }
task_file() { printf '%s\n' "$TX/tasks/$ID.md"; }
rm_train_build() { RM_TRAIN_IDS=HACK-001 RM_TRAIN_COMMITS=$CAND RM_TRAIN_BASE=0123456789abcdef; }
rm_train_local() { RM_TRAIN_UNSTABLE=$NAMES RM_TRAIN_GREEN=1; }
rm_coord_update() { [ "$1" != train_finalize ] || rm_train_side_records; }
rm_train_run
'''


def land(r, name, names, cand="a" * 40):
    """The lines of one landing with the unstable jobs NAMES, and the claims' unstable.md after it."""
    work = r.scratch / name
    work.mkdir(exist_ok=True)
    h = r.scratch / "harness.sh"
    h.write_text(HARNESS, encoding="utf-8", newline="\n")
    out = r.run([r.bash, h.as_posix(), (r.package / ".uak/bin").as_posix(), work.as_posix(), "|".join(names), cand], allowed=None)
    expect(out.returncode == 0, "rm_train_run lands: %s %r" % (out.returncode, (out.stdout + out.stderr)[-1500:]))
    record = work / "tx/meta/unstable.md"
    return out.stdout + out.stderr, record.read_text(encoding="utf-8") if record.exists() else ""


def no_raw(label, text):
    for bit in RAW:
        expect(bit not in text, "%s holds %r: %r" % (label, bit, text[-1500:]))


def unstable_job_names_are_shown_cleaned(r):
    text, _ = land(r, "shown", [DIRTY, "build"])
    no_raw("the lines", text)
    expect("UNSTABLE: %s, build failed, then passed" % CLEAN in text, "each name cleaned: %r" % text)
    expect("on that commit; %s, build failed once and passed" % CLEAN in text, "the TRAIN: line too: %r" % text)
    expect("meta/unstable.md: build 1, %s 1." % CLEAN in text, "the count too: %r" % text)
    if os.name == "nt":
        print("SKIP the whole merge on Windows: its real merges take minutes there; it runs on Linux and macOS")
        return "the lines of the harness"
    scratch = r.scratch / "whole"
    scratch.mkdir()
    train.PACKAGE = r.package
    t = train.runner(scratch)
    f = train.board(t, "unstable-name", 1, project=train.CI_PROJECT, forge=True)
    f.pr = train.GH_PR
    mock = Path(t.env["MOCK_DIR"])
    train.ship(t, f, 0, "HACK-001", 1000100, approve_now=1000200)
    out = train.merge(t, f, 0, "HACK-001", now=1003000)
    cand = train.field(train.show(t, f, "queue/train.md"), "Candidate")
    expect(out.returncode == 3 and cand, "waits for the forge: " + train.both(out))
    checks = mock / ("checks-" + cand)
    checks.write_text("build|completed|success\n%s|completed|failure\n" % DIRTY, encoding="utf-8")
    (mock / "after-rerun").write_text("build|completed|success\n%s|in_progress|\n" % DIRTY, encoding="utf-8")
    (mock / "rerun-sha").write_text(cand, encoding="utf-8")
    out = train.merge(t, f, 0, "HACK-001", now=1003100)
    expect(out.returncode == 3 and (mock / "reruns").read_text(encoding="utf-8").split() == ["77"], "run again once: " + train.both(out))
    checks.write_text("build|completed|success\n%s|completed|success\n" % DIRTY, encoding="utf-8")
    out = train.merge(t, f, 0, "HACK-001", now=1003200)
    text, record = train.both(out), train.show(t, f, "meta/unstable.md")
    expect(out.returncode == 0 and train.main_of(t, f) == cand, "the candidate lands: %r" % text)
    expect("UNSTABLE: %s failed, then passed" % CLEAN in text and "meta/unstable.md: %s 1." % CLEAN in text, "shown cleaned: %r" % text)
    no_raw("the merge's lines", text)
    no_raw("the claims' unstable.md", record)
    expect("| %s | %s |" % (cand, CLEAN) in record, "recorded cleaned: %r" % record)
    return "a whole merge lands with the name cleaned"


def unstable_md_holds_the_cleaned_name(r):
    line = "- 1003100 | %s | %s | HACK-001"
    _, record = land(r, "record", [DIRTY])
    expect(record.splitlines() == [HEAD, line % ("a" * 40, CLEAN)], "the record: %r" % record)
    _, record = land(r, "record", [DIRTY])
    expect(len(record.splitlines()) == 2, "the same candidate and job are recorded once: %r" % record)
    # What an older uak recorded raw stays in the file, and is shown cleaned, counted with the same name.
    with open(str(r.scratch / "record/tx/meta/unstable.md"), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line % ("b" * 40, DIRTY) + "\n")
    text, record = land(r, "record", [DIRTY], cand="c" * 40)
    expect(len(record.splitlines()) == 4 and record.splitlines()[3] == line % ("c" * 40, CLEAN), "another candidate: %r" % record)
    expect("meta/unstable.md: %s 3." % CLEAN in text, "one name, counted together: %r" % text)
    no_raw("the lines", text)
    return "cleaned, once per candidate; an older raw record is shown cleaned"


def ordinary_names_give_mains_lines(r):
    names = ["test (ubuntu, 3.12)", "café menú", "Verify of HACK-002", "$HOME & co\\n"]
    text, record = land(r, "plain", names)
    text, record = land(r, "plain", names[:1], cand="b" * 40)
    line = "- 1003100 | %s | %s | HACK-001"
    expect(record.splitlines() == [HEAD] + [line % ("a" * 40, n) for n in names] + [line % ("b" * 40, names[0])], "the record: %r" % record)
    want = [
        "TRAIN: one candidate of 1 task(s) on main 0123456789ab: HACK-001.",
        "OK merge HACK-001 | INTEGRATED | %s | review judge | atomic claims+main" % ("b" * 40),
        "TRAIN: 1 task(s) landed in one push (HACK-001); main is %s, the commit that was tested (smoke and the Verify of each "
        "task on that commit; %s failed once and passed when run a second time alone, with no change)." % ("b" * 40, names[0]),
        "UNSTABLE: %s failed, then passed run again alone with no change: recorded in claims meta/unstable.md, no task sent back." % names[0]]
    got = text.splitlines()
    expect(got[:4] == want, "main's lines:\nwant %r\ngot  %r" % (want, got))
    counts = got[4].replace("UNSTABLE: times each job is recorded in meta/unstable.md: ", "", 1)
    pieces = ["%s %d" % (n, 2 if n == names[0] else 1) for n in names]
    # `sort` orders the names by the machine's locale: which order is not held, the pieces are.
    left = counts
    for p in pieces:
        expect(left.count(p) == 1, "the count of %r: %r" % (p, got[4]))
        left = left.replace(p, "", 1)
    expect(left == ", , , ." and len(got) == 5, "nothing else in the count: %r" % got)
    return "%d names, every line as main's" % len(names)


TESTS = [unstable_job_names_are_shown_cleaned, unstable_md_holds_the_cleaned_name, ordinary_names_give_mains_lines]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-unstable-") as tmp:
        for test in TESTS:
            scratch = Path(tmp) / test.__name__
            scratch.mkdir()
            runner = Runner(args.package.resolve(), scratch, resolve_binary("bash"), resolve_binary("git"))
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, ascii(str(exc))[:2500]), flush=True)
    print("TRAIN_UNSTABLE_NAMES_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
