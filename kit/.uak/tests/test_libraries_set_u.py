#!/usr/bin/env python3
"""UAK-309: one test sources every library under `bash -u` and calls what it can on its empty-input path.
Why (2026-12-03, UAK-253): `local paths out shown= sim line` left `out` unset; the kit runs under `set -u`, so `uak next` stopped
with "out: unbound variable" on a task with no Paths, and no test sourced the libraries that way. UAK-306 to UAK-308 gave every
`local` a value and scripts/kit_lint.py keeps it so; this test is the other half: the libraries RUN under `set -u`.

What one run does (one `bash -u` process, scratch folder only, no Git remote, no network):
  1. sources, in the order bin/uak sources them (read from the file: lib/net.sh, lib/core.sh, the `for uak_lib in` line, which
     starts with uak-coordination), then every other lib/*.sh the glob finds (a new library is covered without editing this test);
  2. sets the globals bin/uak sets at its top level (every column-0 `NAME=value` it assigns, read from the file) over a fixture:
     an empty claims folder, and a backlog of one task (HACK-001) with no Paths line;
  3. calls EVERY function the libraries defined, twice, in a subshell with stdin closed: with nine empty arguments, and with the
     task ID first and eight empty after it (the path UAK-253 broke: a task with no Paths). A function that stops with
     "unbound variable" (or "bad substitution") is a failure that names the library, the function and bash's own message.
     Any other end (a refusal, `die`, a non-zero status) is the function's own contract on empty input, and is not judged.
What it does NOT call (SKIPPED below, each with why): functions that take a lock, wait, start or stop processes, or go to the
network or the forge (git fetch/push/clone, gh, curl, ssh). Not by a guess: gh, curl, ssh, scp, wget and git's network
subcommands are stubs on the PATH of the run; a called function that reaches one FAILS the test (add it to SKIPPED with why).
What it cannot see: an unbound read whose message goes to /dev/null inside the function (`2>/dev/null`), a branch the empty input
never takes, and a function reached only through a skipped one. Those stay the job of check_bare_local (every `local` has a value).

  every_library_survives_set_u        the run above passes; the glob finds at least 26 libraries and the run calls at least 380
                                      functions; every SKIPPED name still exists; the order is the one of bin/uak
  the_test_sees_a_planted_unset_local on a copy of the kit: mem_for_task with `out` bare (UAK-253's case, `local out` instead of
                                      `out=`) and, in another library, a bare `local x` read as "$x`: both are failures that
                                      name file, function and message, and nothing else fails
On bash 3.2 (macOS /bin/bash) a bare `local x` is the empty string, so `-u` cannot raise on it: there the plant leaves the name
undeclared instead, and the case says so in its result. Bare locals stay the job of check_bare_local on every system.
Run: python3 kit/.uak/tests/test_libraries_set_u.py [--case NAME] [--package KIT] [--verbose]"""
import argparse
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import expect, resolve_binary

LIBRARY_FLOOR = 26      # lib/*.sh the glob must find (26 on 2026-12-06); fewer means the glob or the folder broke
FUNCTION_FLOOR = 380    # functions the run must call (399 on 2026-12-06)
TIMEOUT = 300           # seconds for the whole run; a hang names the function it was in
TASK = "HACK-001"

# A lib/*.sh that is a program, not a library: sourcing it would run it (exec), so it is run under `bash -u` in a step of its own.
LAUNCHERS = {"lib/argv.sh": "uak-mcp runs it on Windows: it rebuilds the arguments from UAK_ARGC/UAK_ARG_n and execs UAK_ARGV0"}

