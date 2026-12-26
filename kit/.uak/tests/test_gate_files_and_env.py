#!/usr/bin/env python3
"""UAK-460: `Gate-Files:` of the base's PROJECT.md names git-ignored files that the merge gate copies into its candidate while
the smoke or a Verify runs, and a tool or file the gate's machine lacks is said as `ENV:`, not as red code. Of 57 gate
refusals in eight projects, 20 were a red smoke or Verify, several for a local.properties, a tool or a Node that the
candidate did not have (2026-12-16).

  gate_files_reach_the_candidate       red with `ENV:` without the line; with it the merge lands, one file from the owner's
                                       worktree (a link to the main checkout's, as wt new leaves) and one from the main checkout;
                                       neither is committed, and a generator, whose output is committed, sees none
  a_missing_tool_is_an_env_reason      a Verify, a smoke and a train; an ordinary red keeps its sentence
  tracked_or_absent_files_are_skipped  each with its line in the gate log: tracked, absent, not ignored, absolute, climbing, Git's
                                       and the gate's own, a folder, a pipe, over 1 MB, a link to nothing or out of the checkout
                                       or of the candidate; a Worktree on claims that is another repository is not read; the
                                       person's files stay as they were
  a_verify_cannot_write_the_persons_file  a Verify that writes to the files, and changes their mode: the person's keep both
  a_train_reads_the_worktree_of_each_owner  the Verify of the second task gets the file of its own owner's worktree
  no_content_leaves_the_gate           a Verify that prints such a file, whole or in part: nothing of it in the output, the kept
                                       log, claims or the base, also when the file changed meanwhile; a file the kit cannot check
                                       shows no line at all
  an_interrupted_gate_leaves_no_file   stopped while the Verify runs: the gate's folder is gone and the person's file is not

On Windows the file keeps what that system can answer differently (331 s whole, run 51932298057): the copy and the landing, the
paths refused, the train, a file with CRLF in a log and the words of cmd.exe; each case says what it leaves to the others.

Real Git, a local bare remote. Standard library only. Run: python3 kit/.uak/tests/test_gate_files_and_env.py [--case NAME]."""
import argparse
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_review_merge as rm  # noqa: E402
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_tokens_coverage import remove_tree  # noqa: E402
from test_v43 import push_main  # noqa: E402

LACKS = "ENV: the gate's machine lacks it; the owner runs uak merge %s on a machine that has it, or add the file to Gate-Files. "
# Made-up values, none a real key: a password in an address, a short word, a long value, a quoted JSON one.
PASS, PIN, LONG = "wq7" + "tulip", "zu9k", "Lk3v" * 3 + "-" + "marigold" * 2
SECRETS = "# made for this test\nDB_URL=postgres://ana:%s@db.invalid/app\nPIN=%s\nexport LONG=\"%s\"\n{\"inner\": \"%s\"}\n" % (
    PASS, PIN, LONG, "orchid77")
PIECES = (PASS, PIN, LONG, LONG[3:17], "orchid77")


def both(out):
    return "rc %s: %s%s" % (out.returncode, out.stdout[-1800:], out.stderr[-1800:])


def project(r, name, verify, gate_files=None, smoke=None, more=None, count=1):
    """HACK-001 approved, its Verify the given command; .gitignore and PROJECT.md on the base."""
    f = rm.fixture(r, name, count=count)
    f.temp = f.base / "temp"
    f.temp.mkdir()
    tasks = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    was = 'test "$(cat src/value-1.txt)" = ready-HACK-001'
    expect(tasks.count(was) == 1, "the fixture's Verify")
    files = {".uak/TASKS.md": tasks.replace(was, verify), ".gitignore": "local.properties\n*.env\n.env\n", **(more or {})}
    if smoke:
        files[".uak/bin/smoke-project"] = smoke
    if gate_files:
        files[".uak/PROJECT.md"] = (f.seed / ".uak/PROJECT.md").read_text(encoding="utf-8") + gate_files
    push_main(f, files, "The project's rules")
    for w in f.worktrees:
        r.g(w, "merge", "-q", "--no-edit", "origin/main")
    tip = rm.ready(f, 0, "HACK-001")
    rm.judge(f)
    rm.approve(f, "HACK-001", tip)
    return f


def merge_env(f, now):
    return {"UAK_AGENT": "agent-1", "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": "", "TMPDIR": str(f.temp)}


