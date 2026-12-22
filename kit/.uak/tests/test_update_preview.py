#!/usr/bin/env python3
"""UAK-462: `install.sh --update` ends by running the new kit's checks on the project (the syntax list and the secret scan
of the kit's smoke, the Kit syntax step of the workflow, design-lint) and says which step of the project's CI would fail,
with the first findings, before anything is committed. Seen: a project updated from 5.4.2 to 5.8.0 went red at once with
DESIGN_LINT_FAIL; another failed 21 times at "Kit syntax". The checks change nothing in the project, its .git or the home
folder, never run the project's own product command and never reach the network. Real install.sh, real Git, throwaway
projects inside the test's own folder."""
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
printf '%s\\n' "$$" > "${TMPDIR:?}/started"
printf '%s\\n' "$$" >> "$UAK_TEST_STARTED"
sleep 40
"""
CACHE = {}


def source(r):
    """One copy of the kit for the whole file, and a folder of programs that would reach the network: each says so."""
    if "root" not in CACHE:
        CACHE["root"] = kit_copy(r, "preview")
        shims = r.scratch / "net-shims"
        shims.mkdir()
        for name in ("curl", "wget", "ssh", "scp", "gh"):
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
    adapter(d, 'printf ran > "$(dirname "$0")/../../ADAPTER-RAN"\nif then fi (\n')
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
    expect(not list(tmp.iterdir()), "the temporary folder is removed")
    # A bound that is no number is not used (and never run as shell): the 300 s stand, and the real checks pass.
    bad = run_install(r, source(r), d, "--mode", "sprint", "--update", env=env_for(r, {"UAK_UPDATE_CHECK_SECONDS": "2; touch x"})[0])
    expect("UPDATE CHECK: PASS" in bad.stdout, "the checks ran with the default bound: " + bad.stdout[-300:] + bad.stderr[-300:])
    expect(not (d / "x").exists() and "touch" not in bad.stdout + bad.stderr, "the value is never run or shown")
    return "bounded at 2 s (%.1f s)" % took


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


TESTS = [an_update_names_what_would_fail, a_clean_update_passes, no_check_skips_it, a_first_install_runs_no_check,
         a_stopped_update_leaves_nothing, a_check_that_never_ends_is_bounded, the_lists_are_the_kits_own]
# Windows: installer runs are the slowest there; the rows that could differ are the two that run the real checks.
ON_WINDOWS = (an_update_names_what_would_fail, a_clean_update_passes, the_lists_are_the_kits_own)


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