# Not called, each with why. A name that no library defines any more FAILS (a stale entry hides nothing, so it must go).
SKIPPED = {
    # The network and the forge: a stub on the PATH proves each one reaches out before anything else it does on empty input.
    "coord_init": "fetches refs/uak/config from the remote (git fetch)",
    "coord_tick_mutate": "fetches the config ref, then takes the tick lock (git fetch, lock)",
    "mutate": "the transaction's own fetch and push of the claims branch (git fetch, git push)",
    "claim_mutate": "runs inside a transaction: first fetches the claims branch (git fetch)",
    "heartbeat_mutate": "runs inside a transaction: first fetches the claims branch (git fetch)",
    "claim_way_out": "git fetch of the base branch to count what is ahead",
    "gh_read": "gh api on the forge", "gh_whole": "gh api on the forge", "gh_failed_runs": "gh api on the forge",
    "gh_failed_lines": "gh api on the forge", "gh_rerun_failed": "gh run rerun on the forge",
    "rm_ci_required": "gh api: the branch protection of the forge", "rm_ci_commit": "gh api: the checks of a commit on the forge",
    "land_ready": "gh api: the pull request on the forge",
    "smoke_probe": "curl to a URL the product serves", "smoke_probe_one": "curl to a URL the product serves",
    "smoke_boot": "starts the product's server and curls it (a process and the network)",
    "smoke_stop": "stops the processes smoke_boot started (kill)", "init_smoke": "runs smoke_boot on a scratch product (processes, network)",
    "rm_train_build": "git clone of the repository into the candidate folder", "rm_train_run": "runs rm_train_build (git clone, the merge train)",
    "kit_latest_ask": "git ls-remote --tags of the kit's own remote, in the background, stopped after 20 s (found on Windows CI, run 47642529288: a fixture cannot keep it offline on every system)",
    "fresh_state": "git fetch of the claims branch into a transaction folder, retried with sleep",
    "status_run": "fresh_state: fetches the claims branch", "land_run": "fresh_state: fetches the claims branch",
    "merge_run": "fresh_state: fetches the claims branch", "rm_coord_update": "fresh_state: fetches the claims branch",
    "tick_run": "fresh_state: fetches the claims branch", "merge_run_gate": "fresh_state: fetches the claims branch",
    "rm_train_human": "fresh_state: fetches the claims branch", "msg_inbox_run": "fresh_state: fetches the claims branch",
    "transaction": "the fetch, commit and push loop of every mutation (git fetch, git push)",
    "rm_train_land": "fresh_state: fetches the claims branch", "recall_run": "fresh_state: fetches the claims branch",
    "lint_run": "fresh_state: fetches the claims branch", "digest_run": "fresh_state: fetches the claims branch", "pr_sync_run": "fresh_state: fetches the claims branch",
    "rm_train_resave": "fresh_state: fetches the claims branch",
    "msg_run": "fresh_state: fetches the claims branch",
    # A lock: a directory made, owned and later dropped; the plan keeps these out of an empty-input call.
    "uak_lock_take": "takes a lock (mkdir, waits when held)", "rc_lock": "takes the read-cache lock", "rc_put": "takes the read-cache lock",
    "rc_drop": "takes the read-cache lock", "merge_tick_lock": "takes the merge lock",
    "rm_coord_mutate": "takes the merge lock and pushes the coordination record",
    # Waiting and processes.
    "wait_run": "sleeps and polls until a timeout of minutes (uak wait)", "wait_free_holders": "polls the holders of a region (sleep, remote)",
    "merge_wait_run": "sleeps until the merge lands (uak merge --wait)",
}

# Names the engine assigns at run time, in the function that sets up the call (transaction, the argument loop, a `for`), before
# the function that reads them runs; the test gives them the value the engine would have by then. {FIX} is the scratch fixture.
RUNTIME_GLOBALS = {
    "AHEAD_ON": ("", "claim.sh: claim_ahead_check sets it first"), "ATTEMPT": ("1", "the callers of fresh_state set it"),
    "CLAIM": ("{FIX}/txroot/tx/claims/HACK-001.md", "claim_file, in each mutate"),
    "RECORD": ("{FIX}/txroot/tx/tasks/HACK-001.md", "task_file, in each mutate"),
    "DEPENDS": ("", "load_task"), "EXTEND_WAY": ("", "extend_mutate's caller"), "LG_X_CMD": ("?", "ledger_start"),
    "LINT_ERRORS": ("0", "lint_all"), "RC_DIR": ("{FIX}/tmp/uak-read-cache", "rc_dir"),
    "REMOTE_URL": ("{FIX}/remote.git", "fresh_state, from the remote's config"), "USER_NAME": ("fixture", "fresh_state, from git config"),
    "RM_TRAIN_CAND": ("", "rm_train_build"), "RM_TRAIN_COMMITS": ("", "rm_train_build"), "RM_TRAIN_IDS": ("", "rm_train_build"),
    "RM_TRAIN_LAND_COMMIT": ("", "rm_train_resume"), "STATE": ("AVAILABLE", "each mutate"),
    "UAK_JSON_META": ("{FIX}/tmp/meta", "json_run"), "WL": ("worklog/none.md", "the done and claim paths"),
    "coord_harness": ("unknown", "coord_who"), "opt": ("--fixture", "the argument loop of bin/uak"),
    "CLOCK_NOTE": ("", "status_run"), "DONE_NARROW_WHY": ("", "done_mutate"), "LG_X_AG": ("", "ledger_start"),
    "RM_TRAIN_LAND": ("", "rm_train_resume"), "UAK_JSON_DATA": ("{FIX}/tmp/data", "json_run"),
    "USER_EMAIL": ("fixture@example.invalid", "fresh_state, from git config"), "coord_model": ("unknown", "coord_who"),
    "DONE_NARROW_OUT": ("", "done_mutate"), "LG_X_TASK": ("", "ledger_start"), "RM_TRAIN_BRANCH": ("", "rm_train_resume"),
    "UAK_S_tasks": ("", "state_load"), "UAK_S_backlog": ("", "state_load"), "plan_ids": ("", "plan_check_run"), "task_branch": ("", "done_mutate"),
}