def merge(f, now=1000030):
    out = f.r.run([f.r.bash, ".uak/bin/uak", "merge", "HACK-001"], cwd=f.worktrees[0], env=merge_env(f, now), allowed=None)
    left = [p.name for p in f.temp.glob("hack.*")]
    expect(not left, "the gate's folder is gone: %s" % left)
    return out


def reason(f):
    text = f.r.g(f.remote, "show", "claims:queue/HACK-001.md").stdout
    return re.search(r"(?m)^Reason: (.*)$", text).group(1)


def kept_log(f):
    logs = sorted(f.clones[0].glob(".git/**/uak-out/gate-*.log"))
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in logs)


def published(f):
    """Every file of every branch of the remote, and every commit message."""
    r, text = f.r, []
    for ref in r.g(f.remote, "for-each-ref", "--format=%(refname)").stdout.split():
        for name in r.g(f.remote, "ls-tree", "-r", "--name-only", ref).stdout.splitlines():
            if name.startswith((".uak/", ".claude/", ".agents/")) and ref != "refs/heads/claims":
                continue  # the kit's own files
            text.append("%s:%s\n%s" % (ref, name, r.g(f.remote, "show", "%s:%s" % (ref, name)).stdout))
        text.append(r.g(f.remote, "log", "--format=%B", ref).stdout)
    return "\n".join(text)


def gate_files_reach_the_candidate(r):
    verify = 'exec 2>/dev/null; grep -q "^sdk.dir" local.properties && grep -q PIN .env || { echo "SDK location not found. Define it in local.properties"; echo "BUILD FAILED"; exit 1; }'
    gen = "if cat .env > gen.txt 2>/dev/null; then :; else echo none > gen.txt; fi"
    f = project(r, "gf-reach", verify, more={"gen.txt": "old\n"})
    main, w = f.clones[0], f.worktrees[0]
    (w / "local.properties").write_text("sdk.dir=/opt/sdk\n", encoding="utf-8")
    (main / ".env").write_text(SECRETS, encoding="utf-8")
    if os.name != "nt":
        (w / ".env").symlink_to(main / ".env")
    out = merge(f)
    said = reason(f)
    expect(out.returncode != 0 and said.startswith(LACKS % "HACK-001" + "Verify / acceptance red: SDK location not found."), "without the line: %r %s" % (said, both(out)))
    push_main(f, {".uak/PROJECT.md": (f.seed / ".uak/PROJECT.md").read_text(encoding="utf-8") + "Gate-Files: local.properties, .env\nGenerated: gen.txt = %s\n" % gen}, "Gate-Files")
    out = merge(f, 1000040)
    expect(out.returncode == 0 and "INTEGRATED" in out.stdout, "with it the merge lands: " + both(out))
    names = r.g(f.remote, "ls-tree", "-r", "--name-only", "main").stdout.split()
    expect("local.properties" not in names and ".env" not in names, "neither is committed")
    expect(r.g(f.remote, "show", "main:gen.txt").stdout == "none\n", "a generator's output is committed, so it sees none")
    expect((main / ".env").read_text(encoding="utf-8") == SECRETS and (w / "local.properties").is_file(), "the person's files are there")
    return "red, then landed; the generator saw none"


UNIT = r'''UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/claim.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
ID=HACK-001 NOW=2000001
'''


def unit(r, text, *args, allowed=(0,)):
    base = Path(tempfile.mkdtemp(prefix="gf-unit-", dir=str(r.scratch)))
    out = r.run([r.bash, "-c", UNIT + text, "_", (r.package / ".uak/bin").as_posix(), *[a.as_posix() if isinstance(a, Path) else a for a in args]],
                cwd=base, allowed=allowed)
    return out.stdout


