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
              "start_native_tree", "start_kill_tree")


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
        self.k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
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
            self.k32.WaitForSingleObject(self.handle, 5000)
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
        expect(held[-1].code() is not None, "its real child, which has the PID the orphan names as its parent, is gone too")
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


# A push that hangs in the remote's hook, as a job of the hook has it.
PUSH = r"""
d=$1
cd "$d/work" || exit 1
bash -c 'git push -q "$1/remote.git" HEAD:refs/heads/late' _ "$d" < /dev/null > "$d/push.log" 2>&1 &
job=$!
n=0
while [ ! -f "$d/in-hook" ] && [ "$n" -lt 300 ]; do sleep 0.1; n=$((n + 1)); done
for p in $(start_tree "$job"); do
  e=; w=; { read -r e < "/proc/$p/exename"; read -r w < "/proc/$p/winpid"; } 2>/dev/null
  echo "$p $w $e" >> "$d/listed"
done
echo listed > "$d/ready"
while [ ! -f "$d/go" ]; do sleep 0.1; done
start_kill_tree "$job"
echo "seconds=$SECONDS"
"""


def a_native_child_of_the_git_is_gone_too(r):
    if os.name != "nt":
        return not_here("a_native_child_of_the_git_is_gone_too", "a real push and the real PowerShell; what Linux can force is in "
                        "only_powershell_ends_what_is_below_the_git")
    d = Path(r.scratch) / "family"
    d.mkdir()
    work, remote, gate = d / "work", d / "remote.git", d / "gate"
    r.g(r.scratch, "init", "-q", "--bare", remote.as_posix())
    r.g(r.scratch, "init", "-q", work.as_posix())
    r.g(work, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "late")
    gate.write_text("closed\n")
    hook = remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho in > '%s'\nwhile [ -f '%s' ]; do sleep 0.2; done\nexit 0\n"
                    % ((d / "in-hook").as_posix(), gate.as_posix()), encoding="utf-8", newline="\n")
    script = script_of(r, "push.sh", KILL_PARTS, PUSH)
    env = dict(r.env)
    killer = subprocess.Popen([r.bash, script, d.as_posix()], cwd=r.scratch, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, text=True)
    try:
        expect(wait_for(d / "ready", 60) and (d / "in-hook").exists(), "the push reached the remote's hook")
        listed = [l.split(None, 2) for l in (d / "listed").read_text().splitlines()]
        gits = [int(w) for _, w, e in listed if e.endswith("/git") or e.endswith("/git.exe")]
        expect(len(gits) == 1, "one git under the job: %r" % listed)
        table = windows_process_table()
        below = {p: table[p] for p in walk_by_parent(table, gits[0]) if p in table}
        print("MEASURED under the push: listed %r; by Windows parent %r" % (listed, below), flush=True)
        expect([p for p, (_, n) in below.items() if p != gits[0] and n.lower().startswith("git")],
               "the push has a native git below it: %r" % below)
        (d / "go").write_text("")
        said = killer.communicate(timeout=90)[0].strip()
        table = windows_process_table()
        left = {p: n for p, n in below.items() if table.get(p) == n}
        print("MEASURED push killed: %s; left %r" % (said, left), flush=True)
        gate.unlink()
        time.sleep(6)
        landed = r.run([r.git, "--git-dir", remote.as_posix(), "rev-parse", "-q", "--verify", "refs/heads/late"], cwd=r.scratch,
                       allowed=None).stdout.strip()
        print("MEASURED 6 s after the gate opened: refs/heads/late = %r" % landed, flush=True)
        expect(not left, "nothing the push started lives: %r" % left)
        expect(not landed, "the push of a killed job does not land later: %r" % landed)
    finally:
        (d / "go").write_text("")
        if gate.exists():
            gate.unlink()
        if killer.poll() is None:
            killer.communicate(timeout=60)
    return "%d processes under the push, all gone; %s" % (len(below), said)