SHIMS = {
    "gh": 'printf "gh %s\\n" "$*" >> "$UAK_NETLOG"; exit 99',
    "curl": 'printf "curl %s\\n" "$*" >> "$UAK_NETLOG"; exit 99',
    "wget": 'printf "wget %s\\n" "$*" >> "$UAK_NETLOG"; exit 99',
    "ssh": 'printf "ssh %s\\n" "$*" >> "$UAK_NETLOG"; exit 99',
    "scp": 'printf "scp %s\\n" "$*" >> "$UAK_NETLOG"; exit 99',
    # git: its network subcommands are stubs, everything else is the real git (found before the PATH was changed).
    "git": '''sub=; skip=no
for a in "$@"; do
  if [ "$skip" = yes ]; then skip=no; continue; fi
  case "$a" in -C|-c|--git-dir|--work-tree|--namespace) skip=yes;; -*) ;; *) sub=$a; break;; esac
done
case "$sub" in fetch|push|clone|ls-remote|pull) printf "git %s\\n" "$*" >> "$UAK_NETLOG"; exit 99;; esac
exec "$REAL_GIT" "$@"''',
}

HARNESS = r'''#!/usr/bin/env bash
# The libraries under `bash -u`, in a scratch fixture. Bash 3.2: no associative arrays, no mapfile, no ${x,,}.
set -u
case $- in *u*) ;; *) echo "NOTSETU"; exit 96;; esac
BIN=$1 FIX=$2 LIBS=$3 SKIPPED=$4 ONLY=$5
REAL_GIT=$(command -v git) || REAL_GIT=
export REAL_GIT
UAK_NETLOG=$FIX/netlog
export UAK_NETLOG
: > "$UAK_NETLOG"
SHIMS=$FIX/shims
if command -v cygpath > /dev/null 2>&1; then SHIMS=$(cygpath -u "$SHIMS"); fi   # Git Bash: a PATH entry is /c/..., not C:/...
PATH="$SHIMS:$PATH"
export PATH
cd "$FIX/root" || exit 97
. "$FIX/globals.sh"
UAK_BIN=$BIN ROOT=$FIX/root TXROOT=$FIX/txroot TX=$FIX/txroot/tx NOW=1000000 CMD=status AGENT=fixture-agent
BACKLOG=$ROOT/.uak/TASKS.md OWNERS=$ROOT/.uak/OWNERS.md ID=''' + TASK + r''' bb_common=
declare -F | sed 's/^declare -f //' | sort > "$FIX/fn.0"
n=0
for lib in $LIBS; do
  n=$((n + 1))
  printf 'SOURCING\t%s\n' "$lib"
  echo "$lib" > "$FIX/progress"
  . "$UAK_BIN/$lib" || printf 'SOURCEFAIL\t%s\n' "$lib"
  declare -F | sed 's/^declare -f //' | sort > "$FIX/fn.1"
  comm -13 "$FIX/fn.0" "$FIX/fn.1" > "$FIX/fns.$n"
  cp "$FIX/fn.1" "$FIX/fn.0"
done
printf 'SOURCED\t%s\n' "$n"
n=0
for lib in $LIBS; do
  n=$((n + 1))
  for fn in $(cat "$FIX/fns.$n"); do
    case " $ONLY " in *" $fn "*|"  ") ;; *) continue;; esac
    case " $SKIPPED " in *" $fn "*) printf 'SKIPPED\t%s\t%s\n' "$lib" "$fn"; continue;; esac
    for variant in empty task; do
      t0=$SECONDS
      printf '%s\t%s\t%s\n' "$lib" "$fn" "$variant" > "$FIX/progress"
      case $variant in
        empty) ( "$fn" "" "" "" "" "" "" "" "" "" ) > "$FIX/out" 2> "$FIX/err" < /dev/null;;
        *) ( "$fn" "''' + TASK + r'''" "" "" "" "" "" "" "" "" ) > "$FIX/out" 2> "$FIX/err" < /dev/null;;
      esac
      if [ -s "$FIX/err" ] && grep -Eq 'unbound variable|bad substitution' "$FIX/err"; then
        msg=$(grep -E 'unbound variable|bad substitution' "$FIX/err" | head -n 1)
        printf 'UNSET\t%s\t%s\t%s\t%s\n' "$lib" "$fn" "$variant" "$msg"
      fi
      [ $((SECONDS - t0)) -lt 2 ] || printf 'SLOW\t%s\t%s\t%s\n' "$lib" "$fn" "$((SECONDS - t0))"
      if [ -s "$UAK_NETLOG" ]; then
        printf 'NETWORK\t%s\t%s\t%s\n' "$lib" "$fn" "$(head -n 1 "$UAK_NETLOG")"
        : > "$UAK_NETLOG"
      fi
    done
    printf 'CALLED\t%s\t%s\n' "$lib" "$fn"
  done
done
printf 'DONE\n'
'''