def a_missing_tool_is_an_env_reason(r):
    got = unit(r, r'''
for l in "x: Command not found" "'vite' is not recognized as an internal or external command" "SDK location not found. Define it" \
  "error: file not found in the list" "3 tests failed"; do rm_env_reason RED ": $l (log: a: not found)"; echo; done
rm_train_test() { RM_TRAIN_JOB='Verify of HACK-007' RM_TRAIN_LINES='sh: 1: vite: not found (log: x)'; return 1; }
RM_TRAIN_IDS=HACK-007; rm_train_local; printf '%s\n' "$RM_TRAIN_WHY"
''').splitlines()
    want = [LACKS % "HACK-001" + "RED"] * 3 + ["RED"] * 2 + [
        LACKS % "HACK-007" + "Verify of HACK-007 failed on the candidate with nothing before it: sh: 1: vite: not found (log: x)"]
    expect(got == want, "the lines that name a missing tool, and a train: %r" % got)
    if os.name == "nt":
        return "the words of each shell, and a train (the two merges run on Linux and macOS: the same code, 60 s here)"
    f = project(r, "gf-tool", "uakfixturetool --check")
    merge(f)
    said = reason(f)
    expect(said.startswith(LACKS % "HACK-001" + "Verify / acceptance red: ") and "uakfixturetool: command not found (log: " in said, "a Verify: %r" % said)
    push_main(f, {".uak/bin/smoke-project": "#!/bin/sh\necho 'sh: 1: vite: not found'\nexit 127\n"}, "A smoke with a tool")
    merge(f, 1000040)
    said = reason(f)
    expect(said.startswith(LACKS % "HACK-001" + "Smoke red or product unverified: sh: 1: vite: not found (log: "), "a smoke: %r" % said)
    push_main(f, {".uak/bin/smoke-project": "#!/bin/sh\necho 'error: 1 test failed'\nexit 1\n"}, "A red smoke")
    merge(f, 1000050)
    said = reason(f)
    expect(said.startswith("Smoke red or product unverified: error: 1 test failed (log: "), "an ordinary red is as it was: %r" % said)
    return "Verify, smoke, train"


