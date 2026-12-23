#!/usr/bin/env python3
"""UAK-462: `install.sh --update` ends by running the new kit's checks on the project (the syntax list and the secret scan
of the kit's smoke, the Kit syntax step of the workflow, design-lint) and says which step of the project's CI would fail,
with the first findings, before anything is committed. Seen: a project updated from 5.4.2 to 5.8.0 went red at once with
DESIGN_LINT_FAIL; another failed 21 times at "Kit syntax". The checks change nothing in the project, its .git or the home
folder, never run the project's own product command and never reach the network. Real install.sh, real Git, throwaway
projects inside the test's own folder.
Round 2 (review of 2026-12-22): the secret scan of Kit smoke fetched the claims branch of the project's remote when it had a
finding (an ssh call from inside the installer); an adopted project (.uak/ADOPTED) updated through lib/adopt.sh and got no
check and no word; at the bound or on a stop only the step's shell was stopped and a program it had started lived on; a
bound of 20 digits stopped every step at once; a finding line had no length limit.
Round 3 (a Mac reviewer, 2026-12-22): the fixture was installed from the same kit it was updated to, so nothing told "the
checks run from the engine just placed" from "from the engine that was there"; and a step, or the lib/adopt.sh of an adopted
project, that ignores TERM kept the installer for ever (one TERM, then a wait with no bound).
Round 4 (2026-12-22, a hang reproduced by the reviewer): round 3 launched lib/adopt.sh under `set -m`, a BACKGROUND process
group of the terminal: with `stty tostop` its first line stopped it (SIGTTOU, state T) and the installer waited for ever.
The rows that need a terminal make one (a pty, a session of their own) and end every process on it by pid.
Round 5 (2026-12-22, test_install_choice hung on macOS): the steps ran in the installer's session, on its terminal.
Round 6 (2026-12-23): a stop that came between two lines of a launch was lost (the update went on) or left a step behind."""
import argparse
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_install_light import kit_copy, run_install, tree

WINDOWS = os.name == "nt"
FAIL_LINE = "UPDATE CHECK: the project's CI would fail at "
FIX = "fix them in the same pull request as the update"
NOT_RUN = "The product smoke was not run"
# A folder name with a space, an accent, a quote and a backtick. On Windows the quote and the backtick stay out: Git Bash
# drops a ' from an argument it hands to git.exe and git init fails on a backtick there (test_install_choice says the same).
NAME = "José Pérez x " if WINDOWS else "José Pérez's `x` "
STUB = """#!/usr/bin/env bash
# test stub of design-lint: says it started (its pid, in the temporary folder it was given), then waits
[ -z "${UAK_TEST_QUICK:-}" ] || exit 0   # round 3: a step that ends at once
printf '%s\\n' "$$" > "${TMPDIR:?}/started"
printf '%s\\n' "$$" >> "$UAK_TEST_STARTED"
if [ -n "${UAK_TEST_STUBBORN:-}" ]; then   # round 3: a step that ignores TERM, and so does the program it started
  trap 'printf TERM >> "$UAK_TEST_STARTED.term"' TERM
  (trap '' TERM; exec sleep 40) &
  printf '%s\\n' "$!" >> "$UAK_TEST_STARTED.kids"
  i=0; while [ "$i" -lt 40 ]; do sleep 1; i=$((i + 1)); done; exit 0
fi
# a program the step started: its pid is written down too (the step's shell stopped alone would leave it running)
sleep 40 &
printf '%s\\n' "$!" >> "$UAK_TEST_STARTED.kids"
wait
"""
# lib/adopt.sh for the rows that only ask what the installer hands it and how it ends: its arguments are written down.
ADOPT_STUB = """#!/usr/bin/env bash
# test stub of lib/adopt.sh
printf '%s\\n' "$@" > "$UAK_TEST_ADOPT_ARGS"
# round 4: it speaks first, on both streams, itself and through a program it starts (a terminal can stop a background writer)
[ -z "${UAK_TEST_ADOPT_SAY:-}" ] || { printf '%s\\n' 'adopt stub: speaks'; printf '%s\\n' 'adopt stub: speaks too' >&2; sh -c 'echo "adopt stub: and a program it started"'; }
# round 4: PIPE, INT and QUIT as a program it starts gets them (an ignored signal is handed down, and a shell cannot trap one it was handed ignored)
[ -z "${UAK_TEST_ADOPT_SIGNALS:-}" ] || { yes 2> /dev/null | head -n 1 > /dev/null; printf 'pipe=%s int=%s quit=%s\\n' "${PIPESTATUS[0]}" "$(sh -c 'trap "printf trapped" INT; kill -INT $$; :')" "$(sh -c 'trap "printf trapped" QUIT; kill -QUIT $$; :')" > "$UAK_TEST_ADOPT_SIGNALS"; } 2> /dev/null
case "${UAK_TEST_ADOPT_MODE:-}" in
  fail) printf '%s\\n' 'adopt stub: refused' >&2; exit 7;;
  wait) trap 'printf TERM > "$UAK_TEST_ADOPT_ARGS.sig"; exit 130' TERM
        printf '%s\\n' "$$" > "$UAK_TEST_ADOPT_ARGS.pid"
        i=0; while [ "$i" -lt 150 ]; do sleep 0.2; i=$((i + 1)); done; exit 0;;
  stubborn) trap 'printf TERM >> "$UAK_TEST_ADOPT_ARGS.sig"' TERM   # round 3: it notes the TERM and goes on
        sleep 60 &
        printf '%s\\n' "$!" > "$UAK_TEST_ADOPT_ARGS.kid"
        printf '%s\\n' "$$" > "$UAK_TEST_ADOPT_ARGS.pid"
        i=0; while [ "$i" -lt 60 ]; do sleep 1; i=$((i + 1)); done; exit 0;;
  hup)  sleep 60 &   # round 4: no trap: a HUP ends it at once, and the programs it started are left
        printf '%s\\n' "$!" > "$UAK_TEST_ADOPT_ARGS.kid"
        [ -z "${UAK_TEST_ADOPT_DEAF:-}" ] || { (trap '' TERM HUP; exec sleep 60) & printf '%s\\n' "$!" >> "$UAK_TEST_ADOPT_ARGS.kid"; }
        printf '%s\\n' "$$" > "$UAK_TEST_ADOPT_ARGS.pid"
        i=0; while [ "$i" -lt 60 ]; do sleep 1; i=$((i + 1)); done; exit 0;;
esac
printf '%s\\n' 'adopt stub: done'
"""
EXCEPTIONS = "exceptions recorded on the claims branch were not read"
CUT = "[cut at 300 characters]"
CACHE = {}


def source(r):
    """One copy of the kit for the whole file, and a folder of programs that would reach the network: each says so."""
    if "root" not in CACHE:
        CACHE["root"] = kit_copy(r, "preview")
        shims = r.scratch / "net-shims"
        shims.mkdir()
        for name in ("curl", "wget", "ssh", "scp", "gh", "git-remote-https", "git-remote-http"):
            p = shims / name
            p.write_text('#!/bin/sh\nprintf \'%s %s\\n\' ' + name + ' "$*" >> "$UAK_TEST_NET"\nexit 7\n', encoding="utf-8", newline="\n")
            p.chmod(0o755)
        # git: every call is written down, then the real git runs
        p = shims / "git"
        p.write_text('#!/bin/sh\nprintf \'%s\\n\' "$*" >> "$UAK_TEST_GITLOG"\nexec "$UAK_TEST_REAL_GIT" "$@"\n', encoding="utf-8", newline="\n")
        p.chmod(0o755)
        CACHE["shims"] = shims
    return CACHE["root"]


def env_for(r, extra=None):
    """The test's environment plus the shims first in PATH, an empty TMPDIR of its own and no network for the installer."""
    tmp = Path(tempfile.mkdtemp(prefix="tmp-", dir=str(r.scratch)))
    e = {"UAK_TEST_NET": str(r.scratch / "net.log"), "UAK_TEST_GITLOG": str(r.scratch / "git.log"),
         "UAK_TEST_REAL_GIT": shutil.which("git", path=r.env.get("PATH")) or r.git, "UAK_EXTERNAL_SKILLS": "off",
         "PATH": str(CACHE["shims"]) + os.pathsep + r.env.get("PATH", ""), "TMPDIR": str(tmp), "TMP": str(tmp), "TEMP": str(tmp),
         "UAK_TEST_STARTED": str(r.scratch / "started.log")}
    e.update(extra or {})
    return e, tmp


def project(r, name, bad_lint=False, bad_syntax=False):
    """A throwaway project with one commit; with a screen design-lint refuses and/or an adapter that is not valid shell."""
    d = r.scratch / name
    d.mkdir()
    for args in (("init", "-q", "-b", "main"), ("config", "user.name", "Ana"), ("config", "user.email", "ana@example.invalid")):
        r.g(d, *args)
    (d / "src").mkdir()
    (d / "src/tokens.css").write_text(":root { --brand: #0a0a0a; --ink: #111111; }\n", encoding="utf-8", newline="\n")
    (d / "src/Home.tsx").write_text('export const Home = () => <main className="text-[var(--ink)]">hi</main>;\n', encoding="utf-8", newline="\n")
    if bad_lint:
        for i in range(7):
            (d / ("src/Screen%d.tsx" % i)).write_text('export const S%d = () => <div className="bg-stone-400 text-emerald-900">x</div>;\n' % i,
                                                     encoding="utf-8", newline="\n")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "app")
    return d


def adapter(d, body):
    """The project's own product command: kept by an update; if anything runs it, it leaves a file."""
    p = d / ".uak/bin/smoke-project"
    p.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8", newline="\n")
    p.chmod(0o755)


def run(r, root, d, *args, env=None):
    e, tmp = env_for(r, env)
    out = run_install(r, root, d, "--mode", "sprint", *args, env=e)
    return out, tmp


def state(r, d):
    """Every file of the project (its .git too) and of the home folder, by content."""
    both = {"project/" + k: v for k, v in tree(d).items()}
    both.update({"home/" + k: v for k, v in tree(Path(r.env["HOME"])).items()})
    return both


def differing(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))[:8]


def no_network(r, since):
    net = r.scratch / "net.log"
    expect(not net.exists(), "a program that reaches the network was called: " + (net.read_text(errors="replace")[:400] if net.exists() else ""))
    if WINDOWS:   # Git Bash runs git.exe, not a script named git in PATH (run 50993764888: no call was written down): Linux and macOS hold this
        return
    log = (r.scratch / "git.log").read_text(encoding="utf-8", errors="replace").splitlines()[since:]
    expect(log, "the git shim saw the installer's calls")
    bad = [ln for ln in log if re.match(r"(-C \S+ |-c \S+ )*(fetch|clone|pull|push|ls-remote|remote update|submodule)\b", ln)]
    expect(not bad, "git reached for a remote: %s" % bad[:5])


def git_calls(r):
    p = r.scratch / "git.log"
    return len(p.read_text(encoding="utf-8", errors="replace").splitlines()) if p.exists() else 0