def source_order(package):
    """(order, loop_libs): the libraries as bin/uak sources them, then every other lib/*.sh the glob finds."""
    bindir = Path(package) / ".uak" / "bin"
    text = (bindir / "uak").read_text(encoding="utf-8")
    head = re.findall(r'^\. "\$UAK_BIN/(lib/(?:net|core)\.sh)"', text, re.M)
    expect(head == ["lib/net.sh", "lib/core.sh"], "bin/uak sources lib/net.sh then lib/core.sh at its top level: %r" % head)
    flat = text.replace("\\\n", " ")
    m = re.search(r"^for uak_lib in (.+?); do$", flat, re.M)
    expect(m is not None, "bin/uak has no `for uak_lib in ...; do` line (the next step of UAK-309 names it)")
    loop = m.group(1).split()
    expect(loop and loop[0] == "uak-coordination", "the loop starts with uak-coordination: %r" % loop[:2])
    order = head + loop
    for lib in order:
        expect((bindir / lib).is_file(), "bin/uak sources %s and it is not there" % lib)
    glob = sorted("lib/" + p.name for p in (bindir / "lib").glob("*.sh"))
    expect(len(glob) >= LIBRARY_FLOOR, "the glob of lib/*.sh finds %d libraries, the floor is %d" % (len(glob), LIBRARY_FLOOR))
    return order + [g for g in glob if g not in order and g not in LAUNCHERS], glob


def uak_globals(package):
    """The column-0 `NAME=value` words bin/uak assigns at its top level, as shell text (the globals every function may read)."""
    token = re.compile(r'[A-Z][A-Z0-9_]*=(?:"[^"]*"|\$\{[^}]*\}|[^\s;"\'$`()#&|<>])*')
    keep = []
    for line in (Path(package) / ".uak" / "bin" / "uak").read_text(encoding="utf-8").splitlines():
        if not re.match(r"[A-Z][A-Z0-9_]*=", line):
            continue
        pos = 0
        while True:
            m = token.match(line, pos)
            if not m:
                break
            word = m.group(0)
            if not re.match(r"(UAK_BIN|LC_ALL|BACKLOG|OWNERS|CMD|ROOT|TX|TXROOT|NOW|ID)=", word):
                keep.append(word)
            pos = m.end()
            while pos < len(line) and line[pos] == " ":
                pos += 1
    return "\n".join(keep) + "\n"