def tracked_or_absent_files_are_skipped(r):
    f = project(r, "gf-skip", "echo 'error: red on purpose'; exit 1", "Gate-Files: tracked.txt, absent.env, .env\n", more={"tracked.txt": "of the base\n"})
    (f.clones[0] / ".env").write_text(SECRETS, encoding="utf-8")
    merge(f)
    log = kept_log(f)
    for line in ("Gate-Files: tracked.txt skipped: it is tracked, so the candidate has its own",
                 "Gate-Files: absent.env skipped: no such file in the worktree of the owner or in the main checkout",
                 "Gate-Files: .env is in the candidate, a copy"):
        expect(line in log.splitlines(), "the gate log says %r: %s" % (line, log))
    if os.name == "nt":
        return "tracked, absent (links: not on Windows)"
    # Every other refusal, on a candidate made here.
    base = r.scratch.resolve() / "gf-skip-unit"
    main, cand, tx, out, other = (base / n for n in ("main", "cand", "tx", "outside", "other"))
    for d in (tx, out):
        d.mkdir(parents=True)
    r.g(base, "init", "-q", main)
    (main / ".gitignore").write_text("*.env\n.uak-env\nlinked/\nkeys/\n", encoding="utf-8")
    (main / "sub").mkdir()
    (main / "sub/keep.txt").write_text("x\n", encoding="utf-8")
    (main / "outdir").symlink_to(out)
    r.g(main, "add", "-A")
    r.g(main, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-qm", "base")
    r.g(base, "clone", "-q", main, cand)
    r.g(base, "init", "-q", other)
    for p in (main / "good.env", main / "sub/a b.env", main / "plain.txt", out / "x.env", out / "far.env", main / ".uak-env", other / "only.env"):
        p.write_text("K=v\n", encoding="utf-8")
    (main / "far.env").symlink_to(out / "far.env")
    (main / "gone").mkdir()
    (main / "gone/x.env").write_text("K=v\n", encoding="utf-8")
    (cand / "there.env").write_text("mine\n", encoding="utf-8")
    (main / "there.env").write_text("K=v\n", encoding="utf-8")
    (main / "git.env").symlink_to(main / ".git/config")
    (main / "keys").mkdir()
    (main / "in.env").symlink_to("good.env")
    (main / "lost.env").symlink_to(main / "nowhere")
    os.mkfifo(main / "pipe.env")
    (main / "most.env").write_bytes(b"x" * 1048576)
    (main / "big.env").write_bytes(b"x" * 1048577)
    (main / "dir.env").mkdir()
    (tx / "record").write_text("Worktree: %s\n" % other, encoding="utf-8")
    names = ["good.env", "sub/a b.env", "plain.txt", "far.env", "outdir/x.env", "gone/x.env", "there.env", "git.env", "only.env", "/etc/hosts",
             "../x.env", "sub/../good.env", ".git/config", ".uak-env", "C:/x.env", "sub",
             "keys/", "dir.env", "lost.env", "pipe.env", "big.env", "most.env", "in.env"]
    (tx / "merge-engine-project").write_text("Gate-Files: %s\n" % ", ".join(names), encoding="utf-8")
    before = {p: p.read_bytes() for d in (main, out, other) for p in d.rglob("*") if p.is_file() and ".git" not in p.parts}
    got = unit(r, r'''TXROOT=$2 RM_BUILD=$3 RM_MAIN=$4 ROOT=$4 RECORD=$2/record
rm_gate_files; cat "$TXROOT/gate-files.log"; echo ==; cut -f 1 "$TXROOT/gate-files"; echo ==
rm_gate_files_out; rm_gate_files; cut -f 1 "$TXROOT/gate-files"; [ "$(cat "$RM_BUILD/sub/a b.env")" = K=v ] && [ ! -L "$RM_BUILD/in.env" ] && echo copied
echo ==; rm_gate_files_out; ls -A "$RM_BUILD" "$RM_BUILD/sub"''', tx, cand, main).split("==\n")
    why = dict(re.findall(r"(?m)^Gate-Files: (.*?) skipped: (.*)$", got[0]))
    absent = "no such file in the worktree of the owner or in the main checkout"
    want = {"plain.txt": "Git does not ignore it in the candidate", "far.env": "it leads out of the checkout", "outdir/x.env": "its folder leads out of the candidate",
            "gone/x.env": "its folder is not in the candidate", "there.env": "the candidate has something there", "git.env": "it leads out of the checkout",
            "only.env": absent, "/etc/hosts": "not a path from the top of the project", "../x.env": "not a plain path", "sub/../good.env": "not a plain path",
            ".git/config": "a file of Git or of the gate", ".uak-env": "a file of Git or of the gate", "C:/x.env": "not a path from the top of the project",
            "sub": "it is tracked, so the candidate has its own", "keys/": "it is a folder: name each file", "dir.env": "it is a folder: name each file",
            "lost.env": "it is a link that leads to no file", "pipe.env": "it is not a regular file", "big.env": "it is larger than 1 MB"}
    expect(why == want, "each skipped for its reason:\n%s" % "\n".join("%s: %r, want %r" % (k, why.get(k), want.get(k)) for k in sorted({*why, *want}) if why.get(k) != want.get(k)))
    good = "good.env\nsub/a b.env\nmost.env\nin.env\n"
    expect(got[1] == good and got[2] == good + "copied\n", "the good ones, also a second time: %r" % got)
    expect("Gate-Files: in.env is in the candidate, a copy (of the file its link leads to)\n" in got[0], "a link inside the checkout is followed, and said: " + got[0])
    expect(got[3].split("\n") == [str(cand) + ":", ".git", ".gitignore", "outdir", "sub", "there.env", "", str(cand / "sub") + ":", "keep.txt", ""], "and out again: %r" % got[3])
    expect({p: p.read_bytes() for p in before} == before, "every file of the person is as it was")
    # The Verify swapped a folder of the candidate for a link to the person's: what is there stays.
    unit(r, r'''TXROOT=$2 RM_BUILD=$3 RM_MAIN=$4 ROOT=$4 RECORD=$2/record
rm_gate_files; mv "$RM_BUILD/sub" "$RM_BUILD/was"; ln -s "$RM_MAIN/sub" "$RM_BUILD/sub"; rm_gate_files_out''', tx, cand, main)
    expect((main / "sub/a b.env").is_file(), "nothing is removed through a link that leads out of the candidate")
    return "%d paths refused, 4 in" % len(want)


def a_verify_cannot_write_the_persons_file(r):
    if os.name == "nt":
        return "not on Windows (one copy for every system, and no modes to keep there)"
    writes = ('ls -l .env local.properties | cut -c 1-10 > "$UAK_MAIN_CHECKOUT/modes"; for x in .env local.properties; do '
              'echo changed >> $x; echo changed > $x; chmod 666 $x; done; grep -q changed .env')
    f = project(r, "gf-write", writes, "Gate-Files: .env, local.properties\n")
    main, w = f.clones[0], f.worktrees[0]
    mine = {main / ".env": SECRETS.encode(), w / "local.properties": b"sdk.dir=/opt/sdk\n"}
    for p, data in mine.items():
        p.write_bytes(data)
        p.chmod(0o640)
    if os.name != "nt":
        (w / ".env").symlink_to(main / ".env")
    before = {p: stat.S_IMODE(p.stat().st_mode) for p in mine}
    out = merge(f)
    expect(out.returncode == 0 and "INTEGRATED" in out.stdout, "the Verify wrote and passed: " + both(out))
    for p, data in mine.items():
        expect(p.read_bytes() == data, "the person's %s keeps its bytes" % p.name)
        expect(stat.S_IMODE(p.stat().st_mode) == before[p], "the person's %s keeps its mode" % p.name)
    if os.name != "nt":
        modes = (main / "modes").read_text(encoding="utf-8").split()
        expect(modes == ["-rw-------"] * 2, "the copies have mode 600: %s" % modes)
    return "bytes and mode kept"


def a_train_reads_the_worktree_of_each_owner(r):
    base = r.scratch.resolve() / "gf-train"
    main, cand, tx = base / "main", base / "cand", base / "tx"
    (tx / "tasks").mkdir(parents=True)
    r.g(base, "init", "-q", main)
    (main / ".gitignore").write_text("*.env\n", encoding="utf-8")
    r.g(main, "add", "-A")
    r.g(main, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-qm", "base")
    r.g(base, "clone", "-q", main, cand)
    (tx / "merge-engine-project").write_text("Gate-Files: a.env\n", encoding="utf-8")
    for n in ("1", "2"):
        r.g(main, "worktree", "add", "-q", "--detach", base / ("w" + n))
        (base / ("w" + n) / "a.env").write_bytes(b"owner-%s\n" % n.encode())
        (tx / ("tasks/HACK-00%s.md" % n)).write_text("Worktree: %s\nVerify: cat a.env; env | grep ^RECORD=; true\n" % (base / ("w" + n)).as_posix(), encoding="utf-8")
    got = unit(r, r'''. "$UAK_BIN/lib/tx.sh"; TXROOT=$2 TX=$2 RM_BUILD=$3 RM_MAIN=$4 ROOT=$4 BACKLOG= RM_GATE_PATH=$PATH RM_GATE_PORT=1; RECORD=$(task_file)
rm_train_job "Verify of HACK-002" HACK-002 || echo red; cat "$TXROOT/gate-verify.log"; [ "$RECORD" = "$(task_file)" ] && echo kept''', tx, cand, main)
    expect(got == "owner-2\nkept\n", "the second owner's file, and nothing of the gate in the Verify's environment: %r" % got)
    return "each its own"


def no_content_leaves_the_gate(r):
    prints = 'exec 2>/dev/null; echo "error: first"; cat .env; echo "error: password %s refused"; echo "exit: %s was cut"; echo "error: PIN is not %s"; exit 1' % (
        "$(sed -n 's/.*ana:\\([^@]*\\)@.*/\\1/p' .env)", "$(grep LONG .env | cut -c 17-30)", "$(sed -n 's/^PIN=//p' .env)")
    f = project(r, "gf-leak", prints, "Gate-Files: .env\n")
    (f.clones[0] / ".env").write_text(SECRETS, encoding="utf-8")

    def nothing(out, what):
        for where, text in (("the output", out.stdout + out.stderr), ("the kept log", kept_log(f)), ("the remote", published(f))):
            hit = [p for p in PIECES if p in text]
            expect(not hit, "%s: %s holds %s" % (what, where, hit))
    out = merge(f)
    said = reason(f)
    expect(said.startswith("Verify / acceptance red: error: PIN is not [hidden] (log: "), "the line, without the value: %r" % said)
    expect("error: first" in kept_log(f) and "error: password [hidden] refused" in kept_log(f), "the rest of the log is there: " + kept_log(f))
    nothing(out, "a Verify that prints it")
    if os.name == "nt":
        return "a file with CRLF (the four other merges run on Linux and macOS: the same code, 80 s here)"
    # A shell that runs a line of the file names it as a missing command.
    ran = 'bash -c "$(sed -n \'s/^PIN=//p\' .env)"; true'
    tasks = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    push_main(f, {".uak/TASKS.md": tasks.replace(prints, ran)}, "Another Verify")
    out = merge(f, 1000040)
    expect(reason(f).startswith("Verify passed while [hidden] was missing on this machine"), "a missing command that is a value: %r %s" % (reason(f), both(out)))
    nothing(out, "a value run as a command")
    # The person edits the file, and the Verify its copy, while the gate runs: what was read is what is hidden.
    edits = 'cat .env; echo new > .env; echo new > "$UAK_MAIN_CHECKOUT/.env"; echo "error: last"; exit 1'
    push_main(f, {".uak/TASKS.md": tasks.replace(prints, edits)}, "A file that changes")
    out = merge(f, 1000045)
    expect(reason(f).startswith("Verify / acceptance red: error: last (log: "), "a file that changed: %r" % reason(f))
    expect((f.clones[0] / ".env").read_text(encoding="utf-8") == "new\n", "it did change")
    nothing(out, "a file that changed")
    (f.clones[0] / ".env").write_text(SECRETS, encoding="utf-8")
    # Over the bound: nothing of the log is shown or kept.
    push_main(f, {".uak/TASKS.md": tasks, ".uak/bin/smoke-project": "#!/bin/sh\ncat .env | tail -n 5\necho 'error: x'\nexit 1\n"}, "A smoke that prints it")
    out = merge(f, 1000050)
    expect(reason(f).startswith("Smoke red or product unverified: error: x (log: "), "a smoke: %r" % reason(f))
    nothing(out, "a smoke that prints it")
    (f.clones[0] / ".env").write_text("# filler\n" * 8000 + SECRETS, encoding="utf-8")
    logs = kept_log(f)
    out = merge(f, 1000060)
    expect(reason(f) == "Smoke red or product unverified: the log is not kept and no line of it is shown: the kit could not check it for text of the Gate-Files",
           "a file over the bound: %r" % reason(f))
    expect(kept_log(f) == logs, "and no log is kept")
    nothing(out, "a file over the bound")
    return "a line, a password, a cut value, a short one, a command; the bound"


def an_interrupted_gate_leaves_no_file(r):
    if os.name == "nt":
        return "not on Windows (no signal to a group of processes there)"
    f = project(r, "gf-stop", 'ls -l .env; : > "$UAK_MAIN_CHECKOUT/started"; sleep 40', "Gate-Files: .env\n")
    env_file = f.clones[0] / ".env"
    env_file.write_text(SECRETS, encoding="utf-8")
    p = subprocess.Popen([r.bash, ".uak/bin/uak", "merge", "HACK-001"], cwd=str(f.worktrees[0]), env={**r.env, **merge_env(f, 1000030)},
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        end = time.monotonic() + 90
        while not (f.clones[0] / "started").exists() and time.monotonic() < end and p.poll() is None:
            time.sleep(0.2)
        there = list(f.temp.glob("hack.*/candidate/.env"))
        expect(len(there) == 1 and not there[0].is_symlink() and stat.S_IMODE(there[0].stat().st_mode) == 0o600, "it is in the candidate while the Verify runs: %s" % there)
        kept = [stat.S_IMODE(x.stat().st_mode) for x in f.temp.glob("hack.*/gate-files.d/*")]
        expect(kept == [0o600], "and the gate's own copy is as closed: %s" % kept)
        os.killpg(p.pid, signal.SIGTERM)
        out = p.communicate(timeout=60)[0].decode("utf-8", "replace")
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate()
    expect(p.returncode != 0 and not list(f.temp.glob("hack.*")), "the gate's folder is gone (rc %s): %s %s" % (p.returncode, list(f.temp.iterdir()), out[-800:]))
    expect(env_file.read_text(encoding="utf-8") == SECRETS, "and the person's file is not")
    expect(not [x for x in PIECES if x in out + kept_log(f) + published(f)], "nothing of it is said")
    return "stopped in the Verify"


TESTS = [gate_files_reach_the_candidate, a_missing_tool_is_an_env_reason, tracked_or_absent_files_are_skipped,
         a_verify_cannot_write_the_persons_file, a_train_reads_the_worktree_of_each_owner, no_content_leaves_the_gate,
         an_interrupted_gate_leaves_no_file]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results, tmp = [], tempfile.mkdtemp(prefix="uak-gate-files-")
    runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        started = time.monotonic()
        try:
            note = test(runner)
            results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
        except Exception as exc:  # noqa: BLE001
            results.append((test.__name__, False, ("%s: %s" % ("assertion failed" if isinstance(exc, Failure) else type(exc).__name__, exc))[:2500]))
    remove_tree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("GATE_FILES_AND_ENV_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