def an_update_names_what_would_fail(r):
    root = source(r)
    d = project(r, NAME + "fails", bad_lint=True)
    first, _ = run(r, root, d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:] + first.stderr[-500:])
    adapter(d, 'printf ran > "$(dirname "$0")/../../ADAPTER-RAN"\nif then fi ( ' + "x" * 600 + "\n")
    quiet, _ = run(r, root, d, "--update", "--no-check")
    expect(quiet.returncode == 0, "update --no-check failed: " + quiet.stdout[-500:] + quiet.stderr[-500:])
    before = state(r, d)
    since = git_calls(r)
    out, tmp = run(r, root, d, "--update")
    expect(out.returncode == 0, "the update ends 0 (nothing is reverted): %s %s" % (out.returncode, out.stdout[-800:] + out.stderr[-800:]))
    text = out.stdout
    expect(FAIL_LINE + "Design lint" in text, "the step is named: " + text[-1500:])
    expect(FAIL_LINE + "Kit syntax" in text, "an adapter that is not valid shell fails Kit syntax, as in CI: " + text[-1500:])
    expect("UPDATE CHECK: PASS" not in text, "no PASS when a step fails")
    lint = text.split(FAIL_LINE + "Design lint", 1)[1].split("UPDATE CHECK", 1)[0]
    named = re.findall(r"src/Screen\d\.tsx", lint)
    expect(named, "the file design-lint refuses is named: " + lint[:800])
    findings = [ln for ln in lint.splitlines() if ln.startswith("    ") and not ln.startswith("    (")]
    expect(len(findings) == 5, "the first 5 findings, no more: %r" % findings)
    expect(re.search(r"\(\d+ more lines?: bash \.uak/bin/design-lint\)", lint), "the rest is counted and the command named: " + lint[:900])
    syn = text.split(FAIL_LINE + "Kit syntax", 1)[1]
    expect("smoke-project" in syn.split("UPDATE CHECK", 1)[0], "the file bash refuses is named: " + syn[:600])
    # bash shows the line it refuses: 600 characters of it are not printed whole, and the cut is said
    shown = [ln for ln in text.splitlines() if ln.startswith("    ")]
    expect(CUT in syn.split("UPDATE CHECK", 1)[0], "a long finding line is cut and the cut is said: " + syn[:300])
    expect(max(len(ln) for ln in shown) <= 4 + 300 + 1 + len(CUT), "no finding line is longer than 300 characters plus the note: %d" % max(len(ln) for ln in shown))
    expect(EXCEPTIONS not in text, "nothing is said of secret exceptions when the scan found nothing")
    expect(text.count(FIX) == 1, "said once: " + FIX)
    expect(NOT_RUN in text and "bash .uak/bin/smoke" in text, "the product smoke is said not to have run, with its command")
    expect(not (d / "ADAPTER-RAN").exists(), "the project's own product command is never run by an update")
    after = state(r, d)
    expect(after == before, "the checks changed nothing (an update without them leaves the same bytes): %s" % differing(before, after))
    expect(not list(tmp.iterdir()), "nothing is left in the temporary folder: %s" % [p.name for p in tmp.iterdir()])
    no_network(r, since)
    expect(text.index("UPDATE CHECK") > text.index("Done. Next:"), "the checks come at the end of the update")
    return "Design lint and Kit syntax named, 5 findings, tree unchanged, no network"


def a_clean_update_passes(r):
    root = source(r)
    d = project(r, NAME + "clean")
    first, _ = run(r, root, d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:] + first.stderr[-500:])
    quiet, _ = run(r, root, d, "--update", "--no-check")
    expect(quiet.returncode == 0, "update --no-check failed: " + quiet.stdout[-500:])
    before = state(r, d)
    since = git_calls(r)
    out, tmp = run(r, root, d, "--update")
    expect(out.returncode == 0, "update failed: " + out.stdout[-500:] + out.stderr[-500:])
    lines = [ln for ln in out.stdout.splitlines() if ln.startswith("UPDATE CHECK")]
    expect(lines == ["UPDATE CHECK: PASS (Kit smoke, Kit syntax, Design lint)"], "one line, PASS: %r %s" % (lines, out.stdout[-900:]))
    expect(FIX not in out.stdout, "nothing to fix is said when all pass")
    expect(NOT_RUN in out.stdout, "no adapter is not a failure; the product smoke is said not to have run")
    after = state(r, d)
    expect(after == before, "the checks changed nothing: %s" % differing(before, after))
    expect(not list(tmp.iterdir()), "nothing is left in the temporary folder")
    no_network(r, since)
    return "PASS, tree unchanged"


def stubbed(r):
    """A second kit whose design-lint is the waiting stub: when a check runs, the stub's pid is written down."""
    if "stub" not in CACHE:
        root = r.scratch / "src-stub"
        shutil.copytree(source(r), root)
        (root / "kit/.uak/bin/design-lint").write_text(STUB, encoding="utf-8", newline="\n")
        CACHE["stub"] = root
    return CACHE["stub"]


def started(r):
    p = r.scratch / "started.log"
    return p.read_text().split() if p.exists() else []