def write_unix(path, text):
    Path(path).write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def build_fixture(fix):
    fix = Path(fix)
    (fix / "shims").mkdir(parents=True)
    for name, body in SHIMS.items():
        write_unix(fix / "shims" / name, "#!/usr/bin/env bash\n" + body + "\n")
        (fix / "shims" / name).chmod(0o755)
    (fix / "root" / ".uak").mkdir(parents=True)
    (fix / "home").mkdir()
    (fix / "tmp").mkdir()
    tx = fix / "txroot" / "tx"
    for sub in ("claims", "tasks", "meta"):
        (tx / sub).mkdir(parents=True)          # an empty claims folder
    write_unix(fix / "root" / ".uak" / "TASKS.md",
               "# TASKS\n\n## %s - One task with no Paths\n\n- **Type:** vertical\n- **Priority:** P2\n- **Estimate:** 10 min\n"
               "- **Depends on:** none\n- **Acceptance:** something checkable\n- **Verify:** true\n" % TASK)
    write_unix(fix / "root" / ".uak" / "OWNERS.md", "# Owners\n\n| Pattern | Owner task |\n|---|---|\n")


def run_libraries(package, bash, scratch, only=(), skipped=None, bin_dir=None):
    """One `bash -u` run. Returns (events, stdout, stderr, rc): events are the tab-separated lines the harness printed."""
    package = Path(package)
    skipped = SKIPPED if skipped is None else skipped
    order, glob = source_order(package)
    fix = Path(scratch) / "fixture"
    build_fixture(fix)
    runtime = "".join("%s='%s'\n" % (k, v[0].replace("{FIX}", fix.as_posix())) for k, v in sorted(RUNTIME_GLOBALS.items()))
    write_unix(fix / "globals.sh", uak_globals(package) + runtime)
    harness = fix / "harness.sh"
    write_unix(harness, HARNESS)
    bin_path = Path(bin_dir) if bin_dir else package / ".uak" / "bin"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_"))}
    env.update({"HOME": (fix / "home").as_posix(), "TMPDIR": (fix / "tmp").as_posix(), "UAK_AGENT": "fixture-agent",
                "UAK_HARNESS": "claude-code", "UAK_MODEL": "fixture", "GIT_CEILING_DIRECTORIES": fix.parent.as_posix()})
    command = [bash, "-u", harness.as_posix(), bin_path.as_posix(), fix.as_posix(), " ".join(order), " ".join(sorted(skipped)),
               " ".join(only)]
    kwargs = {} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                            cwd=str(fix), text=True, encoding="utf-8", errors="replace", **kwargs)
    try:
        out, err = proc.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            proc.kill()
        else:
            os.killpg(proc.pid, signal.SIGKILL)
        out, err = proc.communicate()
        where = (fix / "progress").read_text(encoding="utf-8", errors="replace").strip() if (fix / "progress").exists() else "?"
        raise AssertionError("the run did not end in %d s; it was in: %s (library, function, variant)" % (TIMEOUT, where.replace("\t", " ")))
    events = [line.rstrip("\r").split("\t") for line in out.splitlines() if line.strip()]
    return events, out, err, proc.returncode, fix, bin_path


def first_failures(events, err, rc, fix, bin_path):
    """The failures of one run, as sentences that name library, function and bash's own message."""
    failures = []
    done = any(e[0] == "DONE" for e in events)
    if not done:
        where = (Path(fix) / "progress").read_text(encoding="utf-8", errors="replace").strip().replace("\t", " ") \
            if (Path(fix) / "progress").exists() else "?"
        failures.append("the run stopped before its end (rc=%s) in %s; bash said: %s" % (rc, where, err.strip()[-600:]))
    prefix = bin_path.as_posix() + "/"
    for e in events:
        if e[0] == "SOURCEFAIL":
            failures.append("%s: sourcing it under set -u returned non-zero" % e[1])
        elif e[0] == "UNSET":
            failures.append("%s: %s (%s input): %s" % (e[1], e[2], e[3], e[4].replace(prefix, "").replace(Path(fix).as_posix() + "/", "")))
        elif e[0] == "NETWORK":
            failures.append("%s: %s reached the network or the forge (%s): add it to SKIPPED with why, or stop it reaching out"
                            % (e[1], e[2], e[3]))
    return failures


