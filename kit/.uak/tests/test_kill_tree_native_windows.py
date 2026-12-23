#!/usr/bin/env python3
"""UAK-490: what start_kill_tree (kit/.uak/bin/hook) does to a process that stands for a native Windows program (git) on
Git Bash. The step's own Bash of the CI was ended by signal 9 (exit 2304) or 15 (exit 3840) four times in the session-start
tests, and no `kill` of the kit named it. The first case decides whether this is how: when such a process takes a fatal
signal, the MSYS runtime (exit_process_tree in exit_process.h) walks the Windows process table by parent PID, without
comparing creation times, and signals every MSYS group leader it meets, also one whose real parent ended long ago and whose
PID Windows has given to the git being killed or to a child of it.
Every process these cases end is one they created: before the kill the first case computes the same walk and refuses to go
on when it reaches a process that is not its own. Lines that begin with MEASURED are the evidence a hand-in quotes."""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from test_hack import expect
from test_hook_session_start_clones import windows_process_table
from test_hook_session_start_speed import alive, hook_functions, run_cases

ORPHANS = 48
MAX_CHILDREN, MAX_SECONDS = 5000, 120
KILL_PARTS = ("start_pid_ok", "start_windows", "start_children", "start_tree", "start_more", "start_native_winpid",
              "start_kill_tree")


def not_here(case, why):
    print("SKIP %s (%s)" % (case, why), flush=True)
    return "SKIP: " + why