def no_check_skips_it(r):
    root = stubbed(r)
    d = project(r, NAME + "skip", bad_lint=True)
    first, _ = run(r, source(r), d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    n = len(started(r))
    out, tmp = run(r, root, d, "--update", "--no-check")
    expect(out.returncode == 0, "update failed: " + out.stdout[-500:] + out.stderr[-500:])
    lines = [ln for ln in out.stdout.splitlines() if "UPDATE CHECK" in ln]
    expect(len(lines) == 1 and lines[0].startswith("UPDATE CHECK: not run (--no-check)"), "it says the checks were skipped: %r" % lines)
    expect("bash .uak/bin/design-lint" in lines[0], "and how to run them by hand: %r" % lines)
    expect(len(started(r)) == n, "--no-check runs no check")
    expect(not list(tmp.iterdir()), "nothing is left in the temporary folder")
    # Inside an adoption's clone (UAK_ADOPT_INNER) the plain installer is a step of adopt.sh: no check there, and no line.
    inner, _ = run(r, root, d, "--update", env={"UAK_ADOPT_INNER": "1"})
    expect(inner.returncode == 0, "update failed: " + inner.stdout[-500:] + inner.stderr[-500:])
    expect("UPDATE CHECK" not in inner.stdout and len(started(r)) == n, "no check inside an adoption's clone: " + inner.stdout[-400:])
    bad = run_install(r, root, d, "--mode", "sprint", "--no-check", env=env_for(r)[0])
    expect(bad.returncode == 2 and "--no-check" in bad.stderr and "--update" in bad.stderr, "--no-check without --update is refused: %s %s" % (bad.returncode, bad.stderr[-300:]))
    return "said, nothing ran"


def a_first_install_runs_no_check(r):
    root = stubbed(r)
    d = project(r, NAME + "first", bad_lint=True)
    n = len(started(r))
    out, _ = run(r, root, d)
    expect(out.returncode == 0, "install failed: " + out.stdout[-500:] + out.stderr[-500:])
    expect("UPDATE CHECK" not in out.stdout + out.stderr, "a first install says nothing about the update's checks")
    expect(len(started(r)) == n, "a first install runs no check")
    return "nothing ran"


def kids(r):
    p = Path(str(r.scratch / "started.log") + ".kids")
    return [int(x) for x in p.read_text().split()] if p.exists() else []


def nothing_of_the_step_runs(r, tmp, n):
    """The program the step started (its pid, written down by the stub) is gone, and so is every process of this user whose
    command line names the run's own temporary folder (the step's scripts live there)."""
    mine = kids(r)[n:]
    expect(mine, "the stub wrote down the program it started")
    for _ in range(25):
        if not any(alive(k) for k in mine):
            break
        time.sleep(0.2)
    expect(not any(alive(k) for k in mine), "a program the step started is still running: %s" % [k for k in mine if alive(k)])
    ps = subprocess.run(["ps", "-u", str(os.getuid()), "-o", "pid=", "-o", "args="], capture_output=True, text=True, errors="replace").stdout
    left = [ln.strip()[:200] for ln in ps.splitlines() if str(tmp) in ln]
    expect(not left, "a process of the step is left: %s" % left[:3])


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def a_stopped_update_leaves_nothing(r):
    if WINDOWS:
        return "SKIP: signals to a Git Bash process are not POSIX on Windows"
    root = stubbed(r)
    d = project(r, NAME + "stop")
    first, _ = run(r, source(r), d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    quiet, _ = run(r, root, d, "--update", "--no-check")
    expect(quiet.returncode == 0, "update --no-check failed: " + quiet.stdout[-500:])
    before = state(r, d)
    n = len(started(r))
    nk = len(kids(r))
    e = r.env.copy()
    extra, tmp = env_for(r)
    e.update(extra)
    p = subprocess.Popen([r.bash, str(root / "install.sh"), "--mode", "sprint", "--update", str(d)], stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, env=e, stdin=subprocess.DEVNULL)
    try:
        end = time.monotonic() + 120
        while len(started(r)) == n and time.monotonic() < end and p.poll() is None:
            time.sleep(0.2)
        expect(len(started(r)) > n, "the check started")
        while len(kids(r)) == nk and time.monotonic() < end and p.poll() is None:   # and the program it starts
            time.sleep(0.1)
        stub = int(started(r)[-1])
        t0 = time.monotonic()
        p.send_signal(signal.SIGTERM)
        out = p.communicate(timeout=20)[0].decode("utf-8", "replace")
    finally:
        if p.poll() is None:
            p.kill()
    took = time.monotonic() - t0
    expect(p.returncode not in (0, None), "a stopped update does not end 0: %s" % p.returncode)
    expect(took < 10, "it stops at once, not when the check ends: %.1f s" % took)
    expect("UPDATE CHECK: PASS" not in out, "no PASS from a stopped check")
    for _ in range(25):
        if not alive(stub):
            break
        time.sleep(0.2)
    expect(not alive(stub), "the check's process is stopped with the installer")
    nothing_of_the_step_runs(r, tmp, nk)
    expect(not list(tmp.iterdir()), "the temporary folder is removed: %s" % [q.name for q in tmp.iterdir()])
    after = state(r, d)
    expect(after == before, "a stopped check changed nothing: %s" % differing(before, after))
    return "stopped in %.1f s, nothing left" % took


def a_check_that_never_ends_is_bounded(r):
    if WINDOWS:
        return "SKIP: the bound is the same shell code; its seconds are kept off the Windows job"
    root = stubbed(r)
    d = project(r, NAME + "bound")
    first, _ = run(r, source(r), d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    n = len(started(r))
    nk = len(kids(r))
    t0 = time.monotonic()
    out, tmp = run(r, root, d, "--update", env={"UAK_UPDATE_CHECK_SECONDS": "2"})
    took = time.monotonic() - t0
    expect(out.returncode == 0, "update failed: " + out.stdout[-500:] + out.stderr[-500:])
    expect(len(started(r)) == n + 1, "the check ran once")
    expect("UPDATE CHECK: Design lint did not end in 2 s" in out.stdout, "the bound is said: " + out.stdout[-700:])
    expect("UPDATE CHECK: PASS" not in out.stdout, "no PASS when a check did not end")
    expect(took < 35, "the update does not wait for the check's 40 s: %.1f s" % took)
    stub = int(started(r)[-1])
    for _ in range(25):
        if not alive(stub):
            break
        time.sleep(0.2)
    expect(not alive(stub), "the check's process is stopped at the bound")
    nothing_of_the_step_runs(r, tmp, nk)
    expect(not list(tmp.iterdir()), "the temporary folder is removed")
    # A bound that is no number is not used (and never run as shell): the 300 s stand, and the real checks pass.
    bad = run_install(r, source(r), d, "--mode", "sprint", "--update", env=env_for(r, {"UAK_UPDATE_CHECK_SECONDS": "2; touch x"})[0])
    expect("UPDATE CHECK: PASS" in bad.stdout, "the checks ran with the default bound: " + bad.stdout[-300:] + bad.stderr[-300:])
    expect(not (d / "x").exists() and "touch" not in bad.stdout + bad.stderr, "the value is never run or shown")
    # A number the shell cannot count to (20 digits) is not a bound either: no step is "stopped" before it ran.
    huge = run_install(r, source(r), d, "--mode", "sprint", "--update", env=env_for(r, {"UAK_UPDATE_CHECK_SECONDS": "9" * 20})[0])
    expect("UPDATE CHECK: PASS" in huge.stdout and "did not end" not in huge.stdout,
           "a bound of 20 digits is not used, the checks run with the default: " + huge.stdout[-400:] + huge.stderr[-300:])
    return "bounded at 2 s (%.1f s)" % took


def the_scan_never_calls_the_projects_remote(r):
    """Kit smoke's secret scan reads the exceptions recorded on the claims branch of the project's remote when it has a
    finding: from inside the installer that was an ssh call to the team's forge. A tracked file with the shape of a key, a
    remote that is an ssh URL, and programs named ssh, git-remote-https, curl and wget first in PATH: none is called."""
    root = source(r)
    d = project(r, NAME + "remote")
    (d / "config.txt").write_text("key = " + "AK" + "IA" + "ABCDEFGH" + "IJKLMNOP" + "\n", encoding="utf-8", newline="\n")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "a key")
    r.g(d, "remote", "add", "origin", "ssh://git@127.0.0.1:1/team/app.git")
    first, _ = run(r, root, d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:] + first.stderr[-500:])
    since = git_calls(r)
    t0 = time.monotonic()
    out, tmp = run(r, root, d, "--update")
    took = time.monotonic() - t0
    expect(out.returncode == 0, "update failed: %s %s" % (out.returncode, out.stdout[-500:] + out.stderr[-500:]))
    text = out.stdout
    expect(FAIL_LINE + "Kit smoke" in text, "the scan's finding fails Kit smoke: " + text[-1200:])
    smoke = text.split(FAIL_LINE + "Kit smoke", 1)[1].split("UPDATE CHECK", 1)[0]
    expect("SECRET_FOUND" in smoke and "config.txt" in smoke, "the finding is named: " + smoke[:600])
    expect(EXCEPTIONS in smoke and "no network call" in smoke, "it says the recorded exceptions were not read, and why: " + smoke[:900])
    no_network(r, since)
    expect(took < 90, "the update does not wait for a remote: %.1f s" % took)
    expect(not list(tmp.iterdir()), "nothing is left in the temporary folder")
    return "finding named, no call to the remote, exceptions said unread (%.1f s)" % took


def adopted_project(r, name):
    """One real adoption (lib/adopt.sh) of a throwaway project."""
    d = project(r, name)
    out = run_install(r, source(r), d, "--adopt", env=env_for(r)[0])
    expect(out.returncode == 0 and (d / ".uak/ADOPTED").is_file(), "the adoption ran: " + out.stdout[-600:] + out.stderr[-600:])
    return d


def checks_cut(text):
    """The installer's output without the lines of the update's checks."""
    keep = []
    skipping = False
    for ln in text.splitlines():
        if ln.startswith("UPDATE CHECK"):
            skipping = True
            continue
        if skipping and ln.startswith("  "):
            continue
        skipping = False
        keep.append(ln)
    return keep


def an_adopted_project_is_checked_too(r):
    if WINDOWS:
        return "SKIP: an adoption takes minutes on the Windows job; the call is the same shell code"
    root = source(r)
    d = adopted_project(r, NAME + "adopted")
    up = ("--update", "--mode", "marathon")
    quiet = run_install(r, root, d, *up, "--no-check", env=env_for(r)[0])
    expect(quiet.returncode == 0, "update --no-check failed: " + quiet.stdout[-500:] + quiet.stderr[-500:])
    lines = [ln for ln in quiet.stdout.splitlines() if "UPDATE CHECK" in ln]
    expect(len(lines) == 1 and lines[0].startswith("UPDATE CHECK: not run (--no-check)"), "skipped and said: %r" % lines)
    expect("Updated the kit in" in quiet.stdout, "the adoption's update ran: " + quiet.stdout[-500:])
    before = state(r, d)
    e, tmp = env_for(r)
    out = run_install(r, root, d, *up, env=e)
    expect(out.returncode == 0, "update failed: " + out.stdout[-500:] + out.stderr[-500:])
    lines = [ln for ln in out.stdout.splitlines() if ln.startswith("UPDATE CHECK")]
    expect(lines == ["UPDATE CHECK: PASS (Kit smoke, Kit syntax, Design lint)"], "an adopted project gets the checks: %r %s" % (lines, out.stdout[-900:]))
    expect(out.stdout.index("UPDATE CHECK") > out.stdout.index("Updated the kit in"), "after the adoption's update")
    # --no-check is the installer's here: what lib/adopt.sh says and does is the same with and without it
    expect(checks_cut(out.stdout) == checks_cut(quiet.stdout) and out.stderr == quiet.stderr,
           "the adoption's own output differs with --no-check: %r / %r" % (checks_cut(quiet.stdout)[-6:], checks_cut(out.stdout)[-6:]))
    expect(out.stdout.count("Updated the kit in") == 1, "said once")
    after = state(r, d)
    expect(after == before, "the checks changed nothing: %s" % differing(before, after))
    expect(not list(tmp.iterdir()), "nothing is left in the temporary folder: %s" % [p.name for p in tmp.iterdir()])
    for i in range(2):
        (d / ("src/Screen%d.tsx" % i)).write_text('export const S%d = () => <div className="bg-stone-400 text-emerald-900">x</div>;\n' % i,
                                                 encoding="utf-8", newline="\n")
    bad = run_install(r, root, d, *up, env=env_for(r)[0])
    expect(bad.returncode == 0, "the update ends 0: %s %s" % (bad.returncode, bad.stdout[-500:] + bad.stderr[-500:]))
    expect(FAIL_LINE + "Design lint" in bad.stdout, "the step is named: " + bad.stdout[-1200:])
    lint = bad.stdout.split(FAIL_LINE + "Design lint", 1)[1]
    expect(re.search(r"src/Screen\d\.tsx", lint) and FIX in lint, "the file is named, and what to do: " + lint[:600])
    return "PASS when clean, Design lint named, --no-check said, the adoption's output the same"


def adopt_stubbed(r):
    """A kit whose lib/adopt.sh is the stub, and a folder that says it was adopted."""
    if "adopt" not in CACHE:
        root = r.scratch / "src-adopt-stub"
        shutil.copytree(source(r), root)
        (root / "kit/.uak/bin/lib/adopt.sh").write_text(ADOPT_STUB, encoding="utf-8", newline="\n")
        CACHE["adopt"] = root
    return CACHE["adopt"]


def the_adoption_gets_its_own_arguments(r):
    if WINDOWS:
        return "SKIP: the same shell code as on Linux and macOS; kept off the Windows job for its seconds"
    root = adopt_stubbed(r)
    d = project(r, NAME + "handed")
    (d / ".uak").mkdir()
    (d / ".uak/ADOPTED").write_text("adopted\n", encoding="utf-8")
    args = r.scratch / "adopt-args.txt"
    env = {"UAK_TEST_ADOPT_ARGS": str(args)}
    out = run_install(r, root, d, "--harness", "claude", "--update", "--no-check", env=env_for(r, env)[0])
    got = args.read_text(encoding="utf-8").splitlines() if args.exists() else None
    expect(out.returncode == 0 and got is not None, "the adoption's update was called: %s %s" % (out.returncode, out.stdout[-300:] + out.stderr[-300:]))
    expect(got == ["--adopt", "--harness", "claude", "--update", str(d)], "its arguments, without the installer's --no-check: %r" % got)
    lines = [ln for ln in out.stdout.splitlines() if "UPDATE CHECK" in ln]
    expect(len(lines) == 1 and lines[0].startswith("UPDATE CHECK: not run (--no-check)"), "skipped and said: %r" % lines)
    expect(out.stdout.count("adopt stub: done") == 1 and out.stdout.index("adopt stub: done") < out.stdout.index("UPDATE CHECK"), "its output once, first")
    # the adoption's exit code is the installer's, and a failed one gets no check and no line about one
    fail = run_install(r, root, d, "--update", env=env_for(r, dict(env, UAK_TEST_ADOPT_MODE="fail"))[0])
    expect(fail.returncode == 7 and "UPDATE CHECK" not in fail.stdout + fail.stderr and fail.stderr.count("adopt stub: refused") == 1,
           "a refused adoption update: its code, its line once, no check: %s %r %r" % (fail.returncode, fail.stdout[-200:], fail.stderr[-200:]))
    # a first adoption is lib/adopt.sh's alone: --no-check is its own option there (the project's own check), no update check
    fresh = project(r, NAME + "fresh")
    one = run_install(r, root, fresh, "--adopt", "--no-check", env=env_for(r, env)[0])
    expect(one.returncode == 0 and args.read_text(encoding="utf-8").splitlines() == ["--adopt", "--no-check", str(fresh)],
           "an adoption gets --no-check as before: %r" % args.read_text(encoding="utf-8"))
    expect("UPDATE CHECK" not in one.stdout + one.stderr, "an adoption runs no update check")
    # a stop reaches the adoption: it ends as it chooses to, and the installer ends with its code
    e = r.env.copy()
    e.update(env_for(r, dict(env, UAK_TEST_ADOPT_MODE="wait"))[0])
    pidfile, sig = Path(str(args) + ".pid"), Path(str(args) + ".sig")
    p = subprocess.Popen([r.bash, str(root / "install.sh"), "--update", str(d)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=e,
                         stdin=subprocess.DEVNULL)
    try:
        end = time.monotonic() + 60
        while not (pidfile.exists() and pidfile.read_text().strip()) and time.monotonic() < end and p.poll() is None:
            time.sleep(0.1)
        expect(pidfile.exists(), "the adoption started")
        stub = int(pidfile.read_text().strip())
        t0 = time.monotonic()
        p.send_signal(signal.SIGTERM)
        text = p.communicate(timeout=20)[0].decode("utf-8", "replace")
    finally:
        if p.poll() is None:
            p.kill()
    expect(sig.exists() and p.returncode == 130, "the stop reached the adoption and its code is the installer's: %s %s" % (p.returncode, text[-300:]))
    expect(time.monotonic() - t0 < 10 and not alive(stub), "at once, and the adoption is not left running")
    expect("UPDATE CHECK" not in text, "no check after a stopped adoption")
    return "no --no-check handed on, exit code and stop passed through"


def the_lists_are_the_kits_own(r):
    """The installer repeats two lists of the kit; each is compared with its source, so one cannot change alone."""
    inst = (r.package.parent / "install.sh").read_text(encoding="utf-8")
    smoke = (r.package / ".uak/bin/smoke").read_text(encoding="utf-8")
    m = re.search(r"^for script in (.+); do$", smoke, re.M)
    expect(m, "smoke has its list of scripts")
    expect("for script in " + m.group(1) + "; do" in inst, "install.sh checks the scripts smoke checks: " + m.group(1)[:200])
    yml = (r.package / ".github/workflows/uak.yml").read_text(encoding="utf-8")
    step = yml.split("- name: Kit syntax", 1)[1].split("run: |", 1)[1].split("      - name:", 1)[0]
    want = [ln.strip() for ln in step.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    block = inst.split("# uak-region:begin update-preview", 1)
    expect(len(block) == 2, "install.sh has the block update-preview")
    have = [ln.strip() for ln in block[1].split("# uak-region:end update-preview", 1)[0].splitlines()]
    missing = [ln for ln in want if ln not in have]
    expect(not missing, "install.sh runs the Kit syntax step's lines: missing %r" % missing[:3])
    return "smoke's list and the Kit syntax step"


# What stands for an OLDER engine in the project (round 3). A real one from a tag would be truer, but a checkout has no tags
# on the pull request and push runs (shallow clones: test_update_local_patches skips its tag case there), and this row must
# run everywhere. The honest minimum: the three programs the checks call are replaced, in the installed project, by ones
# that an older kit could have shipped: a design-lint and a secret scan that find nothing (they PASS where the new ones
# fail) and, the other way round, one script of smoke's syntax list that is not valid shell (it FAILS where the new one
# passes). Each one that runs says so in a file.
OLD_PASS = """#!/usr/bin/env bash
# stands for an older engine's %s: it finds nothing
printf '%%s\\n' '%s' >> "$UAK_TEST_OLD"
printf '%%s\\n' 'OLDER_ENGINE_PASS %s'
exit 0
"""
OLD_BROKEN = "#!/usr/bin/env bash\n# stands for an older engine's script that today's bash refuses\nif then fi (\n"


def the_checks_run_from_the_engine_just_placed(r):
    root = source(r)
    d = project(r, NAME + "older", bad_lint=True)
    (d / "config.txt").write_text("key = " + "AK" + "IA" + "ABCDEFGH" + "IJKLMNOP" + "\n", encoding="utf-8", newline="\n")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "a key")
    first, _ = run(r, root, d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:] + first.stderr[-500:])
    new = {n: (d / ".uak/bin" / n).read_bytes() for n in ("design-lint", "secret-scan", "clock")}
    for n in ("design-lint", "secret-scan"):
        (d / ".uak/bin" / n).write_text(OLD_PASS % (n, n, n), encoding="utf-8", newline="\n")
    (d / ".uak/bin/clock").write_text(OLD_BROKEN, encoding="utf-8", newline="\n")
    ran = r.scratch / "old-engine-ran.txt"
    out, tmp = run(r, root, d, "--update", env={"UAK_TEST_OLD": str(ran)})
    expect(out.returncode == 0, "update failed: %s %s" % (out.returncode, out.stdout[-800:] + out.stderr[-800:]))
    expect("UPDATE CHECK" in out.stdout, "the checks ran: " + out.stdout[-600:])
    checks = out.stdout[out.stdout.index("UPDATE CHECK"):]
    for n in new:
        expect((d / ".uak/bin" / n).read_bytes() == new[n], "the update placed the new %s" % n)
    expect(not ran.exists(), "a program of the engine that was there ran: %s" % (ran.read_text() if ran.exists() else ""))
    expect("OLDER_ENGINE_PASS" not in out.stdout + out.stderr, "the older engine's output is shown")
    expect("UPDATE CHECK: PASS" not in checks, "PASS is what the older engine says: " + checks[:900])
    expect(FAIL_LINE + "Design lint" in checks, "the new design-lint's finding fails the step: " + checks[:1200])
    lint = checks.split(FAIL_LINE + "Design lint", 1)[1].split("UPDATE CHECK", 1)[0]
    expect(re.search(r"src/Screen\d\.tsx", lint), "the file the NEW design-lint refuses is named: " + lint[:800])
    expect(FAIL_LINE + "Kit smoke" in checks, "the new secret scan's finding fails Kit smoke: " + checks[:1200])
    smoke = checks.split(FAIL_LINE + "Kit smoke", 1)[1].split("UPDATE CHECK", 1)[0]
    expect("SECRET_FOUND" in smoke and "config.txt" in smoke, "the NEW scan's finding is named: " + smoke[:600])
    expect("clock" not in checks and FAIL_LINE + "Kit syntax" not in checks,
           "the older engine's broken script is not what is checked: " + checks[:1200])
    expect(not list(tmp.iterdir()), "nothing is left in the temporary folder")
    return "the new design-lint and the new scan found it; nothing of the older engine ran"


def children(pid):
    """(pid, pgid, args) of each process whose parent is pid."""
    ps = subprocess.run(["ps", "-u", str(os.getuid()), "-o", "pid=", "-o", "ppid=", "-o", "pgid=", "-o", "args="], capture_output=True,
                        text=True, errors="replace").stdout
    rows = [ln.split(None, 3) for ln in ps.splitlines()]
    return [(int(x[0]), int(x[2]), x[3]) for x in rows if len(x) == 4 and x[1] == str(pid)]


def stop(r, cmd, e, ready, limit, sig=signal.SIGTERM):
    """Start the installer, wait until ready() is true, send TERM (or sig). Returns its exit code, the seconds it took to end, its
    output, and the process groups of the `sleep 1` commands it ran in the foreground while it waited (with its own)."""
    # its output goes to a file: a pipe stays open for as long as a program it left behind lives
    log = Path(tempfile.mkstemp(prefix="stop-", suffix=".log", dir=str(r.scratch))[1])
    with open(log, "wb") as fh:
        p = subprocess.Popen([r.bash] + [str(c) for c in cmd], stdout=fh, stderr=subprocess.STDOUT, env=e, stdin=subprocess.DEVNULL)
    groups = set()
    try:
        end = time.monotonic() + 120
        while not ready() and time.monotonic() < end and p.poll() is None:
            time.sleep(0.1)
        expect(ready(), "the installer got as far as the program that waits: %s" % p.poll())
        own = os.getpgid(p.pid)
        t0 = time.monotonic()
        p.send_signal(sig)
        while p.poll() is None and time.monotonic() - t0 < limit:
            groups.update(g for _, g, a in children(p.pid) if a.strip() == "sleep 1")
            time.sleep(0.3)
        took = time.monotonic() - t0
        if p.poll() is None:   # still there at the limit: the caller's bounds on the seconds say so, after its own clean-up
            p.kill()
        p.wait(timeout=20)
        text = log.read_text(encoding="utf-8", errors="replace")
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
    return p.returncode, took, text, groups, own


def gone(pids, seconds=5):
    end = time.monotonic() + seconds
    while any(alive(k) for k in pids) and time.monotonic() < end:
        time.sleep(0.2)
    return not any(alive(k) for k in pids)


def an_adoption_that_ignores_the_stop_is_killed(r):
    """One TERM and no further deadline: a lib/adopt.sh that notes the TERM and goes on kept the installer for ever."""
    if WINDOWS:
        return "SKIP: signals to a Git Bash process are not POSIX on Windows"
    root = adopt_stubbed(r)
    d = project(r, NAME + "deaf")
    (d / ".uak").mkdir()
    (d / ".uak/ADOPTED").write_text("adopted\n", encoding="utf-8")
    args = r.scratch / "adopt-deaf.txt"
    pidfile, sig, kid = (Path(str(args) + x) for x in (".pid", ".sig", ".kid"))
    ready = lambda: pidfile.exists() and pidfile.read_text().strip() != ""   # noqa: E731
    cmd = [root / "install.sh", "--update", d]
    # the ordinary stop first: an adoption that obeys TERM ends at once, with its own code
    e = r.env.copy()
    e.update(env_for(r, {"UAK_TEST_ADOPT_ARGS": str(args), "UAK_TEST_ADOPT_MODE": "wait"})[0])
    rc, took, text, _, _ = stop(r, cmd, e, ready, 20)
    expect(rc == 130 and took < 4 and sig.exists(), "an adoption that obeys the stop ends at once, with its code: %s in %.1f s %s" % (rc, took, text[-300:]))
    expect("was killed" not in text, "and nothing is said of a kill: " + text[-300:])
    for f in (pidfile, sig):
        f.unlink()
    e = r.env.copy()
    extra, tmp = env_for(r, {"UAK_TEST_ADOPT_ARGS": str(args), "UAK_TEST_ADOPT_MODE": "stubborn"})
    e.update(extra)
    rc, took, text, groups, own = stop(r, cmd, e, ready, 30)
    stub, child = int(pidfile.read_text().strip()), int(kid.read_text().strip())
    try:
        expect(sig.exists(), "the stop was passed on to the adoption first (TERM): it may end as it chooses to")
        expect(9.5 <= took <= 14, "the installer ends 10 s after the stop, not sooner and not never: %.1f s" % took)
        expect(rc == 143, "with the status of the signal it was stopped by: %s" % rc)
        said = [ln for ln in text.splitlines() if "did not end within 10 s of the stop and was killed" in ln]
        expect(len(said) == 1, "one line says the adoption was killed: " + text[-500:])
        expect("UPDATE CHECK" not in text, "no check after a killed adoption")
        expect(gone([stub]), "the adoption that ignored TERM is gone")
        expect(gone([child]), "and the program it had started (its process group), not its shell alone: %s" % child)
        # job control is off again after the launch (`set +m`): what the installer runs next is in its own group
        expect(groups == {own}, "the installer's foreground commands after the launch run in its own process group: %r, own %s" % (groups, own))
        expect(not list(tmp.iterdir()), "nothing is left in the temporary folder")
    finally:
        for k in (stub, child):
            if alive(k):
                os.kill(k, signal.SIGKILL)
    return "obeyed: at once; ignored: killed with its group after %.1f s, exit 143" % took


def a_step_that_ignores_the_stop_is_killed(r):
    """The same for a step of the checks: at its bound, and when the installer is stopped while it runs."""
    if WINDOWS:
        return "SKIP: signals to a Git Bash process are not POSIX on Windows"
    root = stubbed(r)
    d = project(r, NAME + "deaf step")
    first, _ = run(r, source(r), d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    n, nk = len(started(r)), len(kids(r))
    t0 = time.monotonic()
    out, tmp = run(r, root, d, "--update", env={"UAK_UPDATE_CHECK_SECONDS": "2", "UAK_TEST_STUBBORN": "1"})
    took = time.monotonic() - t0
    try:
        expect(out.returncode == 0, "update failed: " + out.stdout[-500:] + out.stderr[-500:])
        expect(len(started(r)) == n + 1 and "UPDATE CHECK: Design lint did not end in 2 s" in out.stdout, "the bound is said: " + out.stdout[-700:])
        expect(Path(str(r.scratch / "started.log") + ".term").exists(), "the step got TERM first")
        expect(took < 35, "TERM at 2 s, KILL 10 s later: the update does not wait for the step's 40 s: %.1f s" % took)
        nothing_of_the_step_runs(r, tmp, nk)
        expect(not list(tmp.iterdir()), "the temporary folder is removed")
    finally:
        for k in kids(r)[nk:] + [int(x) for x in started(r)[n:]]:
            if alive(k):
                os.kill(k, signal.SIGKILL)
    # stopped while the step runs
    n, nk = len(started(r)), len(kids(r))
    e = r.env.copy()
    extra, tmp = env_for(r, {"UAK_TEST_STUBBORN": "1"})
    e.update(extra)
    rc, took, text, groups, own = stop(r, [root / "install.sh", "--mode", "sprint", "--update", d], e, lambda: len(kids(r)) > nk, 30)
    try:
        expect(9.5 <= took <= 14, "a stopped installer ends 10 s after the stop when the step ignores TERM: %.1f s" % took)
        expect(rc == 143, "with the status of the stop: %s" % rc)
        expect(text.count("did not end within 10 s of the stop and was killed") == 1, "one line says the step was killed: " + text[-400:])
        expect(gone([int(x) for x in started(r)[n:]]), "the step is gone")
        nothing_of_the_step_runs(r, tmp, nk)
        expect(not list(tmp.iterdir()), "the temporary folder is removed: %s" % [q.name for q in tmp.iterdir()])
        # job control is off again after each launch (`set +m`): the installer's own commands run in its group
        expect(groups == {own}, "the installer's foreground commands run in its own process group: %r, own %s" % (groups, own))
    finally:
        for k in kids(r)[nk:] + [int(x) for x in started(r)[n:]]:
            if alive(k):
                os.kill(k, signal.SIGKILL)
    return "killed at the bound (%.1f s after the stop when stopped), nothing left" % took


def the_watchdog_ends_with_its_step(r):
    """The process that counts a step's seconds is stopped when the step ends: it does not live on until its next look (a
    second later) or its bound. The steps here end at once; right after the installer has ended, no process of its own is
    left (a watchdog is a copy of the installer's shell: its command line is the installer's). A watchdog that is only
    waited for, not stopped, leaves nothing either (the update is a second slower per step): this row does not tell those apart."""
    if WINDOWS:
        return "SKIP: the same shell code as on Linux and macOS; kept off the Windows job for its seconds"
    root = stubbed(r)
    d = project(r, NAME + "watchdog")
    first, _ = run(r, source(r), d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    out, tmp = run(r, root, d, "--update", env={"UAK_TEST_QUICK": "1"})
    ps = subprocess.run(["ps", "-u", str(os.getuid()), "-o", "pid=", "-o", "args="], capture_output=True, text=True, errors="replace").stdout
    expect(out.returncode == 0 and "UPDATE CHECK: PASS" in out.stdout, "the update ran its checks: " + out.stdout[-500:] + out.stderr[-300:])
    left = [ln.strip()[:200] for ln in ps.splitlines() if str(root / "install.sh") in ln and "watchdog" in ln]
    expect(not left, "a watchdog is left right after the installer ended: %s" % left[:3])
    return "no process of the installer left when it ends"


def a_group_is_never_named_by_nothing_0_or_1(r):
    """`kill -- -1` is every process of the user and `kill -- -0` the installer's own group: the installer's functions that
    signal a group are called here with such words, and with a real number, with `kill` replaced by a function that only
    writes down what it was asked (nothing is signalled by this row)."""
    if WINDOWS:
        return "SKIP: no process group is asked for on Git Bash"
    inst = (r.package.parent / "install.sh").read_text(encoding="utf-8")
    block = inst.split("# uak-region:begin update-preview", 1)[1].split("uc_stop() {", 1)[0]
    expect("uc_kill() {" in block and "uc_end() {" in block, "install.sh has uc_kill and uc_end before uc_stop")
    log = r.scratch / "kill-asked.txt"
    script = r.scratch / "kill-guard.sh"
    script.write_text("kill() { printf '%s\\n' \"$*\" >> \"$LOG\"; return 1; }\nsleep() { :; }\n" + block +
                      "\nfor w in '' 0 1 -1 12x ' 7' '1 2'; do uc_kill \"$w\"; uc_kill \"$w\" KILL; uc_alive \"$w\" && echo ALIVE; uc_end \"$w\"; done\n"
                      "printf 'guarded\\n' >> \"$LOG\"\nuc_kill 4242 KILL\nuc_kill 4243\n", encoding="utf-8", newline="\n")
    e = r.env.copy()
    e["LOG"] = str(log)
    out = subprocess.run([r.bash, str(script)], capture_output=True, text=True, env=e, timeout=60)
    asked = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    expect(out.returncode == 0 and "guarded" in asked, "the functions ran: %s %s" % (out.returncode, out.stderr[-300:]))
    expect(asked[:asked.index("guarded")] == [] and "ALIVE" not in out.stdout,
           "an empty word, 0, 1 or a word that is no number reached kill: %r" % asked[:6])
    expect(asked[asked.index("guarded") + 1:] == ["-s KILL -- -4242", "-s KILL 4242", "-s TERM -- -4243", "-s TERM 4243"],
           "a real pid: its group first, then the process alone: %r" % asked)
    return "no kill for '', 0, 1, -1 or a non-number; the group of a real pid"


def on_a_terminal(cmd, e, tostop, limit, ready=None, keys=b""):
    """Run cmd as the foreground job of a terminal made for it (a pty, a new session: its process groups are this row's
    own), with TOSTOP set or not; once ready() is true, type keys. Returns its exit code (None: it had not ended at the
    limit), the seconds from the start (from the keys, when keys were typed), what the terminal showed, and the processes
    found at the end, as `ps` shows them: those on the terminal and those the command started, down to the last one (a
    program in a session of its own has no terminal). Each of them is then killed by pid and the command reaped, whatever
    happened."""
    import fcntl
    import select
    import termios
    master, slave = os.openpty()
    tty = os.ttyname(slave)
    if tostop:
        a = termios.tcgetattr(slave)
        a[3] |= termios.TOSTOP
        termios.tcsetattr(slave, termios.TCSANOW, a)
    pid = os.fork()
    if pid == 0:   # the child: a session of its own whose terminal is the pty, then the command
        try:
            os.setsid()
            os.close(master)
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
            for fd in (0, 1, 2):
                os.dup2(slave, fd)
            if slave > 2:
                os.close(slave)
            os.execve(str(cmd[0]), [str(c) for c in cmd], e)
        finally:
            os._exit(127)
    os.close(slave)
    got, rc, typed = b"", None, not keys
    t0 = time.monotonic()

    def listed():
        ps = subprocess.run(["ps", "-u", str(os.getuid()), "-o", "pid=", "-o", "ppid=", "-o", "tty=", "-o", "stat=", "-o", "args="],
                            capture_output=True, text=True, errors="replace").stdout
        rows = [ln.split(None, 4) for ln in ps.splitlines()]
        rows = [x for x in rows if len(x) == 5 and x[0].isdigit() and x[1].isdigit()]
        found = {int(x[0]) for x in rows if "/dev/" + x[2] == tty}
        todo = [pid]
        while todo:   # and whatever the command started, on the terminal or not
            k = todo.pop()
            for x in rows:
                if int(x[1]) == k and int(x[0]) not in found | {pid}:
                    found.add(int(x[0]))
                    todo.append(int(x[0]))
        return [(int(x[0]), x[3], x[4][:120]) for x in rows if int(x[0]) in found and (int(x[0]) != pid or rc is None)]

    def show(seconds):
        nonlocal got
        if select.select([master], [], [], seconds)[0]:
            try:
                data = os.read(master, 65536)
            except OSError:   # EIO: nobody holds the terminal any more
                return False
            got += data
            return bool(data)
        return True

    try:
        while time.monotonic() - t0 < limit:
            show(0.2)
            if not typed and ready():
                typed = True
                t0 = time.monotonic()
                os.write(master, keys)
            done, status = os.waitpid(pid, os.WNOHANG)
            if done:
                rc = os.WEXITSTATUS(status) if os.WIFEXITED(status) else 128 + os.WTERMSIG(status)
                break
        took = time.monotonic() - t0
        end = time.monotonic() + 2
        while rc is not None and time.monotonic() < end and show(0.2):   # what it had still to show
            pass
        left = listed()
    finally:
        for k, _, _ in listed():
            try:
                os.kill(k, signal.SIGKILL)
            except OSError:
                pass
        if rc is None:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
            os.waitpid(pid, 0)
        os.close(master)
    return rc, took, got.decode("utf-8", "replace").replace("\r\n", "\n"), left


def no_terminal():
    """Why a row that needs a terminal of its own cannot run here, or nothing."""
    if WINDOWS:
        return "SKIP: no pty on Windows (and no process group is asked for on Git Bash)"
    try:
        import pty  # noqa: F401
        import termios  # noqa: F401
    except ImportError:
        return "SKIP: this Python has no pty"
    return ""


def an_adopted_update_ends_on_a_terminal_that_stops_background_output(r):
    """Seen (round 3's code, a pty with `stty tostop`): `install.sh --update` of an adopted project printed nothing and
    never ended: lib/adopt.sh, launched under `set -m`, was a background process group of the terminal and its first line
    stopped it (SIGTTOU, state T). The real lib/adopt.sh: a first adoption and an update, on a terminal that stops
    background output, end as on one that does not."""
    skip = no_terminal()
    if skip:
        return skip
    root = source(r)
    d = project(r, NAME + "tostop")
    e = r.env.copy()
    extra, tmp = env_for(r)
    e.update(extra)
    # a first adoption is lib/adopt.sh in the installer's place (the terminal's foreground job, as it always was)
    rc, took, text, left = on_a_terminal([r.bash, root / "install.sh", "--adopt", d], e, True, 150)
    expect(rc == 0 and (d / ".uak/ADOPTED").is_file(), "a first adoption ends on such a terminal: exit %s after %.1f s, on the terminal: %s; %s" % (rc, took, left, text[-600:]))
    up = [r.bash, root / "install.sh", "--update", "--mode", "marathon", d]
    rc0, took0, plain, left0 = on_a_terminal(up, e, False, 90)
    expect(rc0 == 0 and "UPDATE CHECK: PASS" in plain, "the update on an ordinary terminal: exit %s after %.1f s: %s" % (rc0, took0, plain[-600:]))
    rc, took, text, left = on_a_terminal(up, e, True, 30)
    stopped = [x for x in left if x[1].startswith("T")]
    expect(rc is not None, "the update of an adopted project does not end in 30 s on a terminal that stops background output (stty tostop); "
           "stopped there: %s; it showed: %r" % (stopped or left, text[-300:]))
    expect(rc == 0, "it ends 0 there: %s %s" % (rc, text[-600:]))
    last = lambda t: [ln for ln in t.splitlines() if ln.strip()][-8:]   # noqa: E731
    expect(last(text) == last(plain) and "UPDATE CHECK: PASS (Kit smoke, Kit syntax, Design lint)" in text and "Updated the kit in" in text,
           "it says what it says on an ordinary terminal: %r / %r" % (last(plain), last(text)))
    expect(not left and not left0, "nothing is left on the terminal: %s %s" % (left0, left))
    expect(not list(tmp.iterdir()), "nothing is left in the temporary folder")
    return "adoption and update end on a terminal with TOSTOP (update: %.1f s, %.1f s without), same last lines" % (took, took0)


def ctrl_c_on_the_terminal_stops_the_adoption(r):
    """Ctrl-C: the terminal sends INT to its foreground group, the installer's; lib/adopt.sh has a group of its own, so
    the installer passes the stop on. An adoption that obeys ends at once with its own code; one that ignores it is killed
    with its group 10 s later and the installer ends 130. With and without TOSTOP, an adoption that speaks first."""
    skip = no_terminal()
    if skip:
        return skip
    root = adopt_stubbed(r)
    d = project(r, NAME + "ctrl-c")
    (d / ".uak").mkdir()
    (d / ".uak/ADOPTED").write_text("adopted\n", encoding="utf-8")
    args = r.scratch / "adopt-ctrl-c.txt"
    pidfile, sig, kid = (Path(str(args) + x) for x in (".pid", ".sig", ".kid"))
    ready = lambda: pidfile.exists() and pidfile.read_text().strip() != ""   # noqa: E731
    said = []
    for tostop, mode in ((False, "wait"), (True, "wait"), (True, "stubborn")):
        for f in (pidfile, sig, kid):
            if f.exists():
                f.unlink()
        e = r.env.copy()
        extra, tmp = env_for(r, {"UAK_TEST_ADOPT_ARGS": str(args), "UAK_TEST_ADOPT_MODE": mode, "UAK_TEST_ADOPT_SAY": "1"})
        e.update(extra)
        rc, took, text, left = on_a_terminal([r.bash, root / "install.sh", "--update", d], e, tostop, 40, ready, b"\x03")
        what = "%s, TOSTOP %s" % (mode, "on" if tostop else "off")
        mine = [int(f.read_text().split()[0]) for f in (pidfile, kid) if f.exists()]
        try:
            expect(ready(), "%s: the adoption got as far as waiting (it speaks first: stopped by its own output?): on the terminal %s; %r" % (what, left, text[-300:]))
            for line in ("adopt stub: speaks\n", "adopt stub: speaks too\n", "adopt stub: and a program it started\n"):
                expect(text.count(line) == 1, "%s: what the adoption says reaches the terminal, once: %r in %r" % (what, line, text[-400:]))
            expect(rc == 130, "%s: Ctrl-C ends the installer with 130: %s %r" % (what, rc, text[-400:]))
            expect(sig.exists(), "%s: the stop was passed on to the adoption" % what)
            if mode == "wait":
                expect(took < 4 and "was killed" not in text, "%s: an adoption that obeys ends at once: %.1f s %r" % (what, took, text[-300:]))
            else:
                expect(9.5 <= took <= 14, "%s: an adoption that ignores the stop is killed 10 s after Ctrl-C: %.1f s" % (what, took))
                expect(text.count("did not end within 10 s of the stop and was killed") == 1, "%s: one line says so: %r" % (what, text[-400:]))
            expect(gone(mine), "%s: the adoption and the program it started are gone: %s" % (what, [k for k in mine if alive(k)]))
            expect(not left, "%s: nothing is left on the terminal: %s" % (what, left))
            expect("UPDATE CHECK" not in text, "%s: no check after a stopped adoption" % what)
        finally:
            for k in mine:
                if alive(k):
                    os.kill(k, signal.SIGKILL)
        said.append("%s %.1f s" % (what, took))
    return "exit 130: " + "; ".join(said)


def a_hangup_leaves_nothing_of_the_adoption(r):
    """A HUP is passed on as HUP: a lib/adopt.sh with no trap for it dies at once and the programs it had started lived
    on (the group was only swept at the 10 s deadline, which a dead adoption never reaches)."""
    if WINDOWS:
        return "SKIP: signals to a Git Bash process are not POSIX on Windows"
    root = adopt_stubbed(r)
    d = project(r, NAME + "hup")
    (d / ".uak").mkdir()
    (d / ".uak/ADOPTED").write_text("adopted\n", encoding="utf-8")
    args = r.scratch / "adopt-hup.txt"
    pidfile, kid = Path(str(args) + ".pid"), Path(str(args) + ".kid")
    ready = lambda: pidfile.exists() and pidfile.read_text().strip() != ""   # noqa: E731
    took = {}
    for deaf in ("", "1"):
        for f in (pidfile, kid):
            if f.exists():
                f.unlink()
        e = r.env.copy()
        extra, tmp = env_for(r, {"UAK_TEST_ADOPT_ARGS": str(args), "UAK_TEST_ADOPT_MODE": "hup", "UAK_TEST_ADOPT_DEAF": deaf})
        e.update(extra)
        rc, took[deaf], text, groups, own = stop(r, [root / "install.sh", "--update", d], e, ready, 30, signal.SIGHUP)
        stub, started_by_it = int(pidfile.read_text().strip()), [int(x) for x in kid.read_text().split()]
        try:
            expect(len(started_by_it) == (2 if deaf else 1), "the stub wrote down what it started: %s" % started_by_it)
            expect(rc == 129, "a HUP ends the installer with 129: %s %s" % (rc, text[-300:]))
            expect(gone([stub], 1), "the adoption died of the HUP")
            if not deaf:
                expect(took[deaf] < 5, "at once: %.1f s" % took[deaf])
                expect(gone(started_by_it, 1), "the program the adoption had started is gone when the installer ends (sleep 60): %s" % started_by_it)
                expect("was killed" not in text and "were killed" not in text, "nothing is said of a kill: " + text[-300:])
            else:
                expect(9.5 <= took[deaf] <= 14, "a program that ignores TERM and HUP has until 10 s after the stop: %.1f s" % took[deaf])
                expect(gone(started_by_it, 1), "then it is killed with the rest of the group: %s" % [k for k in started_by_it if alive(k)])
                expect(text.count("were still running 10 s after the stop and were killed") == 1, "one line says so: " + text[-400:])
            expect(groups <= {own}, "the installer's foreground commands run in its own process group: %r, own %s" % (groups, own))
            expect("UPDATE CHECK" not in text, "no check after a stopped adoption")
        finally:
            for k in [stub] + started_by_it:
                if alive(k):
                    os.kill(k, signal.SIGKILL)
    return "exit 129; what the adoption left is ended at once (%.1f s), a deaf one killed after %.1f s" % (took[""], took["1"])


def a_stopped_step_ends_with_the_signals_status(r):
    """The installer stopped while a step of the checks runs ended 143 whatever the signal; an adopted project's update
    gave 130 for INT and 129 for HUP. The same three now."""
    if WINDOWS:
        return "SKIP: signals to a Git Bash process are not POSIX on Windows"
    root = stubbed(r)
    d = project(r, NAME + "status")
    first, _ = run(r, source(r), d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    got = []
    for sig, want in ((signal.SIGTERM, 143), (signal.SIGINT, 130), (signal.SIGHUP, 129)):
        n, nk = len(started(r)), len(kids(r))
        e = r.env.copy()
        extra, tmp = env_for(r)
        e.update(extra)
        rc, took, text, _, _ = stop(r, [root / "install.sh", "--mode", "sprint", "--update", d], e, lambda: len(kids(r)) > nk, 20, sig)
        try:
            expect(rc == want, "stopped by signal %d while a step runs, the installer ends %d: %s %s" % (sig, want, rc, text[-300:]))
            expect(took < 5 and "UPDATE CHECK: PASS" not in text, "at once, and no PASS: %.1f s" % took)
            nothing_of_the_step_runs(r, tmp, nk)
            expect(not list(tmp.iterdir()), "the temporary folder is removed")
        finally:
            for k in kids(r)[nk:] + [int(x) for x in started(r)[n:]]:
                if alive(k):
                    os.kill(k, signal.SIGKILL)
        got.append(str(rc))
    return "TERM, INT, HUP: " + ", ".join(got)


def without_a_python_the_adoption_is_still_called(r):
    """The session of its own is made with Python; where no Python answers (lib/adopt.sh then says so and refuses), the
    installer still calls lib/adopt.sh, in its own group as before round 3, and its exit code is the installer's."""
    if WINDOWS:
        return "SKIP: no session is asked for on Git Bash"
    root = adopt_stubbed(r)
    d = project(r, NAME + "no python")
    (d / ".uak").mkdir()
    (d / ".uak/ADOPTED").write_text("adopted\n", encoding="utf-8")
    none = r.scratch / "no-python"
    none.mkdir()
    for name in ("python3", "python"):
        (none / name).write_text("#!/bin/sh\nexit 49\n", encoding="utf-8", newline="\n")
        (none / name).chmod(0o755)
    args = r.scratch / "adopt-no-python.txt"
    e = env_for(r, {"UAK_TEST_ADOPT_ARGS": str(args)})[0]
    e["PATH"] = str(none) + os.pathsep + e["PATH"]
    out = run_install(r, root, d, "--update", "--no-check", env=e)
    expect(out.returncode == 0 and out.stdout.count("adopt stub: done") == 1 and args.exists(),
           "lib/adopt.sh was called once and ended 0: %s %s" % (out.returncode, out.stdout[-300:] + out.stderr[-300:]))
    fail = run_install(r, root, d, "--update", env=dict(e, UAK_TEST_ADOPT_MODE="fail"))
    expect(fail.returncode == 7 and "UPDATE CHECK" not in fail.stdout + fail.stderr, "its refusal is the installer's: %s %s" % (fail.returncode, fail.stderr[-300:]))
    return "called without a session, exit code passed through"


def the_adoption_starts_with_the_signals_of_a_first_adoption(r):
    """lib/adopt.sh is started through a background command and Python: a shell without job control hands a background
    command INT and QUIT as "ignored", Python ignores PIPE, and an ignored signal is handed down to every program. The
    update's lib/adopt.sh gets them as a first adoption does (the installer replaced by lib/adopt.sh): all default."""
    if WINDOWS:
        return "SKIP: signals to a Git Bash process are not POSIX on Windows"
    root = adopt_stubbed(r)
    seen = {}
    for how in ("first", "update"):
        d = project(r, NAME + "signals " + how)
        if how == "update":
            (d / ".uak").mkdir()
            (d / ".uak/ADOPTED").write_text("adopted\n", encoding="utf-8")
        f = r.scratch / ("adopt-signals-%s.txt" % how)
        e = env_for(r, {"UAK_TEST_ADOPT_ARGS": str(r.scratch / "adopt-signals-args.txt"), "UAK_TEST_ADOPT_SIGNALS": str(f)})[0]
        out = run_install(r, root, d, *(("--adopt",) if how == "first" else ("--update", "--no-check")), env=e)
        expect(out.returncode == 0 and f.exists(), "the %s ran lib/adopt.sh: %s %s" % (how, out.returncode, out.stdout[-300:] + out.stderr[-300:]))
        seen[how] = f.read_text(encoding="utf-8").strip()
    expect(seen["first"] == "pipe=141 int=trapped quit=trapped", "a first adoption starts with PIPE, INT and QUIT default: %r" % seen["first"])
    expect(seen["update"] == seen["first"], "and so does the update of an adopted project: %r, a first adoption %r" % (seen["update"], seen["first"]))
    return "PIPE, INT and QUIT default in both"


# The parent of the canary row: it starts a `sleep 300` and the installer in its own process group, says what it sees and
# waits for the row's word before it ends the sleep itself.
CANARY = """import os, subprocess, sys, time
out, cmd = sys.argv[1], sys.argv[2:]
sibling = subprocess.Popen(["sleep", "300"])
with open(out + ".log", "wb") as log:
    inst = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
with open(out + ".pids", "w") as f:
    f.write("%d %d %d %d %d\\n" % (os.getpid(), os.getpgid(0), sibling.pid, inst.pid, os.getpgid(inst.pid)))
rc = inst.wait()
with open(out + ".rc", "w") as f:
    f.write("%d %s\\n" % (rc, "alive" if sibling.poll() is None else "ended %s" % sibling.returncode))
end = time.time() + 60
while not os.path.exists(out + ".go") and time.time() < end:
    time.sleep(0.1)
sibling.kill()
sibling.wait()
with open(out + ".done", "w") as f:
    f.write("ok\\n")
"""


def the_group_kill_never_reaches_the_installers_own_group(r):
    """The KILL of a step that ignores TERM goes to the step's process group, never to the installer's own (`kill 0`,
    `kill -- -$PGID`): the installer runs here as a child of a small program, in that program's group, next to a
    `sleep 300` of that program. After the watchdog has killed the deaf step, both are alive. They live in a session made
    for this row, so a KILL aimed at the wrong group ends them and not the test."""
    if WINDOWS:
        return "SKIP: no process group is asked for on Git Bash"
    root = stubbed(r)
    d = project(r, NAME + "canary")
    first, _ = run(r, source(r), d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    n, nk = len(started(r)), len(kids(r))
    out = r.scratch / "canary"
    script = r.scratch / "canary.py"
    script.write_text(CANARY, encoding="utf-8", newline="\n")
    e = r.env.copy()
    extra, tmp = env_for(r, {"UAK_UPDATE_CHECK_SECONDS": "2", "UAK_TEST_STUBBORN": "1"})
    e.update(extra)
    pids, rcfile = Path(str(out) + ".pids"), Path(str(out) + ".rc")
    parent = subprocess.Popen([sys.executable, str(script), str(out), r.bash, str(root / "install.sh"), "--mode", "sprint", "--update", str(d)],
                              env=e, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    sibling = None
    t0 = time.monotonic()
    try:
        end = time.monotonic() + 90
        while not rcfile.exists() and parent.poll() is None and time.monotonic() < end:
            time.sleep(0.2)
        took = time.monotonic() - t0
        expect(pids.exists(), "the row's parent started the installer")
        ppid, pgid, sibling, inst, inst_pgid = (int(x) for x in pids.read_text().split())
        expect(ppid == parent.pid and pgid == parent.pid and inst_pgid == pgid and pgid != os.getpgid(0),
               "the installer ran in the group of the row's parent, not the test's: %s %s %s (the test's %s)" % (ppid, pgid, inst_pgid, os.getpgid(0)))
        log = Path(str(out) + ".log").read_text(encoding="utf-8", errors="replace")
        expect(parent.poll() is None and alive(sibling),
               "the installer's kill reached its own process group: the program that started it %s and that program's `sleep 300` %s (neither is the installer's to signal); the installer said: %s"
               % ("is alive" if parent.poll() is None else "was ended (status %s)" % parent.returncode, "is alive" if alive(sibling) else "was ended", log[-300:]))
        expect(rcfile.exists(), "the installer ended within 90 s: " + log[-300:])
        rc, state_of_sibling = rcfile.read_text().split(None, 1)
        expect("UPDATE CHECK: Design lint did not end in 2 s" in log and rc == "0", "the watchdog fired on the deaf step and the update ended 0: %s %s" % (rc, log[-500:]))
        expect(state_of_sibling.strip() == "alive", "the parent's `sleep 300` after the kill: " + state_of_sibling)
        expect(took < 35, "the deaf step was killed 10 s after its bound of 2 s (its group, and no other), the update did not wait for its 40 s: %.1f s" % took)
        nothing_of_the_step_runs(r, tmp, nk)   # and the KILL did reach the step's own group
        Path(str(out) + ".go").write_text("go\n", encoding="utf-8")
        parent.wait(timeout=20)
        expect(Path(str(out) + ".done").exists() and gone([sibling], 2), "the parent ended its own sleep")
    finally:
        if parent.poll() is None:
            parent.kill()
            parent.wait()
        for k in ([sibling] if sibling else []) + kids(r)[nk:] + [int(x) for x in started(r)[n:]]:
            if alive(k):
                os.kill(k, signal.SIGKILL)
    return "the deaf step's group was killed; the installer's own group (its parent, a sibling sleep) lives"


def no_step_is_on_the_installers_terminal(r):
    """Every bash opens /dev/tty when it starts. On macOS that open, in the installer's session, keeps one more reference to
    the terminal until the session ends, and the program that ends the session then waits in the kernel for its last output
    to be read, with no bound and deaf to KILL (test_install_choice hung there on `--update`: the checks are the only bash
    an update starts). So no bash started by the checks has the installer's terminal. A `bash` first in PATH writes down
    whether /dev/tty opens in it; the installer is the foreground job of a terminal, on Linux as on macOS."""
    skip = no_terminal()
    if skip:
        return skip
    root = source(r)
    d = project(r, NAME + "terminal")
    first, _ = run(r, root, d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    seen = r.scratch / "bash-seen.txt"
    folder = r.scratch / "bash-shim"
    folder.mkdir()
    (folder / "bash").write_text('#!/bin/sh\nif (: < /dev/tty) 2> /dev/null; then t=terminal; else t=none; fi\n'
                                 'printf \'%s %s\\n\' "$t" "$*" >> "$UAK_TEST_BASH_SEEN"\nexec "$UAK_TEST_REAL_BASH" "$@"\n', encoding="utf-8", newline="\n")
    (folder / "bash").chmod(0o755)
    e = r.env.copy()
    extra, tmp = env_for(r, {"UAK_TEST_BASH_SEEN": str(seen), "UAK_TEST_REAL_BASH": str(r.bash)})
    e.update(extra)
    e["PATH"] = str(folder) + os.pathsep + e["PATH"]
    rc, took, text, left = on_a_terminal([r.bash, root / "install.sh", "--mode", "sprint", "--update", "--terminal", d], e, False, 55)
    expect(rc == 0 and "UPDATE CHECK: PASS (Kit smoke, Kit syntax, Design lint)" in text, "the update ran its checks: exit %s after %.1f s: %s" % (rc, took, text[-600:]))
    calls = seen.read_text(encoding="utf-8", errors="replace").splitlines() if seen.exists() else []
    for name in ("smoke.sh", "syntax.sh", ".uak/bin/design-lint"):
        expect(any(ln.endswith(name) for ln in calls), "the bash of the step %s was seen: %s" % (name, calls[:5]))
    on = [ln for ln in calls if not ln.startswith("none ")]
    expect(not on, "%d of the %d bash of the checks have the installer's terminal as theirs: %s" % (len(on), len(calls), on[:4]))
    expect(not left and not list(tmp.iterdir()), "nothing is left: %s" % left)
    return "%d bash started by the checks, none on the installer's terminal" % len(calls)


def the_wizard_after_an_update_ends_when_nobody_reads_the_terminal(r):
    """The hang itself, as test_install_choice met it on macOS: `--update`, then the wizard in the installer's place, then a
    TERM while nobody reads the terminal: the wizard's last line stays unread. It ends all the same. Only macOS can fail this
    row (Linux does not wait for the terminal at exit); it has bounds of its own and never waits for a process that hangs."""
    skip = no_terminal()
    if skip:
        return skip
    import select
    root = source(r)
    d = project(r, NAME + "unread")
    first, _ = run(r, root, d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    e = {k: v for k, v in r.env.items() if k not in ("UAK_AGENT", "CI")}
    # no shims in PATH: on macOS /bin/sh is a bash too, and a git that is a script would open the terminal by itself
    e.update({"UAK_EXTERNAL_SKILLS": "off", "BROWSER": "true"})
    master, slave = os.openpty()
    p = subprocess.Popen([r.bash, str(root / "install.sh"), "--mode", "sprint", "--update", "--wizard", "--no-open", str(d)],
                         stdin=slave, stdout=slave, stderr=slave, env=e, cwd=str(r.scratch), start_new_session=True)
    os.close(slave)
    got = b""

    def read_until(done, seconds):
        nonlocal got
        end = time.monotonic() + seconds
        while time.monotonic() < end and not done():
            if select.select([master], [], [], 0.2)[0]:
                try:
                    got += os.read(master, 65536)
                except OSError:   # EIO: nobody holds the terminal any more
                    return

    try:
        read_until(lambda: b"with no request." in got or p.poll() is not None, 35)
        expect(b"with no request." in got and b"UPDATE CHECK: PASS" in got and p.poll() is None,
               "the update ended and the wizard took its place: %s %s" % (p.poll(), got.decode("utf-8", "replace")[-600:]))
        t0 = time.monotonic()
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            pass
        took = time.monotonic() - t0
        ended = p.poll()
    finally:
        if p.poll() is None:   # what it had still to show is read, which lets it go; then the terminal is closed
            p.kill()
            read_until(lambda: p.poll() is not None, 5)
        os.close(master)
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            pass
    expect(ended is not None, "10 s after a TERM the wizard has not ended: it waits for its terminal to be read (once it was: %s)" % p.poll())
    expect(ended == 0, "it ends as it does on any stop: %s" % ended)
    return "ended %.1f s after the TERM, its last line unread" % took


def without_a_python_a_step_is_still_ended_whole(r):
    """A step's session is made with Python; where none answers it gets a process group from `set -m`, so its bound still ends
    the program it started. And with a Python the watchdog, which is no session, still takes its own `sleep` with it."""
    if WINDOWS:
        return "SKIP: no process group is asked for on Git Bash"
    root = stubbed(r)
    d = project(r, NAME + "no python step")
    first, _ = run(r, source(r), d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    none = r.scratch / "no-python-step"
    none.mkdir()
    for name in ("python3", "python"):
        (none / name).write_text("#!/bin/sh\nexit 49\n", encoding="utf-8", newline="\n")
        (none / name).chmod(0o755)
    n, nk = len(started(r)), len(kids(r))
    path = str(none) + os.pathsep + env_for(r)[0]["PATH"]
    out, tmp = run(r, root, d, "--update", env={"UAK_UPDATE_CHECK_SECONDS": "3", "PATH": path})
    try:
        expect(out.returncode == 0 and len(started(r)) == n + 1 and "UPDATE CHECK: Design lint did not end in 3 s" in out.stdout,
               "the step ran and its bound is said: %s %s" % (out.returncode, out.stdout[-700:] + out.stderr[-300:]))
        nothing_of_the_step_runs(r, tmp, nk)
    finally:
        for k in kids(r)[nk:] + [int(x) for x in started(r)[n:]]:
            if alive(k):
                os.kill(k, signal.SIGKILL)
    e = r.env.copy()
    e.update(env_for(r, {"UAK_TEST_QUICK": "1"})[0])
    p = subprocess.Popen([r.bash, str(root / "install.sh"), "--mode", "sprint", "--update", str(d)], env=e, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        p.wait(timeout=60)
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
    ps = subprocess.run(["ps", "-u", str(os.getuid()), "-o", "pid=", "-o", "pgid=", "-o", "args="], capture_output=True, text=True, errors="replace").stdout
    left = [ln.strip()[:120] for ln in ps.splitlines() if ln.split()[1:2] == [str(p.pid)]]
    expect(p.returncode == 0 and not left, "a program of the installer's own group is left when it has ended (%s): %s" % (p.returncode, left))
    return "ended with the program it started; the watchdog leaves no sleep"


# Sourced by the installer's bash (BASH_ENV) for the rows that stop it at a POINT, not after a delay: just before the command
# that starts with UAK_TEST_POINT runs (in a step, of the step UAK_TEST_STEP), the installer gets the signal. UAK_TEST_DROP: the next signal the installer sends is lost.
AT_POINT = """unset BASH_ENV
set -T
trap 'case "$BASH_COMMAND" in "$UAK_TEST_POINT"*) if [ -z "${UAK_TEST_STEP:-}" ] || [ "${1:-}" = "$UAK_TEST_STEP" ]; then trap - DEBUG; : > "$UAK_TEST_HIT"; kill -s "$UAK_TEST_SIG" $$; [ -z "${UAK_TEST_DROP:-}" ] || eval "kill() { unset -f kill; }"; fi;; esac' DEBUG
"""


def stopped_at(r, cmd, extra, hit, limit=12):
    """Run the installer, which is signalled at a point of its own; returns its exit code (None: it had not ended at the
    limit), the seconds, its output and its temporary folder. hit: the file that says the point was reached."""
    e = r.env.copy()
    more, tmp = env_for(r, extra)
    e.update(more)
    log = Path(tempfile.mkstemp(prefix="point-", suffix=".log", dir=str(r.scratch))[1])
    if hit.exists():
        hit.unlink()
    t0 = time.monotonic()
    with open(log, "wb") as fh:
        p = subprocess.Popen([r.bash] + [str(c) for c in cmd], stdout=fh, stderr=subprocess.STDOUT, env=e, stdin=subprocess.DEVNULL)
    try:
        p.wait(timeout=limit)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        rc = None
        p.kill()
        p.wait()
    text = log.read_text(encoding="utf-8", errors="replace")
    expect(hit.exists(), "the row reached its point: %s %s" % (rc, text[-400:]))
    return rc, time.monotonic() - t0, text, tmp


def an_early_stop_of_the_adoption_is_not_lost(r):
    """A stop that came after the traps were set and before lib/adopt.sh's pid was known was only written down: the update
    went on to its end and the installer ended 0. Before the launch: nothing is launched. Between the launch and the line
    that keeps its pid: passed on. A stop the new process missed (it was still a copy of the installer's shell) is sent
    again a second later."""
    if WINDOWS:
        return "SKIP: signals to a Git Bash process are not POSIX on Windows"
    root = adopt_stubbed(r)
    d = project(r, NAME + "early")
    (d / ".uak").mkdir()
    (d / ".uak/ADOPTED").write_text("adopted\n", encoding="utf-8")
    args, hit = r.scratch / "adopt-early.txt", r.scratch / "early-hit"
    pidfile, point = Path(str(args) + ".pid"), r.scratch / "early-point.sh"
    point.write_text(AT_POINT, encoding="utf-8", newline="\n")
    folder = r.scratch / "early-python"
    folder.mkdir()
    # the first python3 the installer calls (which one can make a session?) signals it; the one that launches can miss a TERM
    (folder / "python3").write_text(
        '#!/bin/sh\ncase "$*" in\n'
        '  *hasattr\\(os*) if [ "$UAK_TEST_WHEN" = before ]; then : > "$UAK_TEST_HIT"; kill -s "$UAK_TEST_SIG" "$PPID"; fi;;\n'
        '  *os.setsid*) if [ "$UAK_TEST_WHEN" = missed ]; then trap : TERM; : > "$UAK_TEST_HIT"; kill -s TERM "$PPID"; sleep 0.6; trap - TERM; fi;;\n'
        'esac\nexec "$UAK_TEST_REAL_PYTHON" "$@"\n', encoding="utf-8", newline="\n")
    (folder / "python3").chmod(0o755)
    e = env_for(r)[0]
    base = {"PATH": str(folder) + os.pathsep + e["PATH"], "UAK_TEST_REAL_PYTHON": sys.executable, "UAK_TEST_HIT": str(hit),
            "UAK_TEST_ADOPT_ARGS": str(args), "UAK_TEST_ADOPT_MODE": "wait"}
    cmd = [root / "install.sh", "--update", d]
    said, bad = [], []
    for when, sig, codes in (("before", "TERM", (143,)), ("before", "INT", (130,)), ("before", "HUP", (129,)),
                             ("between", "TERM", (143, 130)), ("between", "INT", (130,)), ("between", "HUP", (129,)), ("missed", "TERM", (130, 143)),
                             ("between, missed", "TERM", (130, 143))):
        for f in (args, pidfile):
            if f.exists():
                f.unlink()
        extra = dict(base, UAK_TEST_WHEN=when, UAK_TEST_SIG=sig)
        if when.startswith("between"):
            extra.update({"BASH_ENV": str(point), "UAK_TEST_POINT": "adopt_pid=$!", "UAK_TEST_DROP": "1" if "missed" in when else ""})
        rc, took, text, tmp = stopped_at(r, cmd, extra, hit)
        time.sleep(0.3)
        mine = [int(x) for x in pidfile.read_text().split()] if pidfile.exists() else []
        what = "%s the launch, %s" % (when, sig)
        try:
            if rc not in codes or took > 6:
                bad.append("%s: ended %s after %.1f s, want %s at once: %r" % (what, rc, took, codes, text[-200:]))
            elif "UPDATE CHECK" in text or "adopt stub: done" in text or list(tmp.iterdir()):
                bad.append("%s: no update and no check: %r" % (what, text[-200:]))
            elif when == "before" and (args.exists() or text.count("nothing was updated") != 1):
                bad.append("%s: lib/adopt.sh is not launched, and one line says that nothing was updated: %r" % (what, text[-200:]))
            elif not gone(mine, 2):
                bad.append("%s: the adoption still runs" % what)
        finally:
            for k in mine:
                if alive(k):
                    os.kill(k, signal.SIGKILL)
        said.append("%s %s %s" % (when, sig, rc))
    expect(not bad, "an early stop is lost: " + "; ".join(bad))
    return ", ".join(said)


def an_early_stop_of_the_checks_leaves_nothing(r):
    """The same between the lines of the checks: the temporary folder is made and no trap knew it; a step or its watchdog is
    launched and its pid not kept yet: the step lived on, with nobody to count its seconds."""
    if WINDOWS:
        return "SKIP: signals to a Git Bash process are not POSIX on Windows"
    root = stubbed(r)
    d = project(r, NAME + "early check")
    first, _ = run(r, source(r), d)
    expect(first.returncode == 0, "install failed: " + first.stdout[-500:])
    hit, point = r.scratch / "check-hit", r.scratch / "check-point.sh"
    point.write_text(AT_POINT, encoding="utf-8", newline="\n")
    bad = []
    for at, step in (('mkdir "$uc_tmp/t"', ""), ("uc_pid=$!", "Design lint"), ("uc_dog=$!", "Design lint")):
        n, nk = len(started(r)), len(kids(r))
        rc, took, text, tmp = stopped_at(r, [root / "install.sh", "--mode", "sprint", "--update", d],
                                         {"BASH_ENV": str(point), "UAK_TEST_POINT": at, "UAK_TEST_STEP": step, "UAK_TEST_SIG": "TERM", "UAK_TEST_HIT": str(hit)}, hit, 30)
        time.sleep(1.2)   # a step left behind has had the time to say its pid, a watchdog to look again
        ps = subprocess.run(["ps", "-u", str(os.getuid()), "-o", "pid=", "-o", "args="], capture_output=True, text=True, errors="replace").stdout
        left = [ln.strip()[:120] for ln in ps.splitlines() if str(tmp) in ln or (str(root / "install.sh") in ln and "early check" in ln)]
        mine = [int(x) for x in started(r)[n:]] + kids(r)[nk:]
        try:
            if rc != 143 or left or any(alive(k) for k in mine) or list(tmp.iterdir()):
                bad.append("TERM just before %s: ended %s; still running: %s %s; left: %s" % (at, rc, left[:2], [k for k in mine if alive(k)], [q.name for q in tmp.iterdir()]))
        finally:
            for k in mine + [int(x.split()[0]) for x in left]:
                if alive(k):
                    os.kill(k, signal.SIGKILL)
    expect(not bad, "; ".join(bad))
    return "the folder made, the step launched, the watchdog launched: 143, nothing left"


TESTS = [an_update_names_what_would_fail, a_clean_update_passes, no_check_skips_it, a_first_install_runs_no_check,
         a_stopped_update_leaves_nothing, a_check_that_never_ends_is_bounded, the_lists_are_the_kits_own,
         the_scan_never_calls_the_projects_remote, an_adopted_project_is_checked_too, the_adoption_gets_its_own_arguments,
         the_checks_run_from_the_engine_just_placed, an_adoption_that_ignores_the_stop_is_killed,
         a_step_that_ignores_the_stop_is_killed, the_watchdog_ends_with_its_step, a_group_is_never_named_by_nothing_0_or_1,
         an_adopted_update_ends_on_a_terminal_that_stops_background_output, ctrl_c_on_the_terminal_stops_the_adoption,
         a_hangup_leaves_nothing_of_the_adoption, a_stopped_step_ends_with_the_signals_status,
         without_a_python_the_adoption_is_still_called, the_adoption_starts_with_the_signals_of_a_first_adoption,
         the_group_kill_never_reaches_the_installers_own_group, no_step_is_on_the_installers_terminal,
         the_wizard_after_an_update_ends_when_nobody_reads_the_terminal, without_a_python_a_step_is_still_ended_whole,
         an_early_stop_of_the_adoption_is_not_lost, an_early_stop_of_the_checks_leaves_nothing]
# Windows: installer runs are the slowest there; the rows that could differ are the two that run the real checks.
ON_WINDOWS = (an_update_names_what_would_fail, a_clean_update_passes, the_lists_are_the_kits_own)   # rounds 3 to 6 added none


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = skipped = 0
    with tempfile.TemporaryDirectory(prefix="uak-update-preview-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR", "GIT_NAMESPACE"):
            runner.env.pop(k, None)   # the installer runs on the throwaway projects only, never on the repository of the caller
        expect(str(Path(runner.env["HOME"]).resolve()).startswith(str(Path(tmp).resolve())), "HOME is inside the test's folder")
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started_at = time.monotonic()
            try:
                if WINDOWS and test not in ON_WINDOWS and not args.case:
                    note = "SKIP: the same shell code as on Linux and macOS; kept off the Windows job for its seconds"
                else:
                    note = test(runner)
                skip = note.startswith("SKIP")
                skipped += skip
                print("%s %s (%s, %.2fs)" % ("SKIP" if skip else "PASS", test.__name__, note, time.monotonic() - started_at))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("UPDATE_PREVIEW_RESULT %s failed=%d skipped=%d" % ("PASS" if not fails else "FAIL", fails, skipped))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