def launcher_survives_set_u(package, bash, scratch):
    """lib/argv.sh under `bash -u`, as uak-mcp runs it: arguments rebuilt from the environment, then exec of UAK_ARGV0."""
    target = Path(scratch) / "target.sh"
    write_unix(target, '#!/usr/bin/env bash\nprintf "%s\\n" "$#"\nfor a in "$@"; do printf "[%s]\\n" "$a"; done\n')
    script = Path(package) / ".uak" / "bin" / "lib" / "argv.sh"
    base = {k: v for k, v in os.environ.items() if not k.startswith("UAK_")}
    for env_add, want in (({"UAK_ARGC": "2", "UAK_ARG_0": "df[count]", "UAK_ARG_1": "a  b"}, ["2", "[df[count]]", "[a  b]"]),
                          ({}, ["0"])):
        env = dict(base, UAK_ARGV0=target.as_posix(), **env_add)
        r = subprocess.run([bash, "-u", script.as_posix()], capture_output=True, text=True, env=env, timeout=60, stdin=subprocess.DEVNULL)
        got = r.stdout.replace("\r", "").split()
        expect(r.returncode == 0 and "unbound" not in r.stderr and got == [w for w in want if " " not in w] or r.stdout.replace("\r", "").splitlines() == want,
               "lib/argv.sh under bash -u: rc=%d out=%r err=%r" % (r.returncode, r.stdout, r.stderr))


def every_library_survives_set_u(package, bash, verbose=False):
    package = Path(package)
    with tempfile.TemporaryDirectory(prefix="uak-libs-set-u-") as scratch:
        order, glob = source_order(package)
        for name in LAUNCHERS:
            expect(name in glob, "LAUNCHERS names %s and the glob does not find it" % name)
        launcher_survives_set_u(package, bash, scratch)
        events, out, err, rc, fix, bin_path = run_libraries(package, bash, scratch)
        failures = first_failures(events, err, rc, fix, bin_path)
        expect(not failures, "%d failure(s) under bash -u:\n  " % len(failures) + "\n  ".join(failures))
        sourced = [e for e in events if e[0] == "SOURCING"]
        expect([e[1] for e in sourced] == order, "the libraries were sourced in the order of bin/uak: %r" % [e[1] for e in sourced])
        called = [e for e in events if e[0] == "CALLED"]
        skipped = [e for e in events if e[0] == "SKIPPED"]
        expect(len(called) >= FUNCTION_FLOOR, "the run called %d functions, the floor is %d (the harness may have lost the libraries)"
               % (len(called), FUNCTION_FLOOR))
        for name in SKIPPED:
            expect(any(e[2] == name for e in skipped), "SKIPPED names %s and no library defines it any more: remove it" % name)
        every = {e[2] for e in called} | {e[2] for e in skipped}
        defined = len(every)
        if verbose:
            print("sourced %d libraries; %d functions; %d called; %d skipped" % (len(sourced), defined, len(called), len(skipped)))
    return ("%d libraries sourced under bash -u in the order of bin/uak (+ %d launcher run on its own), %d functions called "
            "(empty input and the task ID), %d skipped with why" % (len(sourced), len(LAUNCHERS), len(called), len(skipped)))


def plant(bin_dir, bare=True):
    """Two faults in a copy of bin/: UAK-253's own (mem_for_task reads an unset `out`) and a bare local in another library."""
    memory = Path(bin_dir) / "lib" / "memory.sh"
    text = memory.read_text(encoding="utf-8")
    real = "  local paths= out= shown= sim= line=\n"
    expect(text.count(real) == 1, "mem_for_task still declares `local paths= out= shown= sim= line=` (the plant needs that line)")
    write_unix(memory, text.replace(real, "  local paths= out shown= sim= line=\n" if bare
                                    else "  local paths= shown= sim= line=\n"))
    claim = Path(bin_dir) / "lib" / "claim.sh"
    text = claim.read_text(encoding="utf-8")
    real = "short7() { printf '%.7s' \"$1\"; }\n"
    expect(text.count(real) == 1, "claim.sh still has the one-line short7 (the plant needs that line)")
    write_unix(claim, text.replace(real, ("short7() { local planted_x; printf '%.7s' \"$1$planted_x\"; }\n" if bare
                                    else "short7() { printf '%.7s' \"$1$planted_x\"; }\n")))


