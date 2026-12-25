#!/usr/bin/env python3
"""UAK-419: the reason of `uak integrate ID --reason TEXT` is a real one, cleaned, cut at 300 characters, and written.
Read on 2026-12-15 (main 0349420e1): a reason of spaces passed as one; control bytes and a text of any length went into
DECISIONS.md and the rejecter's message as given; for an AVAILABLE task the kit's own sentence replaced the person's reason,
which was written nowhere. A reason the table of PROTOCOL.md does
not ask for is still accepted and written nowhere, that of an AVAILABLE task aside.

Real Git, a local bare remote; the boards of test_integrate_outside."""
import argparse
import os
import stat
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_outside import approve, commit_file, fx, record, seed, seed_pull, squash_into_main, task_in_review
from test_integrate_unreviewed import human, landed, marathon

HIDDEN = "\u200b\u2060"  # characters nobody sees
BLANKS = ["   ", " \t\n\r ", "\u00a0\u3000 \u2003", HIDDEN, " \x07 "]


def text(out):
    return out.stdout + out.stderr


def decisions(f):
    has = f.r.g(f.remote, "cat-file", "-e", "claims:DECISIONS.md", allowed=(0, 1, 128)).returncode == 0
    return f.show("DECISIONS.md") if has else ""


def reasons(f, task="HACK-001"):
    """What follows `Why: ` in the lines of DECISIONS.md of this task."""
    return [l.split(" | Why: ", 1)[1] for l in decisions(f).split("\n") if " | %s | " % task in l and " | Why: " in l]


def available(r, name, mode="sprint"):
    """HACK-001 never claimed; its branch feat/hack-001 was merged into main by hand."""
    f = fx(r, name)
    seed_pull(r, f)
    seed(r, f, "checkout", "-q", "-b", "feat/hack-001")
    commit_file(r, f.seed, "src/one.txt", "built by a human\n", "HACK-001: built outside the claim")
    seed(r, f, "push", "-q", "origin", "feat/hack-001")
    seed(r, f, "checkout", "-q", "main")
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "feat/hack-001")
    seed(r, f, "push", "-q", "origin", "main")
    if mode == "marathon":
        marathon(r, f)
    return f


def rejected(r, name):
    """HACK-001 in REVIEW, rejected by agent-2, and merged all the same."""
    f = fx(r, name)
    tip = task_in_review(r, f)
    f.hack(0, "register-reviewer", "agent-2", human=True, now=1000011)
    out = r.run([r.bash, ".uak/bin/uak", "review", "HACK-001", "--sha", tip, "--verdict", "reject", "--cause", "other", "--note", "x.sh:1 fails"],
                cwd=f.clones[1], env={"UAK_AGENT": "agent-2", "UAK_NOW": "1000020", "UAK_REMOTE": "origin", "UAK_HUMAN": ""}, allowed=None)
    expect(out.returncode == 0, "the reject: " + text(out))
    seed_pull(r, f)
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "origin/" + f.branches[0])
    seed(r, f, "push", "-q", "origin", "main")
    return f


def a_reason_of_spaces_is_refused(r):
    f = landed(r, "rc-marathon")
    marathon(r, f)
    g = rejected(r, "rc-reject")
    for board, blanks in ((f, BLANKS), (g, BLANKS[:1])):
        before, none = decisions(board), human(r, board)
        expect(none.returncode == 3 and "--reason" in text(none), "no reason is refused: " + text(none))
        for blank in blanks:
            out = human(r, board, "--reason", blank)
            expect(out.returncode == 3 and text(out).splitlines()[0] == text(none).splitlines()[0], "%r is refused with the sentence of a missing reason: %s" % (blank, text(out)))
        expect("State: INTEGRATED" not in record(board, "HACK-001") and decisions(board) == before, "nothing is written")
    return "%d blank reasons in marathon, one over a reject" % len(BLANKS)


def control_bytes_in_a_reason_are_cleaned(r):
    f = rejected(r, "rc-control")
    out = human(r, f, "--reason", "  the \x1b[31mreject\x07 is\u202e about\nanother\tfile: señal  ")
    expect(out.returncode == 0, "recorded: " + text(out))
    want = "the ?[31mreject? is? about another file: señal"
    expect(reasons(f) == [want], "DECISIONS.md: %r" % reasons(f))
    sent = [l for l in f.show("inbox/log.md").split("\n") if "over your reject" in l]
    expect(len(sent) == 1 and sent[0].endswith(": " + want), "the message to the rejecter: %r" % sent)
    for path in ("DECISIONS.md", "inbox/log.md"):
        bad = [c for c in f.show(path) if (ord(c) < 32 and c != "\n") or ord(c) in (0x7F, 0x202E)]
        expect(not bad, "%s holds %r" % (path, bad))
    return "DECISIONS.md and the message"