# The real PowerShell, with lines of this test put before the kit's: a function comes before the cmdlet of its name. What it
# says it ended is copied to $d/ended. With $d/before the pause comes before PowerShell starts.
WRAP = r"""
powershell() {
  local a=("$@") i=0
  if [ -f "$d/before" ]; then
    : > "$d/listed"
    while [ ! -f "$d/reused" ] && [ "$i" -lt 100 ]; do command sleep 0.05; i=$((i + 1)); done
  fi
  a[$(($# - 1))]="$(cat "$d/prefix")"$'\n'"${a[$(($# - 1))]}"
  command powershell "${a[@]}" | tee -a "$d/ended"
}
taskkill() { echo "$*" >> "$d/taskkill"; command taskkill "$@"; }
"""
# The first listing is handed on only when the test has given a PID of it to another process.
PAUSE = r"""
function Get-CimInstance {
  $rows = @(CimCmdlets\Get-CimInstance @args)
  if (-not (Test-Path ($env:KILL_TEST_DIR + '/listed'))) {
    [IO.File]::WriteAllText($env:KILL_TEST_DIR + '/listed', 'x')
    for ($w = 0; $w -lt 100 -and -not (Test-Path ($env:KILL_TEST_DIR + '/reused')); $w++) { Start-Sleep -Milliseconds 50 }
  }
  LATE
  $rows
}
"""
# The time for listings is over after that first one: nothing it says of a process opened later is confirmed.
LATE = "Start-Sleep -Milliseconds ([Math]::Max(0, 5200 - $t.ElapsedMilliseconds))"
PING = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "ping.exe")
# A native program with two native children, no handle of which it keeps (a held one keeps the PID from being given again).
PARENT = r"""
import os, subprocess, sys, time
d, ping = sys.argv[1:]
kids = []
for n in range(2):
    p = subprocess.Popen([ping, "-n", "200", "127.0.0.1"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=0x8)
    kids.append(p.pid)
    p._handle.Close()
    p.returncode = 0
with open(os.path.join(d, "pids.tmp"), "w") as f:
    f.write("%d %d %d" % (os.getpid(), kids[0], kids[1]))
os.replace(os.path.join(d, "pids.tmp"), os.path.join(d, "pids"))
time.sleep(150)
"""
JOB = WRAP + r"""
bash -c '"$1" -S -E "$2/parent.py" "$2" "$3"; :' _ "$2" "$d" "$3" < /dev/null > /dev/null 2>&1 &
job=$!
while [ ! -f "$d/pids" ]; do sleep 0.05; done
began=${EPOCHREALTIME//[!0-9]/}
start_kill_tree "$job"
echo "MEASURED kill took $(( (${EPOCHREALTIME//[!0-9]/} - began) / 1000 )) ms"
"""