def bare_local_is_unset(bash):
    """True when this bash raises under -u on a read of a `local x` that has no value. Bash 3.2 (macOS /bin/bash) does not: there a
    bare local is set to the empty string (macOS CI, run 47678745229: `local x; echo "[${x-d}]"` printed `[]`)."""
    r = subprocess.run([bash, "-u", "-c", 'f() { local x; echo "[$x]"; }; f'], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=60)
    return r.returncode != 0 and "unbound variable" in r.stderr


def probe_unset_local(bash):
    """What this bash does with a bare `local x` read under -u, as text (for a failure message: the CI log of another system)."""
    shapes = (("bare local, read", 'f() { local x; echo "[$x]"; }; f'),
              ("bare local, read in subshell", 'f() { local x; echo "[$x]"; }; ( f )'),
              ("bare local, ${x-d}", 'f() { local x; echo "[${x-d}]"; }; f'),
              ("never declared, read", 'echo "[$nope]"'))
    out = []
    for label, code in shapes:
        r = subprocess.run([bash, "-u", "-c", code], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        out.append("%s: rc=%d out=%r err=%r" % (label, r.returncode, r.stdout.strip(), r.stderr.strip()))
    v = subprocess.run([bash, "--version"], capture_output=True, text=True, timeout=60).stdout.splitlines()[:1]
    return "bash %s (%s); " % (bash, v[0] if v else "?") + "; ".join(out)


def the_test_sees_a_planted_unset_local(package, bash, verbose=False):
    package = Path(package)
    with tempfile.TemporaryDirectory(prefix="uak-libs-set-u-plant-") as scratch:
        copy = Path(scratch) / "kit"
        shutil.copytree(str(package / ".uak"), str(copy / ".uak"),
                        ignore=shutil.ignore_patterns("__pycache__", "tests", "fonts", "*.pyc", "*.html"))
        bare = bare_local_is_unset(bash)
        plant(copy / ".uak" / "bin", bare)
        events, out, err, rc, fix, bin_path = run_libraries(copy, bash, Path(scratch) / "run", only=["mem_for_task", "short7", "say"])
        failures = first_failures(events, err, rc, fix, bin_path)
        mem = [f for f in failures if f.startswith("lib/memory.sh: mem_for_task") and "out: unbound variable" in f]
        other = [f for f in failures if f.startswith("lib/claim.sh: short7") and "planted_x: unbound variable" in f]
        seen = "; the run saw: rc=%s events=%r stderr=%r; probe: %s" % (
            rc, [e for e in events if e[0] in ("UNSET", "CALLED", "DONE")][:12], err.strip()[-400:], probe_unset_local(bash))
        expect(mem, "UAK-253's case (mem_for_task reads an unset `out`) is a failure naming file, function and message: %r%s" % (failures, seen))
        expect(other, "a bare `local planted_x` read in claim.sh is a failure naming file, function and message: %r%s" % (failures, seen))
        expect(len(mem) + len(other) == len(failures), "nothing else fails: %r" % failures)
        # The same copy without the faults is clean for the same three functions: the failure is the plant's.
        clean = Path(scratch) / "clean"
        shutil.copytree(str(package / ".uak"), str(clean / ".uak"),
                        ignore=shutil.ignore_patterns("__pycache__", "tests", "fonts", "*.pyc", "*.html"))
        events, out, err, rc, fix, bin_path = run_libraries(clean, bash, Path(scratch) / "run2", only=["mem_for_task", "short7", "say"])
        expect(not first_failures(events, err, rc, fix, bin_path), "the unplanted copy is clean")
    if bare:
        return "UAK-253's mem_for_task and a bare local in claim.sh are each one failure (file, function, bash's message); the unplanted copy is clean"
    return ("SKIP of the bare-local shape on this bash (%s): a bare `local x` is the empty string here, so -u cannot see it (the lint "
            "check_bare_local still does). Run instead with the declaration left out (the name never declared): mem_for_task and "
            "claim.sh short7 are each one failure naming file, function and message; the unplanted copy is clean" % probe_unset_local(bash)[:120])


TESTS = [every_library_survives_set_u, the_test_sees_a_planted_unset_local]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    bash = resolve_binary("bash")
    results = []
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        started = time.monotonic()
        try:
            note = test(args.package.resolve(), bash, args.verbose)
            results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
        except Exception as exc:  # noqa: BLE001
            results.append((test.__name__, False, "%s: %s" % (type(exc).__name__, str(exc)[:3500])))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("LIBRARIES_SET_U_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