def a_long_reason_is_cut_at_300(r):
    f = rejected(r, "rc-long")
    out = human(r, f, "--reason", "ñ" * 412)
    expect(out.returncode == 0, "recorded: " + text(out))
    want = "ñ" * 300 + "… (cut: 112 characters)"
    expect(reasons(f) == [want], "300 characters, not bytes, and it says so: %r" % reasons(f))
    expect(want in f.show("inbox/log.md") and "ñ" * 301 not in f.show("inbox/log.md"), "the message too")
    g = available(r, "rc-300")
    human(r, g, "--reason", "x" * 300)
    expect(reasons(g) == ["x" * 300], "300 fit whole: %r" % reasons(g))
    return "412 and 300 characters"


def first_push_loses(r):
    """A git whose first push to claims is answered as if another agent had pushed before: the transaction runs again."""
    d = r.scratch / "racing-git"
    d.mkdir()
    done = d / "done"
    (d / "git").write_text("#!/usr/bin/env bash\ncase \" $* \" in *' push '*'refs/heads/claims '*) [ -f '%s' ] || { : > '%s'; echo '! [rejected] (fetch first)'; exit 1; };; esac\n"
                           "exec '%s' \"$@\"\n" % (done.as_posix(), done.as_posix(), Path(r.git).as_posix()), encoding="utf-8", newline="\n")
    (d / "git").chmod((d / "git").stat().st_mode | stat.S_IXUSR)
    return done, {"PATH": d.as_posix() + (";" if os.name == "nt" else ":") + r.env["PATH"]}


def the_reason_of_an_available_task_is_written(r):
    f = available(r, "rc-available")
    done, env = first_push_loses(r)
    r.env, kept = dict(r.env, **env), r.env
    try:
        out = human(r, f, "--reason", "built by hand  " + "y" * 300)
    finally:
        r.env = kept
    expect(out.returncode == 0 and done.exists() and "attempt 2" in text(out), "sprint, at the second attempt: " + text(out))
    want = "built by hand  " + "y" * 285 + "… (cut: 15 characters)"
    expect(reasons(f) == [want], "a retry keeps the person's reason, cut once: %r" % reasons(f))
    g = available(r, "rc-available-m", "marathon")
    out = human(r, g, "--reason", "built by hand")
    expect(out.returncode == 0 and reasons(g) == ["built by hand"], "marathon: %s %r" % (text(out), reasons(g)))
    # With none, as before: accepted, and the kit's sentence is not passed off as a person's reason in sprint, retry or not.
    n = available(r, "rc-available-n")
    done.unlink()
    r.env, kept = dict(r.env, **env), r.env
    try:
        out = human(r, n, "--reason", " ")
    finally:
        r.env = kept
    expect(out.returncode == 0 and "attempt 2" in text(out) and not reasons(n), "no reason, no line: %s %r" % (text(out), reasons(n)))
    return "sprint with a retry, marathon, none given"


def a_reason_nobody_asks_for_is_written_nowhere(r):
    f = fx(r, "rc-approved")
    tip = task_in_review(r, f)
    approve(r, f, "HACK-001", tip)
    squash_into_main(r, f, f.branches[0])
    out = human(r, f, "--reason", "the owner is offline")
    expect(out.returncode == 0 and "Unreviewed" not in record(f, "HACK-001"), "recorded as reviewed: " + text(out))
    expect(not reasons(f) and "the owner is offline" not in f.show("inbox/log.md") + record(f, "HACK-001"), "PROTOCOL.md, accepted and written nowhere: " + decisions(f))
    return "reviewed work"


TESTS = [a_reason_of_spaces_is_refused, control_bytes_in_a_reason_are_cleaned, a_long_reason_is_cut_at_300,
         the_reason_of_an_available_task_is_written, a_reason_nobody_asks_for_is_written_nowhere]
# About 60 s a case on the Windows machines: the bytes of a reason and the retry run there, the counting and the wording do not.
NOT_ON_WINDOWS = {a_reason_of_spaces_is_refused, a_long_reason_is_cut_at_300, a_reason_nobody_asks_for_is_written_nowhere}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-reason-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            if os.name == "nt" and test in NOT_ON_WINDOWS:
                print("SKIP %s (Windows: the same lines run on Linux and macOS)" % test.__name__)
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("INTEGRATE_REASON_CLEAN_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