def wait_for(path, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
        time.sleep(0.1)
    return None


def signals_since(mark):
    """(position, [(signal, pid)]) of what every Bash of this file signalled after MARK, from KILL_GUARD's log."""
    text = Path(os.environ["UAK_KILL_GUARD_LOG"]).read_text(encoding="utf-8", errors="replace")
    return len(text), [(m.group(1), int(m.group(2))) for m in re.finditer(r"^SENT kill -([A-Z]+) (\d+) ", text[mark:], re.M)]


class Held:
    """A process of this test held by a handle, so that its PID cannot come to name another process."""

    def __init__(self, pid):
        import ctypes
        from ctypes import wintypes
        self.k32 = ctypes.windll.kernel32
        self.k32.OpenProcess.restype = wintypes.HANDLE
        for fn, extra in (("GetExitCodeProcess", ctypes.c_void_p), ("TerminateProcess", wintypes.UINT)):
            getattr(self.k32, fn).argtypes = [wintypes.HANDLE, extra]
        self.k32.CloseHandle.argtypes = [wintypes.HANDLE]
        self.pid = pid
        self.handle = self.k32.OpenProcess(0x1000 | 0x0001, False, pid)   # query, terminate
        expect(self.handle, "the test's own process %d can be opened" % pid)

    def code(self):
        """None while it runs, else its exit code."""
        import ctypes
        code = ctypes.c_ulong()
        expect(self.k32.GetExitCodeProcess(self.handle, ctypes.byref(code)), "the exit code of %d" % self.pid)
        return None if code.value == 259 else code.value

    def end(self):
        if self.code() is None:
            self.k32.TerminateProcess(self.handle, 1)
        self.k32.CloseHandle(self.handle)


# A native launcher: it starts one Bash and ends at once. The Bash runs builtins only and waits for the end of the pipe it
# reads, whose other end this test holds (400 s at most).
LAUNCHER = ("import subprocess, sys; p = subprocess.Popen(sys.argv[1:], stdin=sys.stdin, stdout=subprocess.DEVNULL, "
            "stderr=subprocess.DEVNULL); print(p.pid)")
ORPHAN = 'echo "$$" > "$1.tmp"; read -r w < "/proc/$$/winpid"; echo "$$ $w" > "$1"; read -r -t 400 x'

# The native program under the Bash job: it starts suspended children until one has a PID of the list, lets that one run and
# says so. Every other child is ended before it ran an instruction.
SEEKER = r"""
import ctypes, os, subprocess, sys, time
d, most, seconds = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
wanted = set(int(x) for x in open(os.path.join(d, "dead-parents")).read().split())
ntdll = ctypes.windll.ntdll
ntdll.NtResumeProcess.argtypes = [ctypes.c_void_p]
ping = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "ping.exe")
def say(name, text):
    with open(os.path.join(d, name + ".tmp"), "w") as f:
        f.write(text)
    os.replace(os.path.join(d, name + ".tmp"), os.path.join(d, name))
began, n, kept = time.monotonic(), 0, None
while n < most and time.monotonic() - began < seconds:
    n += 1
    p = subprocess.Popen([ping, "-n", "300", "127.0.0.1"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=0x4 | 0x8)   # suspended, no console
    if p.pid in wanted:
        kept = p
        ntdll.NtResumeProcess(int(p._handle))
        break
    p.terminate()
    p.wait()
say("found", "%d %d %d %.1f" % (kept.pid if kept else 0, os.getpid(), n, time.monotonic() - began))
end = time.monotonic() + 200
while kept and time.monotonic() < end and not os.path.exists(os.path.join(d, "stop")):
    time.sleep(0.1)
if kept:
    kept.terminate()
"""

# What the runner says of each process under the job: the evidence for telling a native program from an MSYS one.
SHOW = r"""
for p in $(start_tree "$1"); do
  e=; w=; { read -r e < "/proc/$p/exename"; read -r w < "/proc/$p/winpid"; } 2>/dev/null
  echo "MEASURED listed pid=$p winpid=$w exename=$e"
done
"""


def walk_by_parent(table, start):
    """The PIDs the runtime's walk reaches from START: every process whose parent PID is in the list, at any depth."""
    reached = {start}
    while True:
        more = {p for p, (parent, _) in table.items() if parent in reached and p not in reached}
        if not more:
            return reached
        reached |= more


def script_of(r, name, parts, body):
    path = Path(r.scratch) / name
    path.write_text(hook_functions(r, r.package, *parts) + "\n" + body, encoding="utf-8", newline="\n")
    return path.as_posix()


def an_orphan_shell_with_a_reused_parent_pid_survives_the_kill(r):
    if os.name != "nt":
        return not_here("an_orphan_shell_with_a_reused_parent_pid_survives_the_kill",
                        "only Windows has processes whose parent PID can name a later process, and an MSYS runtime")
    d = Path(r.scratch) / "orphans"
    d.mkdir()
    bash = Path(r.bash).parent.parent / "usr" / "bin" / "bash.exe"
    expect(bash.is_file(), "the MSYS Bash itself, not its native wrapper: %s" % bash)
    env = {k: v for k, v in r.env.items() if k != "BASH_ENV"}
    before = windows_process_table()
    foreign_parents = {parent for parent, _ in before.values()}
    read_end, write_end = os.pipe()
    held, orphans = [], {}
    try:
        for n in range(ORPHANS):
            mark = d / ("orphan-%d" % n)
            launcher = subprocess.Popen([sys.executable, "-S", "-E", "-c", LAUNCHER, str(bash), "--noprofile", "--norc", "-c",
                                         ORPHAN, "_", mark.as_posix()], stdin=read_end, stdout=subprocess.PIPE,
                                        text=True, env=env)
            win = int(launcher.communicate(timeout=60)[0])
            dead = launcher.pid
            held.append(Held(win))
            said = wait_for(mark, 30)
            expect(said and int(said.split()[1]) == win, "orphan %d runs as Windows PID %d: %r" % (n, win, said))
            if dead not in foreign_parents:
                orphans[dead] = (held[-1], int(said.split()[0]))
            del launcher   # its handle kept the PID from being given again
        os.close(read_end)
        read_end = None
        table = windows_process_table()
        orphans = {dead: o for dead, o in orphans.items() if dead not in table and table.get(o[0].pid, (0,))[0] == dead}
        expect(len(orphans) >= 40, "at least 40 Bashes whose launcher is gone: %d" % len(orphans))
        (d / "dead-parents").write_text(" ".join(map(str, orphans)), encoding="utf-8")
        (d / "seeker.py").write_text(SEEKER, encoding="utf-8")
        (d / "job.sh").write_text('"$1" -S -E "$2/seeker.py" "$2" %d %d\necho "seeker ended $?" > "$2/ended"\n'
                                  % (MAX_CHILDREN, MAX_SECONDS), encoding="utf-8", newline="\n")
        job = int(r.run([r.bash, "-c", 'bash "$2/job.sh" "$1" "$2" < /dev/null > "$2/job.log" 2>&1 & echo $!', "_",
                         Path(sys.executable).as_posix(), d.as_posix()]).stdout.split()[0])
        found = wait_for(d / "found", MAX_SECONDS + 60)
        expect(found, "not forced: the seeker said nothing: %r" % (d / "job.log").read_text(errors="replace")[-400:])
        child, seeker, tried, took = found.split()
        child, seeker = int(child), int(seeker)
        expect(child, "not forced: none of %s children in %s s got one of %d dead PIDs" % (tried, took, len(orphans)))
        orphan, msys = orphans[child]
        held += [Held(seeker), Held(child)]
        table = windows_process_table()
        expect(table[orphan.pid][0] == child and table[child][0] == seeker,
               "not forced: the table does not show orphan %d < child %d < seeker %d" % (orphan.pid, child, seeker))
        # A program without a console gets a conhost.exe of its own from Windows: born after this test began, it is ours too.
        reached = {p for p in walk_by_parent(table, seeker) if p in before or table[p][1].lower() != "conhost.exe"}
        expect(reached == {seeker, child, orphan.pid}, "not forced: the walk would reach a process this test did not start: %r"
               % {p: table.get(p) for p in reached - {seeker, child, orphan.pid}})
        print("MEASURED forced: orphan Bash winpid=%d pid=%d has the parent PID %d, now a child of the native program %d (job "
              "%d); %s children in %s s" % (orphan.pid, msys, child, seeker, job, tried, took), flush=True)
        mark, _ = signals_since(0)
        out = r.run([r.bash, script_of(r, "kill-job.sh", KILL_PARTS, SHOW + 'start_kill_tree "$1"\necho "MEASURED kill took ${SECONDS} s"\n'),
                     str(job)], allowed=None)
        print(out.stdout.strip(), flush=True)
        end = time.monotonic() + 12
        while time.monotonic() < end and orphan.code() is None:
            time.sleep(0.2)
        _, sent = signals_since(mark)
        others = [o.pid for o, _ in orphans.values() if o is not orphan and o.code() is not None]
        print("MEASURED after the kill: orphan exit code %s; seeker %s; its child %s; other orphans ended %r; signals sent %r"
              % (orphan.code(), held[-2].code(), held[-1].code(), others, sent), flush=True)
        expect(msys not in [p for _, p in sent], "no kill of the kit names the orphan: %r" % sent)
        expect(orphan.code() is None, "the orphan Bash that nobody signalled ended with exit code %s (2304 is signal 9, 3840 "
               "signal 15) with the tree of a job it is not part of" % orphan.code())
        expect(not others, "the other orphans live: %r" % others)
        expect(held[-2].code() is not None, "the native program of the job is gone")
    finally:
        (d / "stop").write_text("")
        os.close(write_end)
        if read_end is not None:
            os.close(read_end)
        end = time.monotonic() + 15
        while time.monotonic() < end and any(h.code() is None for h in held):
            time.sleep(0.2)
        for h in held:
            h.end()
    return "%s children until the PID came again; the orphan lives" % tried


# A job as the hook has them: a Bash with a git that waits for its input, and a sleep that holds that input.
HUNG_GIT = 'echo "$$" > "$1/job"; sleep 300 | git hash-object --stdin'


def a_native_git_past_its_limit_is_gone(r):
    d = Path(r.scratch) / "hung-git"
    d.mkdir()
    parts = KILL_PARTS + ("start_limit_value", "start_limited")
    body = r"""
d=$1
eval "$(declare -f start_kill_tree | sed '1s/start_kill_tree/the_kill/')"
start_kill_tree() {
  local p= w= e=
  for p in $(start_tree "$1"); do
    w=0; e=-; { read -r w < "/proc/$p/winpid"; read -r e < "/proc/$p/exename"; } 2>/dev/null
    echo "$p $w $e" >> "$d/listed"
  done
  the_kill "$1"
}
UAK_START_LIMIT=4 start_limited bash -c '""" + HUNG_GIT + r"""' _ "$d"
echo "status=$? seconds=$SECONDS"
"""
    out = r.run([r.bash, script_of(r, "hung-git.sh", parts, body), d.as_posix()], cwd=r.scratch, allowed=None)
    expect((d / "listed").exists(), "the job passed its limit and was listed: %r %r" % (out.stdout, out.stderr[-400:]))
    listed = [l.split(None, 2) for l in (d / "listed").read_text().splitlines()]
    print("MEASURED job at its limit: %r; %s" % (listed, out.stdout.strip()), flush=True)
    expect(len(listed) >= 3, "the Bash, the sleep and the git were running: %r" % listed)
    end = time.monotonic() + 5
    while time.monotonic() < end and any(alive(r, r.scratch, int(p)) for p, _, _ in listed):
        time.sleep(0.3)
    left = [p for p, _, _ in listed if alive(r, r.scratch, int(p))]
    expect(not left, "past its limit the whole job is gone, still there: %r of %r" % (left, listed))
    if os.name == "nt":
        table = windows_process_table()
        native = [int(w) for _, w, e in listed if e.endswith("/git") or e.endswith("/git.exe")]
        expect(native, "the git is a process of its own: %r" % listed)
        expect(not [w for w in native if table.get(w, (0, ""))[1].lower() == "git.exe"], "git.exe itself is gone: %r" % native)
    m = re.search(r"status=(\d+) seconds=(\d+)", out.stdout)
    expect(m and m.group(1) == "1", "start_limited says it had to kill: %r" % out.stdout)
    expect(int(m.group(2)) <= 4 + 12, "the kill is bounded: %s s" % m.group(2))
    return "bash, sleep and git gone, %s s for a 4 s limit" % m.group(2)


def native_named_msys(root):
    """The programs of Git Bash's usr/bin that do not load the MSYS runtime (native though they live there)."""
    return [p.name for p in sorted((root / "usr" / "bin").glob("*.exe")) if b"msys-2.0.dll" not in p.read_bytes()]


# Git Bash imitated where there is none: OSTYPE, a /proc of files and a taskkill that ends the process the file names. The
# job's six sleeps stand for an MSYS sleep, a native program, one whose exename cannot be read, one whose winpid is not a
# number, one that taskkill cannot end and a Bash that becomes a git just after its STOP (start_more runs then).
IMITATED = r"""
d=$1
OSTYPE=msys
taskkill() {
  echo "$*" >> "$d/taskkill"
  local a= w=
  for a in "$@"; do w=$a; done
  [ "$w" = 9005 ] || builtin kill -KILL "$(cat "$d/of.$w")"
}
bash -c 'for n in 1 2 3 4 5 6; do sleep 300 & echo $! >> "$1/kids.tmp"; done; mv "$1/kids.tmp" "$1/kids"; wait' _ "$d" < /dev/null > /dev/null 2>&1 &
job=$!
while [ ! -f "$d/kids" ]; do sleep 0.05; done
n=9000
for p in $job $(cat "$d/kids"); do
  mkdir -p "$d/proc/$p"; echo "$n" > "$d/proc/$p/winpid"; echo "$p" > "$d/of.$n"
  case "$n" in 9000) e=/usr/bin/bash;; 9001) e=/usr/bin/sleep;; 9006) e=/usr/bin/bash; late=$p;; *) e=/ucrt64/bin/git;; esac
  [ "$n" = 9003 ] || echo "$e" > "$d/proc/$p/exename"
  [ "$n" != 9004 ] || echo "90x4" > "$d/proc/$p/winpid"
  echo "$p" >> "$d/order"; n=$((n + 1))
done
eval "$(declare -f start_more | sed '1s/start_more/listed_more/')"
start_more() { echo /ucrt64/bin/git > "$d/proc/$late/exename"; listed_more "$@"; }
start_kill_tree "$job"
echo "seconds=$SECONDS"
"""

REAL = r"""
d=$1
taskkill() { echo "$*" >> "$d/taskkill"; command taskkill "$@"; }
bash -c '""" + HUNG_GIT + r"""' _ "$d" < /dev/null > /dev/null 2>&1 &
job=$!
n=0
while [ "$n" -lt 100 ]; do
  : > "$d/listed"; seen=
  for p in $(start_tree "$job"); do
    e=; w=; { read -r e < "/proc/$p/exename"; read -r w < "/proc/$p/winpid"; } 2>/dev/null
    echo "$p $w $e" >> "$d/listed"
    case "$e" in */git|*/git.exe) seen=1;; esac
  done
  [ -z "$seen" ] || break
  sleep 0.1; n=$((n + 1))
done
start_kill_tree "$job"
echo "seconds=$SECONDS"
"""


def a_native_process_gets_no_msys_signal(r):
    d = Path(r.scratch) / "native"
    d.mkdir()
    mark, _ = signals_since(0)
    calls = lambda: (d / "taskkill").read_text().splitlines() if (d / "taskkill").exists() else []
    if os.name == "nt":
        root = Path(r.bash).parent.parent
        print("MEASURED native programs in usr/bin: %r" % native_named_msys(root), flush=True)
        out = r.run([r.bash, script_of(r, "native-real.sh", KILL_PARTS, REAL), d.as_posix()], cwd=r.scratch, allowed=None)
        listed = [l.split(None, 2) for l in (d / "listed").read_text().splitlines()]
        print("MEASURED native case: %r; taskkill %r; %s" % (listed, calls(), out.stdout.strip()), flush=True)
        native = [(int(p), w) for p, w, e in listed if e.endswith("/git") or e.endswith("/git.exe")]
        msys = [int(p) for p, _, e in listed if e.startswith("/usr/bin/")]
        expect(len(native) == 1 and len(msys) >= 2, "one git and the MSYS processes around it: %r" % listed)
        _, sent = signals_since(mark)
        expect(not [s for s in sent if s[1] == native[0][0]], "no signal to the MSYS process of the native git: %r" % sent)
        expect(calls() == ["/F /PID " + native[0][1]], "taskkill ends that one Windows process, not a tree: %r" % calls())
        for sig in ("STOP", "TERM", "CONT"):
            expect({p for s, p in sent if s == sig} >= set(msys), "the MSYS processes get %s as before: %r" % (sig, sent))
        expect(not alive(r, r.scratch, native[0][0]), "the MSYS process of the git ended by itself")
        return "git ended by its Windows PID %s; %d signals, none to it" % (native[0][1], len(sent))
    pids = []
    try:
        out = r.run([r.bash, imitated(r, "native-imitated.sh", IMITATED), d.as_posix()], cwd=r.scratch, allowed=None)
        pids = [int(x) for x in (d / "order").read_text().split()]
        job, sleeper, git, unreadable, garbled, stubborn, late = pids
        _, sent = signals_since(mark)
        hit = [s for s in sent if s[1] in (git, unreadable, garbled, stubborn)]
        expect(not hit, "a process that stands for a native program got a signal: %r" % hit)
        expect([s for s, p in sent if p == late] == ["STOP", "CONT"], "a Bash that became a git after its STOP gets the CONT that "
               "undoes it and nothing fatal: %r" % sent)
        sent = [s for s in sent if s[1] != late]
        expect(calls() == ["/F /PID 9002", "/F /PID 9003", "/F /PID 9005", "/F /PID 9006"],
               "taskkill once for each native process with a readable PID, never a tree: %r" % calls())
        for sig in ("STOP", "TERM", "CONT"):
            expect([p for s, p in sent if s == sig] == [job, sleeper], "the MSYS processes get %s as before: %r" % (sig, sent))
        expect([alive(r, r.scratch, p) for p in pids] == [False, False, False, False, True, True, False],
               "the job, the sleep and three native programs are gone, the two nobody could end stay: %r" % pids)
        took = int(re.search(r"seconds=(\d+)", out.stdout).group(1))
        expect(took <= 6, "a native process that does not end holds the hook 2 s at most: %d s in all" % took)
    finally:
        for p in pids:
            r.run([r.bash, "-c", 'kill -KILL "$1" 2>/dev/null; true', "_", str(p)], cwd=r.scratch, allowed=None)
    return "imitated Git Bash: %d signals to the MSYS processes, taskkill for the rest" % len(sent)


def imitated(r, name, body, *more):
    """A harness with the hook's functions reading $d/proc instead of /proc."""
    path = Path(r.scratch) / name
    path.write_text(hook_functions(r, r.package, *KILL_PARTS, *more).replace('"/proc/', '"$d/proc/') + "\n" + body, encoding="utf-8")
    return path.as_posix()


# A native job that cannot be named (no /proc entry) nor ended: nothing may wait for it.
NOBODY = r"""
d=$1
OSTYPE=msys
taskkill() { echo "$*" >> "$d/taskkill"; }
UAK_START_LIMIT=1 start_limited bash -c 'echo "$$" > "$1/pid"; exec sleep 25' _ "$d"
echo "status=$? seconds=$SECONDS"
"""


def a_native_job_nobody_can_end_does_not_hold_the_hook(r):
    if os.name == "nt":
        return not_here("a_native_job_nobody_can_end_does_not_hold_the_hook", "forced with an imitated /proc on Linux and macOS")
    d = Path(r.scratch) / "nobody"
    d.mkdir()
    out = r.run([r.bash, imitated(r, "nobody.sh", NOBODY, "start_limit_value", "start_limited"), d.as_posix()], cwd=r.scratch,
                allowed=None)
    pid = int((d / "pid").read_text())
    try:
        m = re.search(r"status=(\d+) seconds=(\d+)", out.stdout)
        expect(m and m.group(1) == "1" and int(m.group(2)) <= 10, "start_limited goes on without it: %r" % out.stdout)
        expect(alive(r, r.scratch, pid) and not (d / "taskkill").exists(), "no Windows PID, so nothing was ended")
    finally:
        r.run([r.bash, "-c", 'kill -KILL "$1" 2>/dev/null; true', "_", str(pid)], cwd=r.scratch, allowed=None)
    # The version check has the same `wait` over its git.
    took, out, _ = ask(r, d / "ask", "90x4", 25)
    try:
        expect("asked=" in out.stdout and took <= 10, "kit_latest_ask goes on without a git it cannot end: %.1f s" % took)
        expect(not (d / "ask" / "taskkill").exists(), "a PID that is not digits is not given to taskkill")
    finally:
        r.run([r.bash, "-c", 'kill -KILL "$1" 2>/dev/null; true', "_", (d / "ask" / "pid").read_text().strip()], cwd=r.scratch,
              allowed=None)
    return "given up after %s s, the version check after %.1f s" % (m.group(2), took)


# kit_latest_ask (lib/status.sh) ends its own `git ls-remote` after 20 s, which `sleep` here makes pass at once. ASKED is what
# stands for the ls-remote.
ASK = r"""
d=$1
sleep() { SECONDS=$((SECONDS + 5)); command sleep 0.1; }
taskkill() { echo "$*" >> "$d/taskkill"; END; }
git() { ASKED; }
kit_latest_ask "$d/cache" "$d/lock" "$d" "$d/none" "" 1 < /dev/null
echo "asked=$?"
"""


def ask(r, d, winpid, seconds):
    """(seconds it took, its output, the signals sent) of kit_latest_ask past its 20 s, over a git that hangs for SECONDS: a
    real one on Windows, elsewhere a sleep that writes a /proc entry of its own with WINPID."""
    d.mkdir()
    text = (Path(r.package) / ".uak/bin/lib/status.sh").read_text(encoding="utf-8")
    text = re.search(r"^kit_latest_ask\(\) \{.*?^\}$", text, re.S | re.M).group(0)
    if os.name == "nt":
        body = ASK.replace("END", 'command taskkill "$@"').replace(
            "ASKED", 'echo x > "$d/pid"; command sleep %d | command git hash-object --stdin' % seconds)
    else:
        text = text.replace('"/proc/', '"$d/proc/')
        body = "OSTYPE=msys\n" + ASK.replace("END", 'builtin kill -KILL "$(cat "$d/pid")"').replace("ASKED", (
            """exec bash -c 'mkdir -p "$1/proc/$$"; echo /ucrt64/bin/git > "$1/proc/$$/exename"; """
            """echo %s > "$1/proc/$$/winpid"; echo "$$" > "$1/pid"; exec sleep %d' _ "$d" """) % (winpid, seconds))
    script = d / "ask.sh"
    script.write_text(text + "\n" + body, encoding="utf-8", newline="\n")
    mark, _ = signals_since(0)
    began = time.monotonic()
    out = r.run([r.bash, script.as_posix(), d.as_posix()], cwd=r.scratch, allowed=None)
    return time.monotonic() - began, out, signals_since(mark)[1]


def the_version_check_ends_its_git_the_same_way(r):
    d = Path(r.scratch) / "ask"
    real = os.name == "nt"
    _, out, sent = ask(r, d, "9100", 300)
    calls = (d / "taskkill").read_text().splitlines() if (d / "taskkill").exists() else []
    print("MEASURED version check: taskkill %r; signals %r; %s" % (calls, sent, out.stdout.strip()), flush=True)
    expect("asked=" in out.stdout and (d / "pid").exists(), "the ask ran and returned: %r %r" % (out.stdout, out.stderr[-300:]))
    expect(len(calls) == 1 and re.fullmatch(r"/F /PID \d+", calls[0]), "taskkill ends the one native git, not a tree: %r" % calls)
    if real:
        table = windows_process_table()
        expect(table.get(int(calls[0].split()[-1]), (0, ""))[1].lower() != "git.exe", "that git.exe is gone")
        expect(len({p for _, p in sent}) == 2, "the Bash and the sleep get the signals, the git none: %r" % sent)
    else:
        expect(not sent, "the git gets no signal: %r" % sent)
        expect(not alive(r, r.scratch, int((d / "pid").read_text())), "the git is gone")
    expect(not (d / "cache").exists(), "a stopped ask writes no answer")
    return "one taskkill, %d signals to the others" % len(sent)


POSIX = r"""
bash -c "$2"'sleep 300 & echo "$$ $!" > "$1.tmp"; mv "$1.tmp" "$1"; wait' _ "$1" < /dev/null > /dev/null 2>&1 &
job=$!
while [ ! -f "$1" ]; do sleep 0.05; done
start_kill_tree "$job"
"""


def posix_signals_are_the_same(r):
    if os.name == "nt":
        return not_here("posix_signals_are_the_same", "the order of Linux and macOS; Git Bash has its own")
    script = script_of(r, "posix.sh", KILL_PARTS, "taskkill() { echo \"$*\" > \"${0%/*}/taskkill-called\"; }\n" + POSIX)
    for name, trap, signals in (("plain", "", ("TERM",)), ("deaf", "trap '' TERM; ", ("TERM", "KILL"))):
        mark, _ = signals_since(0)
        pids = Path(r.scratch) / ("posix-" + name)
        r.run([r.bash, script, pids.as_posix(), trap], cwd=r.scratch, allowed=None)
        tree = [int(x) for x in pids.read_text().split()]
        _, sent = signals_since(mark)
        expect(sent == [(s, p) for s in signals for p in tree], "the %s job %r got %r" % (name, tree, sent))
        expect(not any(alive(r, r.scratch, p) for p in tree), "the %s job is gone" % name)
    expect(not (Path(r.scratch) / "taskkill-called").exists(), "taskkill is not for this system")
    return "TERM parents first, KILL only to who is left, no STOP, no CONT"


TESTS = [an_orphan_shell_with_a_reused_parent_pid_survives_the_kill, a_native_git_past_its_limit_is_gone,
         a_native_process_gets_no_msys_signal, a_native_job_nobody_can_end_does_not_hold_the_hook,
         the_version_check_ends_its_git_the_same_way, posix_signals_are_the_same]


def main():
    return run_cases(TESTS, "KILL_TREE_NATIVE_WINDOWS", "uak-kill-native-")


if __name__ == "__main__":
    raise SystemExit(main())