def ping(flags=0x8):
    return subprocess.Popen([PING, "-n", "200", "127.0.0.1"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, creationflags=flags)


def give_again(pid, most, seconds):
    """(a process of this test that has PID now or None, how many were started for it)."""
    end, n = time.monotonic() + seconds, 0
    while n < most and time.monotonic() < end:
        n += 1
        p = ping(0x4 | 0x8)   # suspended, no console
        if p.pid == pid:
            return p, n
        p.terminate()
        p.wait()
        p._handle.Close()
    return None, n


def kill_with_a_reused_pid(r, tool, who):
    """Runs the kill of TOOL (hook, next) over a native program with two native children. While it works, WHO (root: before
    PowerShell starts; child: after its first listing; late: the same, and no time for another) ends and its PID goes to a
    process of this test, the stranger. Returns (the stranger lives, the root's code, the other child's code)."""
    for k in range(6):
        d = Path(r.scratch) / ("%s-%s-%d" % (tool, who, k))
        d.mkdir()
        (d / "parent.py").write_text(PARENT, encoding="utf-8")
        prefix = "" if who == "root" else PAUSE.replace("LATE", LATE if who == "late" else "")
        (d / "prefix").write_text(prefix, encoding="utf-8", newline="\n")
        if who == "root":
            (d / "before").write_text("")
        env = dict(r.env, KILL_TEST_DIR=d.as_posix())
        python = Path(sys.executable).as_posix()
        if tool == "hook":
            script = script_of(r, "job-%s-%d.sh" % (who, k), KILL_PARTS, "d=$1\n" + JOB)
        else:
            script = (d / "ask.sh").as_posix()
            Path(script).write_text(ask_text(r) + "\nd=$1\n" + WRAP + """
sleep() { [ ! -f "$d/pids" ] || SECONDS=$((SECONDS + 5)); command sleep 0.1; }
git() { exec "$PY" -S -E "$d/parent.py" "$d" "$PING"; }
PY=$2 PING=$3
kit_latest_ask "$d/cache" "$d/lock" "$d" "$d/none" "" 1 < /dev/null
""", encoding="utf-8", newline="\n")
        run = subprocess.Popen([r.bash, script, d.as_posix(), python, PING], cwd=r.scratch, env=env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
        held, stranger = [], None
        try:
            pids = wait_for(d / "pids", 30)
            expect(pids, "the native program of the job started")
            root, kid, goner = map(int, pids.split())
            kid = Held(kid)
            held.append(kid)
            top = None if who == "root" else Held(root)
            held.append(top or Held(goner))   # with a dead git this child lives on too, and is ended below
            expect(wait_for(d / "listed", 30) is not None, "the kill asked PowerShell")
            target = root if who == "root" else goner
            Held(target).end()
            stranger, tried = give_again(target, 4000, 3)
            (d / "reused").write_text("")
            out = run.communicate(timeout=90)[0].strip()
            if not stranger:
                print("MEASURED %s %s: PID %d did not come again in %d starts, once more" % (tool, who, target, tried), flush=True)
                continue
            said = (d / "ended").read_text().split() if (d / "ended").exists() else []
            calls = (d / "taskkill").read_text().splitlines() if (d / "taskkill").exists() else []
            time.sleep(0.5)
            lives = stranger.poll() is None
            print("MEASURED %s, %s's PID %d given again after %d starts: stranger lives %s; root %s; other child %s; PowerShell "
                  "ended %r; taskkill %r; %s" % (tool, who, target, tried, lives, top and top.code(), kid.code(), said, calls, out),
                  flush=True)
            return lives, top and top.code(), kid.code()
        finally:
            (d / "reused").write_text("")
            if run.poll() is None:
                run.communicate(timeout=90)
            if stranger:
                stranger.kill()
            for h in held:
                h.end()
    raise AssertionError("not forced: no PID of an ended %s came again in 6 rounds (%s)" % (who, tool))


def a_stranger_with_the_pid_of_an_ended_child_lives(r):
    if os.name != "nt":
        return not_here("a_stranger_with_the_pid_of_an_ended_child_lives", "the real PowerShell and PIDs given again: Windows")
    wrong = []
    for tool in ("hook", "next"):
        lives, root, kid = kill_with_a_reused_pid(r, tool, "child")
        wrong += ["%s ended the stranger" % tool] if not lives else []
        wrong += ["%s left the git" % tool] if root is None else []
        wrong += ["%s left its other child" % tool] if kid is None else []
    expect(not wrong, "; ".join(wrong))
    for tool in ("hook", "next"):
        lives, root, _ = kill_with_a_reused_pid(r, tool, "late")
        wrong += ["%s, out of time, ended the stranger" % tool] if not lives else []
        wrong += ["%s, out of time, left the git" % tool] if root is None else []
    expect(not wrong, "; ".join(wrong))
    return "hook and next: the git and its other child gone, the stranger lives, also when there is no time to list again"


def a_stranger_with_the_pid_of_an_ended_git_lives(r):
    if os.name != "nt":
        return not_here("a_stranger_with_the_pid_of_an_ended_git_lives", "the real PowerShell and PIDs given again: Windows")
    wrong = [t for t in ("hook", "next") if not kill_with_a_reused_pid(r, t, "root")[0]]
    expect(not wrong, "the stranger that got the git's PID was ended by: %r" % wrong)
    return "hook and next: the stranger lives"


def an_open_handle_keeps_the_pid(r):
    """What the kill rests on: PowerShell compares and ends through one open handle."""
    if os.name != "nt":
        return not_here("an_open_handle_keeps_the_pid", "a rule of Windows")
    p = ping()
    held = Held(p.pid)
    p.terminate()
    p.wait()
    p._handle.Close()
    try:
        other, n = give_again(held.pid, 1000, 20)
        if other:
            other.kill()
        expect(not other, "the PID of an ended process came again after %d starts, with a handle on it open" % n)
    finally:
        held.end()
    return "not given again in %d starts" % n


# The real script over a listing this test writes (the births are real): who names whom as its parent.
FORGED = "function Get-CimInstance { foreach ($r in -split $env:KILL_TEST_ROWS) { $x = $r -split ':'; " \
         "[pscustomobject]@{ ProcessId = [uint32]$x[0]; ParentProcessId = [uint32]$x[1] } } }\n"
ALONE = WRAP + r"""
start_native_winpid() { NWP=$1; }
start_native_tree $((SECONDS + 10)) "$2"
"""


def an_older_process_with_the_parents_pid_is_not_its_child(r):
    if os.name != "nt":
        return not_here("an_older_process_with_the_parents_pid_is_not_its_child", "births read by the real PowerShell: Windows")
    d = Path(r.scratch) / "tables"
    d.mkdir()
    p = {}
    try:
        for name in ("older", "git", "child", "grandchild", "below-older", "stranger"):
            p[name] = ping()
            time.sleep(0.1)
        rows = {"git": 4, "grandchild": "child", "child": "git", "older": "git", "below-older": "older", "stranger": 4}
        text = " ".join("%d:%d" % (p[n].pid, u if u == 4 else p[u].pid) for n, u in rows.items())
        script = script_of(r, "tables.sh", ("start_native_tree",), "d=$1\n" + ALONE)

        def end(prefix):
            for old in ("ended", "taskkill"):
                (d / old).unlink(missing_ok=True)
            (d / "prefix").write_text(prefix, encoding="utf-8", newline="\n")
            env = dict(r.env, KILL_TEST_ROWS=text)
            subprocess.run([r.bash, script, d.as_posix(), str(p["git"].pid)], cwd=r.scratch, env=env, timeout=60,
                           stdin=subprocess.DEVNULL)
            time.sleep(0.5)
            return [n for n in p if p[n].poll() is not None], (d / "ended").read_text().split()

        gone, said = end(FORGED)
        expect(gone == ["git", "child", "grandchild"] and said == [str(p[n].pid) for n in gone],
               "the git, its child and that one's child end, and no older process nor what is below it: %r, said %r" % (gone, said))
        expect(not (d / "taskkill").exists(), "PowerShell did it")
        # A PowerShell that may not call .NET (a company's lock): the git alone, by taskkill.
        p["git"] = ping()
        time.sleep(0.1)
        p["child"] = ping()
        text = "%d:4 %d:%d" % (p["git"].pid, p["child"].pid, p["git"].pid)
        gone, said = end("$ExecutionContext.SessionState.LanguageMode = 'ConstrainedLanguage'\n")
        calls = (d / "taskkill").read_text().split() if (d / "taskkill").exists() else []
        expect(calls == ["/F", "/PID", str(p["git"].pid)] and "git" in gone and "child" not in gone and not said,
               "a locked PowerShell: the git alone: gone %r, said %r, taskkill %r" % (gone, said, calls))
    finally:
        for x in p.values():
            if x.poll() is None:
                x.kill()
    return "6 processes and a locked PowerShell"


# What Linux and macOS can force, over an imitated /proc: a job whose git is a sleep (Windows PID 9001). $STUB is the
# PowerShell; taskkill only writes what it was asked.
STUBBED = r"""
d=$1
OSTYPE=msys
taskkill() { echo "$*" >> "$d/taskkill"; [ ! -f "$d/slow" ] || command sleep 8; }
powershell() { echo "$KILL_PIDS $KILL_BORN" >> "$d/asked"; STUB; }
bash -c 'sleep 40 & echo $! > "$1/pid.tmp"; mv "$1/pid.tmp" "$1/pid"; trap "" TERM; wait; wait' _ "$d" < /dev/null > /dev/null 2>&1 &
job=$!
while [ ! -f "$d/pid" ]; do sleep 0.05; done
git=$(cat "$d/pid")
mkdir -p "$d/proc/$job" "$d/proc/$git"
echo /usr/bin/bash > "$d/proc/$job/exename"; echo 9000 > "$d/proc/$job/winpid"
echo 'EXENAME' > "$d/proc/$git/exename"; echo 9001 > "$d/proc/$git/winpid"
sleep() { [ ! -f "$d/turns" ] || [ "$1" != 0.5 ] || echo /ucrt64/bin/git > "$d/proc/$job/exename"; command sleep "$1"; }
SECONDS=0
start_kill_tree "$job"
echo "seconds=$SECONDS"
builtin kill -KILL "$git" "$job" 2>/dev/null
"""


def stubbed(r, tool, name, stub, *files, exe="/ucrt64/bin/git"):
    """(seconds, taskkill's calls, what PowerShell was asked) of the kill of TOOL with STUB for its PowerShell."""
    d = Path(r.scratch) / ("%s-%s" % (tool, name))
    if tool == "hook":
        d.mkdir()
        for f in files:
            (d / f).write_text("")
        out = r.run([r.bash, imitated(r, d.name + ".sh", STUBBED.replace("STUB;", stub + ";").replace("EXENAME", exe)), d.as_posix()], cwd=r.scratch,
                    allowed=None)
        took = int(re.search(r"seconds=(\d+)", out.stdout).group(1))
    else:
        more = 'powershell() { echo "$KILL_PIDS $KILL_BORN" >> "$d/asked"; git=$(cat "$d/pid"); %s; }\n' % stub
        more += 'taskkill() { echo "$*" >> "$d/taskkill"; [ ! -f "$d/slow" ] || command sleep 8; }\n'
        _, out, _ = ask(r, d, "9001", 40, exe.replace("<", "\\<").replace(">", "\\>"), more=more + "".join(': > "$d/%s"\n' % f for f in files))
        took = int(re.search(r"real=(\d+)", out.stdout).group(1))
        r.run([r.bash, "-c", 'kill -KILL "$1" 2>/dev/null; true', "_", (d / "pid").read_text().strip()], cwd=r.scratch, allowed=None)
    read = lambda n: (d / n).read_text().splitlines() if (d / n).exists() else []
    return took, read("taskkill"), read("asked")


def only_powershell_ends_what_is_below_the_git(r):
    if os.name == "nt":
        return not_here("only_powershell_ends_what_is_below_the_git", "forced with an imitated /proc on Linux and macOS")
    wrong = []
    for tool in ("hook", "next"):
        now = time.time()
        _, calls, asked = stubbed(r, tool, "below", r"printf '%s\r\n' '9001 9000 200' '9002 9001 300'")
        wrong += ["%s gave taskkill %r after PowerShell had answered" % (tool, calls)] if calls else []
        m = re.fullmatch(r"\s*9001 (\d{16})", "|".join(asked))
        if not m or not now - 2 <= int(m.group(1)) / 1e6 <= now + 60:
            wrong.append("%s asked PowerShell for %r: the git's PID and the time it was read, wanted" % (tool, asked))
        _, calls, _ = stubbed(r, tool, "none", "return 1")
        wrong += ["%s without PowerShell: %r, wanted the git alone" % (tool, calls)] if calls != ["/F /PID 9001"] else []
    expect(not wrong, "; ".join(wrong))
    return "a PID found in a listing is never given to taskkill"


def a_git_that_ended_meanwhile_is_left_alone(r):
    if os.name == "nt":
        return not_here("a_git_that_ended_meanwhile_is_left_alone", "forced with an imitated /proc on Linux and macOS")
    wrong = []
    for name, change in (("defunct", "echo '<defunct>' > \"$d/proc/$git/exename\""), ("other", 'echo 77 > "$d/proc/$git/winpid"'),
                         ("absent", 'rm -r "$d/proc/$git"')):
        for tool in ("hook", "next"):
            _, calls, _ = stubbed(r, tool, name, change + "; return 1")
            wrong += ["%s, %s: %r" % (tool, name, calls)] if calls else []
    for tool in ("hook", "next"):
        _, calls, asked = stubbed(r, tool, "dead", "echo", exe="<defunct>")
        wrong += ["%s, dead before the kill: %r, PowerShell asked %r" % (tool, calls, asked)] if calls or asked else []
    expect(not wrong, "its old PID, which may be another's, went to taskkill: " + "; ".join(wrong))
    return "4 ways to end, in both copies"


def tools_that_hang_hold_the_kill_a_bounded_time(r):
    if os.name == "nt":
        return not_here("tools_that_hang_hold_the_kill_a_bounded_time", "forced with an imitated /proc on Linux and macOS")
    # A line after 9 s and then nothing; nothing at all, with a taskkill of 8 s and a second git to end in the hook.
    late, _, _ = stubbed(r, "hook", "late", "command sleep 9; echo 1 1 1; command sleep 9")
    hook, calls, _ = stubbed(r, "hook", "hung", "exec sleep 17", "slow", "turns")
    both, more, _ = stubbed(r, "next", "hung", "exec sleep 17", "slow")
    expect(calls == ["/F /PID 9001", "/F /PID 9000"] and more == ["/F /PID 9001"], "each git by taskkill: %r %r" % (calls, more))
    expect(late <= 13 and hook <= 19 and both <= 17, "PowerShell has 10 s in all and each taskkill 2 s: %d s (a late line), %d s "
           "(two gits), %d s (next)" % (late, hook, both))
    return "late line %d s, two gits %d s, next %d s" % (late, hook, both)


def the_two_copies_are_the_same(r):
    find = re.compile(r"powershell -NoProfile -NonInteractive -Command '([^']*)'")
    texts = [find.findall((Path(r.package) / ".uak/bin" / f).read_text(encoding="utf-8")) for f in ("hook", "lib/status.sh")]
    expect([len(t) for t in texts] == [1, 1], "one PowerShell script in each: %r" % [len(t) for t in texts])
    a, b = [[l.strip() for l in t[0].splitlines()] for t in texts]
    expect(a == b, "the two scripts differ: %r" % sorted(set(a) ^ set(b)))
    expect(any(".Kill()" in l for l in a), "it ends a process through the handle it compared")
    return "%d lines, the same but for the indentation" % len(a)


# A Bash that takes the TERM without ending and becomes a git before the KILL.
TURNED = r"""
d=$1
OSTYPE=msys
taskkill() { echo "$*" >> "$d/taskkill"; builtin kill -KILL "$job"; }
powershell() { return 1; }
bash -c 'trap "" TERM; echo up > "$1/up"; exec sleep 300' _ "$d" < /dev/null > /dev/null 2>&1 &
job=$!
while [ ! -f "$d/up" ]; do sleep 0.05; done
mkdir -p "$d/proc/$job"; echo 9000 > "$d/proc/$job/winpid"; echo /usr/bin/bash > "$d/proc/$job/exename"
sleep() { [ "$1" != 0.5 ] || echo /ucrt64/bin/git > "$d/proc/$job/exename"; command sleep "$1"; }
start_kill_tree "$job"
echo "$job"
"""


def a_bash_that_becomes_a_git_after_its_term_gets_no_kill(r):
    if os.name == "nt":
        return not_here("a_bash_that_becomes_a_git_after_its_term_gets_no_kill", "forced with an imitated /proc on Linux and macOS")
    d = Path(r.scratch) / "turned"
    d.mkdir()
    mark, _ = signals_since(0)
    pid = int(r.run([r.bash, imitated(r, "turned.sh", TURNED), d.as_posix()], cwd=r.scratch, allowed=None).stdout.split()[-1])
    _, sent = signals_since(mark)
    gone = not alive(r, r.scratch, pid)
    r.run([r.bash, "-c", 'kill -KILL "$1" 2>/dev/null; true', "_", str(pid)], cwd=r.scratch, allowed=None)
    expect(sent == [("STOP", pid), ("TERM", pid), ("CONT", pid)], "no KILL to what stands for a native program by then: %r" % sent)
    expect(gone and (d / "taskkill").read_text().split() == ["/F", "/PID", "9000"], "it ends by its Windows PID")
    return "ended by its Windows PID"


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
# job's seven sleeps stand for an MSYS sleep, a native program, one whose exename cannot be read, one whose winpid is not a
# number, one that taskkill cannot end, a Bash that becomes a git just after its STOP (start_more runs then) and one already dead
# (<defunct>), whose Windows PID may be another's by now.
IMITATED = r"""
d=$1
OSTYPE=msys
taskkill() {
  echo "$*" >> "$d/taskkill"
  local w=
  for w in "$@"; do
    case "$w" in /*|9005) ;; *) builtin kill -KILL "$(cat "$d/of.$w")";; esac
  done
}
powershell() { return 1; }   # the creation times cannot be read: only the native programs of the job themselves
bash -c 'for n in 1 2 3 4 5 6 7; do sleep 300 & echo $! >> "$1/kids.tmp"; done; mv "$1/kids.tmp" "$1/kids"; wait' _ "$d" < /dev/null > /dev/null 2>&1 &
job=$!
while [ ! -f "$d/kids" ]; do sleep 0.05; done
n=9000
for p in $job $(cat "$d/kids"); do
  mkdir -p "$d/proc/$p"; echo "$n" > "$d/proc/$p/winpid"; echo "$p" > "$d/of.$n"
  case "$n" in 9000) e=/usr/bin/bash;; 9001) e=/usr/bin/sleep;; 9006) e=/usr/bin/bash; late=$p;; 9007) e='<defunct>';; *) e=/ucrt64/bin/git;; esac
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
: > "$d/prefix"
""" + WRAP + r"""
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
began=${EPOCHREALTIME//[!0-9]/}
start_kill_tree "$job"
echo "kill took $(( (${EPOCHREALTIME//[!0-9]/} - began) / 1000 )) ms"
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
        ended = (d / "ended").read_text().split()
        print("MEASURED PowerShell ended %r" % ended, flush=True)
        expect(not calls() and ended[:1] == [native[0][1]] and not set(ended) & {w for p, w, _ in listed if int(p) in msys},
               "PowerShell ends the git first and no MSYS process of the job: %r, taskkill %r" % (ended, calls()))
        for sig in ("STOP", "TERM", "CONT"):
            expect({p for s, p in sent if s == sig} >= set(msys), "the MSYS processes get %s as before: %r" % (sig, sent))
        expect(not alive(r, r.scratch, native[0][0]), "the MSYS process of the git ended by itself")
        return "git ended by its Windows PID %s; %d signals, none to it" % (native[0][1], len(sent))
    pids = []
    try:
        out = r.run([r.bash, imitated(r, "native-imitated.sh", IMITATED), d.as_posix()], cwd=r.scratch, allowed=None)
        pids = [int(x) for x in (d / "order").read_text().split()]
        job, sleeper, git, unreadable, garbled, stubborn, late, dead = pids
        _, sent = signals_since(mark)
        hit = [s for s in sent if s[1] in (git, unreadable, garbled, stubborn, dead)]
        expect(not hit, "a process that stands for a native program got a signal: %r" % hit)
        expect([s for s, p in sent if p == late] == ["STOP", "CONT"], "a Bash that became a git after its STOP gets the CONT that "
               "undoes it and nothing fatal: %r" % sent)
        sent = [s for s in sent if s[1] != late]
        expect(calls() == ["/F /PID 9002 /PID 9003 /PID 9005 /PID 9006"],
               "taskkill names each native process with a readable PID, never a tree: %r" % calls())
        for sig in ("STOP", "TERM", "CONT"):
            expect([p for s, p in sent if s == sig] == [job, sleeper], "the MSYS processes get %s as before: %r" % (sig, sent))
        expect([alive(r, r.scratch, p) for p in pids] == [False, False, False, False, True, True, False, True],
               "the job, the sleep and three native programs are gone, the three it could not or must not end stay: %r" % pids)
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
TABLE
git() { ASKED; }
t=$(date +%s)
kit_latest_ask "$d/cache" "$d/lock" "$d" "$d/none" "" 1 < /dev/null
echo "asked=$? real=$(($(date +%s) - t))"
"""


def ask_text(r):
    text = (Path(r.package) / ".uak/bin/lib/status.sh").read_text(encoding="utf-8")
    return re.search(r"^kit_latest_ask\(\) \{.*?^\}$", text, re.S | re.M).group(0)


def ask(r, d, winpid, seconds, exe="/ucrt64/bin/git", more=""):
    """(seconds it took, its output, the signals sent) of kit_latest_ask past its 20 s, over a git that hangs for SECONDS: a
    real one on Windows, elsewhere a sleep that writes a /proc entry of its own with WINPID."""
    d.mkdir()
    text = ask_text(r)
    if os.name == "nt":
        body = ASK.replace("END", 'command taskkill "$@"').replace("TABLE", ': > "$d/prefix"\n' + WRAP).replace(
            "ASKED", 'echo x > "$d/pid"; command sleep %d | command git hash-object --stdin' % seconds)
    else:
        text = text.replace('"/proc/', '"$d/proc/')
        body = "OSTYPE=msys\n" + ASK.replace("git()", more + "\ngit()").replace("END", 'builtin kill -KILL "$(cat "$d/pid")"').replace("TABLE", (
            "powershell() { return 1; }")).replace("ASKED", (
            """exec bash -c 'trap "" TERM; mkdir -p "$1/proc/$$"; echo %s > "$1/proc/$$/exename"; """
            """echo %s > "$1/proc/$$/winpid"; echo "$$" > "$1/pid"; exec sleep %d' _ "$d" """) % (exe, winpid, seconds))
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
    if real:
        ended = (d / "ended").read_text().split()
        table = windows_process_table()
        expect(ended and not calls, "PowerShell ended it: %r, taskkill %r" % (ended, calls))
        expect(table.get(int(ended[0]), (0, ""))[1].lower() != "git.exe", "that git.exe is gone")
        expect(len({p for _, p in sent}) == 2, "the Bash and the sleep get the signals, the git none: %r" % sent)
    else:
        expect(calls == ["/F /PID 9100"], "no PowerShell: the git alone, by its PID, not a tree: %r" % calls)
        expect(not sent, "the git gets no signal: %r" % sent)
        expect(not alive(r, r.scratch, int((d / "pid").read_text())), "the git is gone")
    expect(not (d / "cache").exists(), "a stopped ask writes no answer")
    if not real:   # a Bash that becomes a git just after its STOP, and one that does after its TERM
        turn = 'echo /ucrt64/bin/git > "$d/proc/$(cat "$d/pid")/exename"'
        for name, more, want in (("stop", 'ps() { %s; command ps "$@"; }' % turn, ["STOP", "CONT"]),
                                 ("term", 'sleep() { SECONDS=$((SECONDS + 5)); [ "$1" != 1 ] || %s; command sleep 0.1; }' % turn,
                                  ["STOP", "TERM", "CONT"])):
            here = Path(r.scratch) / ("ask-" + name)
            _, out, sent = ask(r, here, "9100", 6, "/usr/bin/bash", more)
            expect("asked=" in out.stdout and [s for s, _ in sent] == want, "%s: nothing fatal to a Bash that became a git: %r"
                   % (name, sent))
    return "ended by its PID, %d signals to the others" % len(sent)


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
         a_native_child_of_the_git_is_gone_too, an_older_process_with_the_parents_pid_is_not_its_child,
         a_bash_that_becomes_a_git_after_its_term_gets_no_kill, a_native_process_gets_no_msys_signal,
         a_native_job_nobody_can_end_does_not_hold_the_hook, a_stranger_with_the_pid_of_an_ended_child_lives,
         a_stranger_with_the_pid_of_an_ended_git_lives, an_open_handle_keeps_the_pid, only_powershell_ends_what_is_below_the_git,
         a_git_that_ended_meanwhile_is_left_alone, tools_that_hang_hold_the_kill_a_bounded_time, the_two_copies_are_the_same,
         the_version_check_ends_its_git_the_same_way, posix_signals_are_the_same]


def probe():   # taken out again by the next commit: what each protective line of the script holds, on the real tools
    import shutil
    import tempfile
    kit = Path(__file__).resolve().parents[2]
    for name, old, new, case in (
            ("birth", "if ($born[$i] -ge $born[$u])", "if ($born[$i])", "an_older_process_with_the_parents_pid_is_not_its_child"),
            ("last", "if ($born[$i] -and $born[$i] -le $last)", "if ($born[$i])", "a_stranger_with_the_pid_of_an_ended_git_lives"),
            ("held", "if ($held.ContainsKey($i)) { $up", "if ($i) { $up", "a_stranger_with_the_pid_of_an_ended_child_lives"),
            ("lock", "if ($t) { $c", "if (1) { $c", "an_older_process_with_the_parents_pid_is_not_its_child")):
        d = Path(tempfile.mkdtemp(prefix="uak-probe-")) / "kit"
        shutil.copytree(kit, d)
        for f in ("hook", "lib/status.sh"):
            q = d / ".uak/bin" / f
            t = q.read_bytes().decode("utf-8")
            assert t.count(old) == 1, (name, f)
            q.write_bytes(t.replace(old, new).encode("utf-8"))
        out = subprocess.run([sys.executable, __file__, "--package", str(d), "--case", case], capture_output=True, text=True,
                             env=dict(os.environ, KILL_TEST_NO_PROBE="1")).stdout
        for l in out.splitlines():
            if re.match("PASS|FAIL|MEASURED", l):
                print("PROBE without %s: %s" % (name, l[:500]), flush=True)


def main():
    if os.name == "nt" and not os.environ.get("KILL_TEST_NO_PROBE"):
        probe()
    return run_cases(TESTS, "KILL_TREE_NATIVE_WINDOWS", "uak-kill-native-")


if __name__ == "__main__":
    raise SystemExit(main())
