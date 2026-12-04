#!/usr/bin/env python3
"""UAK-282: two launchers never hold the subagent lock at once (`agents_lock` in .uak/bin/guard).
  a_live_lock_is_never_moved_away  the race made on purpose: holder A has the lock, a waiter (the real guard) reads A and
                                   stops there (UAK_TEST_LOCK_PAUSE); A leaves, holder C takes the lock; the waiter goes on,
                                   finds A gone and breaks the lock. Before UAK-282 it moved C's live lock away and counted
                                   while C held it; now it finds the lock changed, looks again, finds C and waits for it
  a_dead_holders_lock_is_broken    a launcher killed while it holds the lock (its process gone): the next launch breaks the
                                   lock and gets in, as before
  twelve_launches_keep_the_cap     twelve real launches at once against Max-Parallel-Subagents 4, twenty rounds: never
                                   more reservations kept than launches allowed, never more than four, no launch looks at
                                   the lock more than the 80 times the function allows
UAK-284, a lock left by a launcher that died is taken again (the second stop of the seam holds a launcher between making
the lock and writing its name in it: a line in FILE.mk, then the same wait for FILE):
  an_empty_lock_is_taken_again     an empty lock an hour old, and the lock of a launcher killed between making it and
                                   writing its name, then older than the bound: the next launch removes it and gets in at
                                   once, where before it waited 80 looks and was refused, for ever
  a_lock_being_signed_is_never_removed  a launcher held between making the lock and writing its name: its lock, young or
                                   15 s old, is waited for and never removed; held for longer than the bound, its lock is
                                   taken, and it notices (its name lands beside the new holder's, or its lock is gone) and
                                   starts over instead of counting while another launcher holds the lock; a lock read
                                   empty and old that gets a name before the waiter removes it is not removed
  a_number_given_to_another_process_is_dead  a holder's file carries when its process started (Linux, macOS); a file
                                   whose number now belongs to a live process started later is broken at once, a live
                                   holder with its own start is waited for; elsewhere the rule of today: a live number waits
  the_name_must_be_removed_first   a waiter reads a dead holder and stops; another launch breaks that lock, a third makes
                                   the lock again and is held before writing its name; the waiter goes on: its rm of the
                                   dead holder's name fails, so it must leave that young empty lock alone and wait
UAK-284, the cap without an exclusive mkdir (the Rust coreutils' mkdir, Ubuntu 26.04: a shim of it first on PATH):
  two_makers_leave_one_holder      both launchers "make" the lock and write their names: the first name holds at once, the
                                   other takes its name out and waits; no lock is left
  the_last_name_out_removes_the_lock  a later name, read beside a holder that then leaves, is taken out: the lock is empty
                                   and that launcher removes it at once, instead of leaving it for every launch to wait for
  twelve_launches_without_an_exclusive_mkdir  the stress with the shim: never over the cap, exactly four allowed a round
Why (CI run 46928023905, job 143628472427, 2026-12-02): "parallel launches respect the cap: 8 allowed, 4 active, cap 4";
it was listed as a test that fails by chance. Holders A and C run the function itself, taken from the guard under test
(they must hold the lock for as long as the test says); the waiter and the launches are the real guard.
Run: python3 kit/.uak/tests/test_agents_lock_race.py [--case NAME] [--package KIT]."""
import argparse
import concurrent.futures
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

LOOKS = 80  # the function blocks a launch at its 80th look at a lock someone else holds

HOLDER = r'''set -u
block() { printf 'blocked: %s\n' "$*" >&2; exit 2; }
@FUNC@
d=$2 n=$3
agents_lock "$1"
printf '%s\n' "$$" > "$d/in.$n.tmp" && mv "$d/in.$n.tmp" "$d/in.$n"
[ "${4:-}" != die ] || kill -9 $$
i=0; while [ ! -e "$d/out.$n" ] && [ "$i" -lt 600 ]; do i=$((i + 1)); sleep 0.05 2>/dev/null || sleep 1; done
'''


def env_of(r, extra=None):
    e = {k: v for k, v in r.env.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "UAK_TEST_LOCK_PAUSE")}
    e.update(extra or {})
    return e


def repo(r, name):
    t = r.scratch / name
    t.mkdir()
    subprocess.run([r.git, "-C", str(t), "init", "-q", "-b", "main"], env=env_of(r), check=True, capture_output=True, timeout=60)
    (t / ".uak").mkdir()
    (t / ".uak/PROJECT.md").write_text("Mode: sprint\nMax-Parallel-Subagents: 4\nSubagent-Burst-Per-Minute: 99\n"
                                       "Subagents-Per-Machine: 99\nSubagents-Per-Session: 99\n", encoding="utf-8")
    return t, t / ".git"


def lock_function(r):
    """agents_lock as the guard under test defines it: from its line to the first line back in column 0."""
    lines = (r.package / ".uak/bin/guard").read_text(encoding="utf-8").splitlines()
    start = lines.index("agents_lock() {")
    end = next(i for i in range(start + 1, len(lines)) if lines[i] == "}")
    return (r.package / ".uak/bin/lib/lock.sh").read_text(encoding="utf-8") + "\n" + "\n".join(lines[start:end + 1])


class Scene:
    """Signals in one folder: in.NAME (that holder has the lock; its pid), out.NAME (let it go), go (let the waiter on),
    go.at (one line per look of the waiter at the lock: the pid it read). Every process it starts it stops."""

    def __init__(self, r, name):
        self.r = r
        self.t, self.gd = repo(r, name)
        self.d = r.scratch / (name + "-signals")
        self.d.mkdir()
        self.script = self.d / "holder.sh"
        self.script.write_text(HOLDER.replace("@FUNC@", lock_function(r)), encoding="utf-8", newline="\n")
        self.procs = []

    def holder(self, name, die=False):
        p = subprocess.Popen([self.r.bash, self.script.as_posix(), self.gd.as_posix(), self.d.as_posix(), name] + (["die"] if die else []),
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_of(self.r))
        self.procs.append(p)
        return p

    def waiter(self, pause=True):
        extra = {"UAK_TEST_LOCK_PAUSE": (self.d / "go").as_posix()} if pause else {}
        p = subprocess.Popen([self.r.bash, str(self.r.package / ".uak/bin/guard"), "agent-stop"], cwd=str(self.t),
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_of(self.r, extra))
        self.procs.append(p)
        return p

    def has(self, name):
        return (self.d / name).exists()

    def pid(self, name):
        return (self.d / name).read_text(encoding="utf-8").strip()

    def looks(self):
        f = self.d / "go.at"
        return f.read_text(encoding="utf-8").splitlines() if f.exists() else []

    def let_go(self, name):
        (self.d / name).write_text("", encoding="utf-8")

    def until(self, what, seconds=30):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if what():
                return True
            time.sleep(0.02)
        return what()

    def end(self, p, seconds=30):
        try:
            out, err = p.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            p.kill()
            out, err = p.communicate()
            raise AssertionError("a process of the test did not end in %d s: %s" % (seconds, err.decode("utf-8", "replace")[-800:]))
        return p.returncode, (out + err).decode("utf-8", "replace")

    def close(self):
        for n in ("go", "out.A", "out.C", "out.W"):
            self.let_go(n)
        for p in self.procs:
            if p.poll() is None:
                try:
                    p.communicate(timeout=20)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.communicate()

    def reservations(self):
        return (self.gd / "uak-agents.active").read_text(encoding="utf-8").splitlines()


def a_live_lock_is_never_moved_away(r):
    """The interleaving of the CI failure, step by step: the waiter reads A's pid; A releases and exits; C takes the lock;
    the waiter finds A's process gone and breaks the lock it read, which is C's now."""
    s = Scene(r, "live")
    (s.gd / "uak-agents.active").write_text("1 a x\n2 b y\n3 c z\n", encoding="utf-8")
    try:
        a = s.holder("A")
        expect(s.until(lambda: s.has("in.A")), "holder A never got the lock: " + s.end(a, 5)[1] if a.poll() is not None else "holder A never got the lock")
        w = s.waiter()
        expect(s.until(lambda: len(s.looks()) >= 1), "the waiter never looked at the lock")
        expect(s.looks()[0] == s.pid("in.A"), "the waiter read holder A (%s): %r" % (s.pid("in.A"), s.looks()))
        s.let_go("out.A")
        code, out = s.end(a)
        expect(code == 0 and not s.has("in.C"), "A released the lock and exited: %d %s" % (code, out))
        c = s.holder("C")
        expect(s.until(lambda: s.has("in.C")), "holder C never got the lock A left")
        s.let_go("go")
        s.until(lambda: w.poll() is not None or len(s.looks()) >= 2)
        if w.poll() is not None:
            code, out = s.end(w, 5)
            raise AssertionError("two launchers held the lock at once: the waiter read A, A left, C took the lock, and the waiter "
                                 "ran its count (exit %d) while C still held it: it moved C's live lock away. %s" % (code, out.strip()[-400:]))
        expect(s.looks()[1:2] == [s.pid("in.C")], "the waiter looked again and found C: %r (C %s)" % (s.looks(), s.pid("in.C")))
        time.sleep(0.5)
        expect(w.poll() is None, "the waiter waits while C holds the lock: " + (s.end(w, 5)[1] if w.poll() is not None else ""))
        s.let_go("out.C")
        code, out = s.end(c)
        expect(code == 0, "C released the lock: %d %s" % (code, out))
        code, out = s.end(w)
        expect(code == 0, "the waiter got in once C left: %d %s" % (code, out))
        expect(len(s.reservations()) == 2, "the waiter removed one reservation: %r" % s.reservations())
        expect(not (s.gd / "uak-agents.lock").exists(), "the lock is released: %r" % sorted(os.listdir(s.gd)))
        return "the waiter found C and waited (%d looks)" % len(s.looks())
    finally:
        s.close()


def a_dead_holders_lock_is_broken(r):
    """A launcher killed (kill -9) while it holds the lock leaves the lock behind; the next launch breaks it and gets in."""
    s = Scene(r, "dead")
    (s.gd / "uak-agents.active").write_text("1 a x\n2 b y\n", encoding="utf-8")
    try:
        a = s.holder("A", die=True)
        expect(s.until(lambda: s.has("in.A")), "holder A never got the lock")
        code, _ = s.end(a)
        expect(code != 0, "holder A was killed: %d" % code)
        expect((s.gd / "uak-agents.lock").exists(), "A's lock is left behind")
        started = time.monotonic()
        w = s.waiter()
        expect(s.until(lambda: len(s.looks()) >= 1), "the launch looked at the lock")
        expect(s.looks()[0] == s.pid("in.A"), "the launch read the dead holder A (%s): %r" % (s.pid("in.A"), s.looks()))
        s.let_go("go")
        code, out = s.end(w)
        expect(code == 0, "the next launch broke the dead holder's lock and got in: %d %s" % (code, out))
        expect(len(s.looks()) == 1, "it got in at once, without waiting: %r" % s.looks())
        expect(len(s.reservations()) == 1, "it removed one reservation: %r" % s.reservations())
        expect(not (s.gd / "uak-agents.lock").exists(), "the lock is released: %r" % sorted(os.listdir(s.gd)))
        return "broken in %.2fs" % (time.monotonic() - started)
    finally:
        s.close()


def twelve_launches_keep_the_cap(r):
    """Twelve real `guard agent` launches at once, cap 4, twenty rounds. Each launch counts its looks at the lock (the test
    hook with its go file already there: it never stops)."""
    t, gd = repo(r, "stress")
    sig = r.scratch / "stress-signals"
    sig.mkdir()
    (sig / "go").write_text("", encoding="utf-8")
    g = str(r.package / ".uak/bin/guard")
    # Windows: 8 rounds, about 12 to 13 s each there (20 rounds took 241 to 254 s, CI runs 47229464729 and 47296347527), so
    # that the file fits the 300 s a re-run is given; Linux and macOS: 20, as before.
    rounds, bad, most_looks, waited, blocked = 8 if os.name == "nt" else 20, [], 0, 0.0, 0

    def launch(k, i, start):
        pause = (sig / ("go.%d.%d" % (k, i))).as_posix()
        (sig / ("go.%d.%d" % (k, i))).write_text("", encoding="utf-8")
        payload = json.dumps({"tool_name": "Agent", "session_id": "r%d-%d" % (k, i), "tool_input": {"subagent_type": "uak-scout"}})
        start.wait(30)
        t0 = time.monotonic()
        p = subprocess.run([r.bash, g, "agent"], input=payload, capture_output=True, text=True, errors="replace", cwd=str(t),
                           env=env_of(r, {"UAK_TEST_LOCK_PAUSE": pause}), timeout=120)
        at = sig / ("go.%d.%d.at" % (k, i))
        looks = len(at.read_text(encoding="utf-8").splitlines()) if at.exists() else 0
        return p.returncode, p.stderr, looks, time.monotonic() - t0

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for k in range(rounds):
            for f in ("uak-agents.active", "uak-agents.log"):
                (gd / f).unlink() if (gd / f).exists() else None
            start = threading.Barrier(12)
            got = list(pool.map(lambda i: launch(k, i, start), range(12)))
            allowed = sum(1 for c, _, _, _ in got if c == 0)
            kept = len((gd / "uak-agents.active").read_text(encoding="utf-8").splitlines())
            for c, err, looks, took in got:
                most_looks, waited = max(most_looks, looks), max(waited, took)
                if c not in (0, 2) or (c == 2 and "running" not in err and "being counted" not in err):
                    bad.append("round %d: exit %d %s" % (k, c, err.strip()[-300:]))
                blocked += c == 2 and "being counted" in err
            if allowed > 4 or kept != allowed or (gd / "uak-agents.lock").exists():
                bad.append("round %d: %d allowed, %d reservations kept, cap 4, lock left %s" % (k, allowed, kept, (gd / "uak-agents.lock").exists()))
    note = "%d rounds%s, at most %d looks (the bound is %d), longest launch %.1fs, %d blocked at the bound" % (
        rounds, " (Windows: fewer, for the 300 s a re-run is given)" if os.name == "nt" else "", most_looks, LOOKS, waited, blocked)
    expect(not bad, "; ".join(bad[:6]) + " (" + note + ")")
    expect(most_looks <= LOOKS, "a launch looked at the lock %d times (the bound is %d)" % (most_looks, LOOKS))
    return note


TESTS = [a_live_lock_is_never_moved_away, a_dead_holders_lock_is_broken, twelve_launches_keep_the_cap]

# UAK-284. Where the guard reads when a process started: Linux (/proc/PID/stat) and macOS (ps -o lstart=); elsewhere
# (Git Bash, BSD) a holder's file carries no start and a holder is judged by its number alone, as before.
STAMPED = sys.platform.startswith("linux") or sys.platform == "darwin"
OLD = 3600  # an hour: the reviewer's abandoned lock, far above the bound
YOUNG = 15  # seconds: above the function's own wait (80 looks), below the bound


def held(s, name, sign=None, die=False, env=None, pre=None):
    """A holder running the guard's own function; with `sign`, the seam holds it between making the lock and writing
    its name until that signal exists (and at each look at a lock someone else holds)."""
    extra = dict({"UAK_TEST_LOCK_PAUSE": (s.d / sign).as_posix()} if sign else {}, **(env or {}))
    p = subprocess.Popen((pre or [s.r.bash]) + [s.script.as_posix(), s.gd.as_posix(), s.d.as_posix(), name] + (["die"] if die else []),
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_of(s.r, extra))
    s.procs.append(p)
    return p


def lines(s, name):
    f = s.d / name
    return f.read_text(encoding="utf-8").splitlines() if f.exists() else []


def lock(s):
    return s.gd / "uak-agents.lock"


def names(s):
    """The holder files in the lock, or None when there is no lock."""
    try:
        return sorted(n for n in os.listdir(lock(s)) if n.startswith("o.") or n == "pid")
    except OSError:
        return None


def age(s, seconds):
    t = time.time() - seconds
    os.utime(lock(s), (t, t))


def done(s, *signals):
    for n in signals:
        s.let_go(n)
    s.close()


def key(name):
    """The order of names in the lock: the number, then the token, as numbers (o.PID.TOKEN[.START])."""
    try:
        return tuple(int(x) for x in name.split(".")[1:3])
    except ValueError:
        return (1 << 62, 0)


def an_empty_lock_is_taken_again(r):
    """An empty lock an hour old (a launcher killed between taking its name out and removing the lock leaves exactly
    this), then the lock of a launcher killed between making it and writing its name, once older than the bound."""
    s = Scene(r, "empty")
    (s.gd / "uak-agents.active").write_text("1 a x\n2 b y\n", encoding="utf-8")
    try:
        lock(s).mkdir()
        age(s, OLD)
        s.let_go("go")
        started = time.monotonic()
        code, out = s.end(s.waiter())
        took = time.monotonic() - started
        expect(code == 0, "the launch took the empty lock an hour old and got in: %d %s" % (code, out.strip()[-300:]))
        expect(len(s.looks()) < 10, "it got in after a few looks, not at the bound of %d: %d looks" % (LOOKS, len(s.looks())))
        expect(len(s.reservations()) == 1 and names(s) is None, "it counted and left no lock: %r %r" % (s.reservations(), names(s)))
        k = held(s, "K", sign="sign.K")
        expect(s.until(lambda: len(lines(s, "sign.K.mk")) == 1), "launcher K never stopped between making the lock and its name")
        expect(names(s) == [], "K made the lock and has not written its name: %r" % names(s))
        # Killed from bash by its own number: on Windows the process Python started may be Git's launcher, not this bash.
        subprocess.run([r.bash, "-c", "kill -9 " + lines(s, "sign.K.mk")[0]], env=env_of(r), capture_output=True, timeout=60)
        expect(s.end(k)[0] != 0, "K was killed")
        expect(names(s) == [], "K, killed there, left an empty lock: %r" % names(s))
        age(s, OLD)
        n = len(s.looks())
        code, out = s.end(s.waiter())
        expect(code == 0, "the launch took the lock K left and got in: %d %s" % (code, out.strip()[-300:]))
        expect(len(s.looks()) - n < 10, "after a few looks: %d" % (len(s.looks()) - n))
        expect(s.reservations() == [] and names(s) is None, "it counted and left no lock: %r %r" % (s.reservations(), names(s)))
        return "taken in %.2fs (%d looks), K's in %d looks" % (took, n, len(s.looks()) - n)
    finally:
        done(s, "sign.K")


def a_lock_being_signed_is_never_removed(r):
    """Four scenes. 1: C is held between making the lock and writing its name; the waiter looks, young and 15 s old,
    and waits; C signs and holds; the waiter gets in after C. 2: C held longer than the bound; W takes the lock; C goes
    on, its name lands in W's lock beside W's: C takes it out and waits for W. 3: the same, and the launch that took the
    lock has already left: C's lock is gone, its name cannot be written, it makes the lock again. 4: the waiter reads C's
    lock empty and stops; C signs; the lock is made old; the waiter goes on: its removal fails, the lock is not empty."""
    s = Scene(r, "signing")
    (s.gd / "uak-agents.active").write_text("1 a x\n2 b y\n3 c z\n", encoding="utf-8")
    notes = []
    try:
        c = held(s, "C", sign="sign.C")
        expect(s.until(lambda: len(lines(s, "sign.C.mk")) == 1), "C never stopped between making the lock and its name")
        expect(names(s) == [], "C's lock is empty while C is held: %r" % names(s))
        s.let_go("go")
        w = s.waiter()
        expect(s.until(lambda: w.poll() is not None or len(s.looks()) >= 6), "the waiter never looked at C's lock")
        expect(w.poll() is None, "a young empty lock, one being signed, is waited for, never removed: the waiter ran its count "
                                 "while C was writing its name: " + (s.end(w, 5)[1][-300:] if w.poll() is not None else ""))
        age(s, YOUNG)
        n = len(s.looks())
        expect(s.until(lambda: w.poll() is not None or len(s.looks()) >= n + 6), "the waiter stopped looking")
        expect(w.poll() is None and names(s) == [], "an empty lock %d s old (above the function's own wait) is still waited for: "
                                                     "%r %s" % (YOUNG, names(s), s.end(w, 5)[1][-300:] if w.poll() is not None else ""))
        s.let_go("sign.C")
        expect(s.until(lambda: s.has("in.C")), "C signed its lock and holds it")
        expect(len(names(s) or []) == 1 and names(s)[0].startswith("o.%s." % s.pid("in.C")), "C's lock holds its name: %r" % names(s))
        time.sleep(0.3)
        expect(w.poll() is None, "the waiter waits for C: " + (s.end(w, 5)[1][-300:] if w.poll() is not None else ""))
        s.let_go("out.C")
        expect(s.end(c)[0] == 0, "C released the lock")
        code, out = s.end(w)
        expect(code == 0 and len(s.reservations()) == 2 and names(s) is None, "the waiter got in after C: %d %r %r %s"
               % (code, s.reservations(), names(s), out[-300:]))
        notes.append("waited %d looks" % len(s.looks()))
    finally:
        done(s, "sign.C")
    s = Scene(r, "signing-late")
    try:
        c = held(s, "C", sign="sign.C")
        expect(s.until(lambda: len(lines(s, "sign.C.mk")) == 1), "C never stopped between making the lock and its name")
        age(s, OLD)
        w = s.holder("W")
        expect(s.until(lambda: s.has("in.W")), "W never took the empty lock older than the bound")
        expect(not s.has("in.C") and len(names(s) or []) == 1 and names(s)[0].startswith("o.%s." % s.pid("in.W")),
               "W holds the lock, alone: %r" % names(s))
        w_name = names(s)[0]
        s.let_go("sign.C")
        expect(s.until(lambda: s.has("in.C") or len(lines(s, "sign.C.at")) >= 2), "C neither went on nor looked at W's lock")
        expect(not s.has("in.C"), "two launchers held the lock at once: C, held past the bound while W took its lock, went on "
                                  "and wrote its name into W's lock: %r" % names(s))
        expect(set(lines(s, "sign.C.at")) == {s.pid("in.W")}, "C looked at W's lock and found W: %r (W %s)" % (lines(s, "sign.C.at"), s.pid("in.W")))
        cn, wn = (lines(s, "sign.C.in") or ["?"])[-1], w_name
        c_first = key(cn) < key(wn)
        expect(lines(s, "sign.C.saw")[:1] == ["stay" if c_first else "off"], "C, beside W's name, %s: %r (C %s, W %s)"
               % ("comes first and stays" if c_first else "comes later and takes its name out", lines(s, "sign.C.saw"), cn, wn))
        expect(names(s) == (sorted([cn, wn]) if c_first else [wn]), "W's name and %s: %r" % ("C's, waiting" if c_first else "no other", names(s)))
        s.let_go("out.W")
        expect(s.end(w)[0] == 0, "W released the lock")
        expect(s.until(lambda: s.has("in.C")), "C got the lock after W")
        expect(len(names(s) or []) == 1 and names(s)[0].startswith("o.%s." % s.pid("in.C")), "C holds the lock, alone: %r" % names(s))
        s.let_go("out.C")
        expect(s.end(c)[0] == 0 and names(s) is None, "C released the lock: %r" % names(s))
        notes.append("late C waited for W (%d looks)" % len(lines(s, "sign.C.at")))
    finally:
        done(s, "sign.C", "out.W")
    s = Scene(r, "signing-gone")
    (s.gd / "uak-agents.active").write_text("1 a x\n2 b y\n", encoding="utf-8")
    try:
        c = held(s, "C", sign="sign.C")
        expect(s.until(lambda: len(lines(s, "sign.C.mk")) == 1), "C never stopped between making the lock and its name")
        age(s, OLD)
        code, out = s.end(s.waiter(pause=False))
        expect(code == 0 and names(s) is None and len(s.reservations()) == 1,
               "a launch took C's lock older than the bound, counted and left: %d %r %s" % (code, names(s), out[-300:]))
        s.let_go("sign.C")
        expect(s.until(lambda: s.has("in.C")), "C got the lock in the end")
        expect(len(lines(s, "sign.C.mk")) == 2, "C found its lock gone and made it again: %d makes" % len(lines(s, "sign.C.mk")))
        expect(len(names(s) or []) == 1 and names(s)[0].startswith("o.%s." % s.pid("in.C")), "C holds a lock with its name: %r" % names(s))
        s.let_go("out.C")
        expect(s.end(c)[0] == 0 and names(s) is None, "C released the lock: %r" % names(s))
        notes.append("C made the lock again")
    finally:
        done(s, "sign.C")
    s = Scene(r, "signing-meanwhile")
    (s.gd / "uak-agents.active").write_text("1 a x\n2 b y\n", encoding="utf-8")
    try:
        c = held(s, "C", sign="sign.C")
        expect(s.until(lambda: len(lines(s, "sign.C.mk")) == 1), "C never stopped between making the lock and its name")
        s.let_go("go")
        w = s.waiter()
        expect(s.until(lambda: w.poll() is not None or len(s.looks()) >= 4), "the waiter never looked at C's lock")
        (s.d / "go").unlink()
        n = -1
        while n != len(s.looks()) and w.poll() is None:  # stopped: its last look read the empty lock and is not judged yet
            n = len(s.looks())
            time.sleep(1.5)
        expect(w.poll() is None and s.looks()[-1] == "", "the waiter stopped at a look at the empty lock: %r" % s.looks()[-3:])
        s.let_go("sign.C")
        expect(s.until(lambda: s.has("in.C")), "C signed its lock")
        age(s, OLD)
        s.let_go("go")
        expect(s.until(lambda: w.poll() is not None or len(s.looks()) >= n + 3), "the waiter never looked again")
        expect(w.poll() is None and len(names(s) or []) == 1, "the waiter judged the lock empty and old, and removed it after C "
                                                             "had written its name in it: the step must fail on a lock that is no "
                                                             "longer empty (lock %r)" % names(s))
        expect(s.looks()[n:] and set(s.looks()[n:]) == {s.pid("in.C")}, "it looked again and found C: %r" % s.looks()[n - 1:])
        s.let_go("out.C")
        expect(s.end(c)[0] == 0, "C released the lock")
        code, out = s.end(w)
        expect(code == 0 and len(s.reservations()) == 1 and names(s) is None, "the waiter got in after C: %d %r %s"
               % (code, s.reservations(), out[-300:]))
        notes.append("an old lock signed meanwhile was not removed")
    finally:
        done(s, "sign.C")
    return ", ".join(notes)


def a_number_given_to_another_process_is_dead(r):
    """A holds the lock and leaves; Q, started later, is alive. A lock whose file names Q's number with A's start is
    the file of a dead holder whose number was given to Q: broken at once. With Q's own start it is Q's: waited for."""
    s = Scene(r, "reused")
    q = Scene(r, "reused-q")
    (s.gd / "uak-agents.active").write_text("1 a x\n2 b y\n3 c z\n", encoding="utf-8")
    try:
        a = s.holder("A")
        expect(s.until(lambda: s.has("in.A")), "holder A never got the lock")
        fa = names(s)[0].split(".")
        expect(fa[1] == s.pid("in.A"), "A's file carries its number: %r" % fa)
        expect(len(fa) == (4 if STAMPED else 3) and fa[-1] != "", "A's file %s when its process started: %r"
               % ("carries" if STAMPED else "does not carry (the system cannot tell)", fa))
        s.let_go("out.A")
        expect(s.end(a)[0] == 0 and names(s) is None, "A released the lock")
        time.sleep(1.2 if sys.platform == "darwin" else 0.2)  # ps -o lstart= counts whole seconds
        qp = q.holder("Q")
        expect(q.until(lambda: q.has("in.Q")), "Q never got its lock")
        fq = names(q)[0].split(".")
        expect(fq[1] == q.pid("in.Q"), "Q's file carries its number: %r" % fq)
        if STAMPED:
            expect(fq[3] != fa[3], "Q started after A: %r %r" % (fa, fq))
        lock(s).mkdir()
        (lock(s) / ("o.%s.4242.%s" % (fq[1], fa[3] if STAMPED else "1"))).write_text("", encoding="utf-8")
        s.let_go("go")
        w = s.waiter()
        if STAMPED:
            code, out = s.end(w)
            expect(code == 0, "a holder whose number now belongs to a process started later is dead: the launch broke its "
                              "lock and got in: %d %s" % (code, out.strip()[-300:]))
            expect(s.looks() == [fq[1]], "at once, at its first look: %r" % s.looks())
            expect(len(s.reservations()) == 2 and names(s) is None, "it counted and left no lock: %r %r" % (s.reservations(), names(s)))
            lock(s).mkdir()
            (lock(s) / ("o.%s.4343.%s" % (fq[1], fq[3]))).write_text("", encoding="utf-8")
            w = s.waiter()
        expect(s.until(lambda: w.poll() is not None or len(s.looks()) >= 4 + (1 if STAMPED else 0)), "the launch never looked again")
        expect(w.poll() is None, "a live holder (its number, %s) is waited for, never broken: %s"
               % ("its own start" if STAMPED else "no start read here", s.end(w, 5)[1][-300:] if w.poll() is not None else ""))
        q.let_go("out.Q")
        expect(q.end(qp)[0] == 0, "Q left")
        code, out = s.end(w)
        expect(code == 0 and names(s) is None, "once Q's process is gone its lock is broken: %d %r %s" % (code, names(s), out[-300:]))
        return "start read: %s" % ("yes, " + " ".join(fq[3:]) if STAMPED else "no (%s): number only" % sys.platform)
    finally:
        q.let_go("out.Q")
        q.close()
        s.close()


def the_name_must_be_removed_first(r):
    """W reads dead A and stops; B breaks A's lock and leaves; C makes the lock and is held before writing its name.
    W goes on: A is dead but its rm of A's name fails (gone): it must not remove the lock, which is C's now."""
    s = Scene(r, "rmfirst")
    (s.gd / "uak-agents.active").write_text("1 a x\n2 b y\n3 c z\n", encoding="utf-8")
    try:
        a = s.holder("A", die=True)
        expect(s.until(lambda: s.has("in.A")), "holder A never got the lock")
        expect(s.end(a)[0] != 0 and names(s), "A was killed holding the lock: %r" % names(s))
        w = s.waiter()
        expect(s.until(lambda: len(s.looks()) >= 1), "the waiter never looked at the lock")
        expect(s.looks() == [s.pid("in.A")], "the waiter read dead A: %r" % s.looks())
        code, out = s.end(s.waiter(pause=False))
        expect(code == 0 and names(s) is None, "launch B broke A's lock, counted and left: %d %r %s" % (code, names(s), out[-300:]))
        c = held(s, "C", sign="sign.C")
        expect(s.until(lambda: len(lines(s, "sign.C.mk")) == 1), "C never stopped between making the lock and its name")
        s.let_go("go")
        expect(s.until(lambda: w.poll() is not None or len(s.looks()) >= 5), "the waiter never looked again")
        expect(w.poll() is None and names(s) == [], "the waiter, whose rm of dead A's name failed, removed the lock anyway: it "
                                                    "was C's, being signed (lock %r): %s"
               % (names(s), s.end(w, 5)[1][-300:] if w.poll() is not None else ""))
        s.let_go("sign.C")
        expect(s.until(lambda: s.has("in.C")), "C signed its lock")
        expect(len(lines(s, "sign.C.mk")) == 1 and len(names(s) or []) == 1, "in the lock it made: %r" % names(s))
        time.sleep(0.3)
        expect(w.poll() is None, "the waiter waits for C")
        s.let_go("out.C")
        expect(s.end(c)[0] == 0, "C released the lock")
        code, out = s.end(w)
        expect(code == 0 and len(s.reservations()) == 1 and names(s) is None, "the waiter got in after C: %d %r %s"
               % (code, s.reservations(), out[-300:]))
        return "the waiter waited for C (%d looks)" % len(s.looks())
    finally:
        done(s, "sign.C")


TESTS += [an_empty_lock_is_taken_again, a_lock_being_signed_is_never_removed, a_number_given_to_another_process_is_dead,
          the_name_must_be_removed_first]


# UAK-284, the cap without an exclusive mkdir. The Rust coreutils' mkdir (uutils up to 0.10: Ubuntu 26.04, the CI
# runners) looks for the path, then calls mkdir(2), and exits 0 when that failed but the path is a directory by then:
# two launchers can both "make" the lock (CI: "round 14: 6 allowed, 2 reservations kept, cap 4"; "8 allowed, 4 kept").
# The shim below is that mkdir, first on the launchers' PATH, on every system; with UAK_TEST_MKDIR_GATE=FILE it stops
# after its look (a line in FILE.at) until FILE exists, so that a case can let two launchers past the look at once;
# with UAK_TEST_MKDIR_DELAY=SECONDS it sleeps that long after its look (a launcher descheduled between the two steps).
SHIM = """#!/bin/sh
case "$#:$1" in 1:-*|1:) exec "@REAL@" "$@";; 1:*) ;; *) exec "@REAL@" "$@";; esac
if [ -e "$1" ]; then printf "mkdir: cannot create directory '%s': File exists\\n" "$1" >&2; exit 1; fi
if [ -n "${UAK_TEST_MKDIR_GATE:-}" ]; then
  printf '%s\\n' "$$" >> "$UAK_TEST_MKDIR_GATE.at"; j=0
  while [ ! -e "$UAK_TEST_MKDIR_GATE" ] && [ "$j" -lt 600 ]; do j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1; done
fi
[ -z "${UAK_TEST_MKDIR_DELAY:-}" ] || sleep "$UAK_TEST_MKDIR_DELAY"
"@REAL@" "$1" 2>/dev/null || [ -d "$1" ]
"""


def shim(r, where):
    """The command that runs bash with the non-exclusive mkdir first on PATH; checked: bash runs it, and it refuses a
    path that exists. PATH is set inside bash: Git for Windows' bash.exe puts its own /usr/bin first in PATH, so a PATH
    given to it from outside never wins (CI, windows (1), run 47250694364: the probe found /usr/bin/mkdir)."""
    d = where / "mkdir-shim"
    d.mkdir()
    real = subprocess.run([r.bash, "-c", "command -v mkdir"], env=env_of(r), capture_output=True, text=True, timeout=60).stdout.strip()
    expect(real.startswith("/"), "the real mkdir is found: %r" % real)
    p = d / "mkdir"
    p.write_text(SHIM.replace("@REAL@", real), encoding="utf-8", newline="\n")
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    pre = [r.bash, "-c", 'PATH="$(cygpath -u "$1" 2>/dev/null || printf "%s" "$1"):$PATH"; shift; exec "$BASH" "$@"', "shim", d.as_posix()]
    probe = where / "probe"
    out = subprocess.run(pre + ["-c", 'command -v mkdir; mkdir "$1" && echo made; mkdir "$1" || echo refused; mkdir -p "$1/a/b" && echo deep',
                                "probe", probe.as_posix()], env=env_of(r), capture_output=True, text=True, timeout=60).stdout.splitlines()
    expect(out[:1] == [d.as_posix() + "/mkdir"] or (out[:1] and out[0].endswith("mkdir-shim/mkdir")), "bash runs the shim: %r" % out)
    expect(out[1:] == ["made", "refused", "deep"] and (probe / "a/b").is_dir(), "the shim makes, refuses and passes -p on: %r" % out)
    return pre


def two_makers_leave_one_holder(r):
    """A and B both pass the shim's look while there is no lock, then both "make" it (mkdir answers 0 to both); both
    write their names and are held there. Let go at once: the name that comes first holds, without making the lock
    again; the other takes its name out and waits; it gets in after the first leaves; no lock is left."""
    s = Scene(r, "twomakers")
    try:
        pre, env = shim(r, s.d), {"UAK_TEST_MKDIR_GATE": (s.d / "gate").as_posix()}
        for n in ("A", "B"):
            s.let_go("sign." + n)
            s.let_go("sign.%s.in.hold" % n)
        ps = {n: held(s, n, sign="sign." + n, env=env, pre=pre) for n in ("A", "B")}
        expect(s.until(lambda: len(lines(s, "gate.at")) == 2), "both launchers looked for the lock and found none: %r" % lines(s, "gate.at"))
        s.let_go("gate")
        both = lambda: all(len(lines(s, "sign.%s.in" % n)) == 1 for n in ("A", "B"))
        expect(s.until(lambda: both() or (s.has("in.A") and s.has("in.B"))), "both launchers made the lock and wrote their names: %r"
               % [lines(s, "sign.%s.%s" % (n, k)) for n in ("A", "B") for k in ("mk", "in")])
        expect(not (s.has("in.A") and s.has("in.B")), "two launchers hold the lock at once: mkdir answered 0 to both and both "
                                                      "counted: %r" % names(s))
        expect([len(lines(s, "sign.%s.mk" % n)) for n in ("A", "B")] == [1, 1], "mkdir answered 0 to both")
        nm = {n: lines(s, "sign.%s.in" % n)[0] for n in ("A", "B")}
        expect(names(s) == sorted(nm.values()), "both names are in the one lock: %r" % names(s))
        win, lose = sorted(("A", "B"), key=lambda n: key(nm[n]))
        started = time.monotonic()
        for n in ("A", "B"):
            (s.d / ("sign.%s.in.hold" % n)).unlink()
        expect(s.until(lambda: s.has("in.A") or s.has("in.B"), 10), "neither launcher got the lock: both took their names out "
                                                                       "(lock %r)" % names(s))
        took = time.monotonic() - started
        time.sleep(0.5)
        expect(not (s.has("in." + win) and s.has("in." + lose)), "two launchers hold the lock at once: %r" % names(s))
        expect(s.has("in." + win), "the name that comes first holds (%s), not the later %s: %r" % (nm[win], nm[lose], names(s)))
        expect(took < 5, "at once, not after %.1fs (the two waited for each other until one gave up at the bound)" % took)
        expect(len(lines(s, "sign.%s.mk" % win)) == 1, "it holds without making the lock again: %r" % lines(s, "sign.%s.mk" % win))
        expect(lines(s, "sign.%s.saw" % lose)[:1] == ["off"], "the other took its name out: %r" % lines(s, "sign.%s.saw" % lose))
        expect(names(s) == [nm[win]] and ps[lose].poll() is None, "the other waits, its name out: %r" % names(s))
        s.let_go("out." + win)
        expect(s.end(ps[win])[0] == 0, "the first released the lock")
        expect(s.until(lambda: s.has("in." + lose)), "the other got the lock after it: %r" % names(s))
        expect(names(s) == [nm[lose]], "alone: %r" % names(s))
        s.let_go("out." + lose)
        expect(s.end(ps[lose])[0] == 0 and names(s) is None, "it released the lock and no lock is left: %r" % names(s))
        return "%s held in %.2fs, %s after it" % (win, took, lose)
    finally:
        done(s, "gate", "out.A", "out.B", "sign.A", "sign.B")


def the_last_name_out_removes_the_lock(r):
    """H and X both "make" the lock; H writes its name first and holds; X writes its name beside H's, reads it, and is
    held there (X's name comes later: it will take it out). H leaves: its rmdir fails, X's name is in. X goes on and
    takes its name out: the lock is empty, and only X can remove it, at once; else every launch waits for it."""
    s = Scene(r, "lastout")
    try:
        pre, env = shim(r, s.d), {"UAK_TEST_MKDIR_GATE": (s.d / "gate").as_posix()}
        ps = [held(s, n, sign="sign." + n, env=env, pre=pre) for n in ("P", "Q")]
        expect(s.until(lambda: len(lines(s, "gate.at")) == 2), "both launchers looked for the lock and found none")
        s.let_go("gate")
        expect(s.until(lambda: all(lines(s, "sign.%s.mk" % n) for n in ("P", "Q"))), "both made the lock and stopped before "
                                                                                     "their names: %r" % names(s))
        h, x = sorted(("P", "Q"), key=lambda n: int(lines(s, "sign.%s.mk" % n)[0]))  # the smaller number comes first
        s.let_go("sign." + h)
        expect(s.until(lambda: s.has("in." + h)), "H wrote its name and holds the lock")
        s.let_go("sign.%s.saw.hold" % x)
        s.let_go("sign." + x)
        expect(s.until(lambda: lines(s, "sign.%s.saw" % x)), "X wrote its name beside H's and read it: %r" % names(s))
        expect(lines(s, "sign.%s.saw" % x) == ["off"] and len(names(s)) == 2, "X comes later and will take its name out: %r %r"
               % (lines(s, "sign.%s.saw" % x), names(s)))
        s.let_go("out." + h)
        expect(s.end(ps[("P", "Q").index(h)])[0] == 0, "H left")
        expect(len(names(s) or []) == 1, "H's rmdir failed: X's name is in the lock: %r" % names(s))
        started = time.monotonic()
        (s.d / ("sign.%s.saw.hold" % x)).unlink()
        expect(s.until(lambda: s.has("in." + x), 5), "X took its name out and got the lock at once; else the empty lock is left "
                                                    "and waited for (lock %r, X's looks %r)" % (names(s), lines(s, "sign.%s.at" % x)))
        took = time.monotonic() - started
        expect(len(lines(s, "sign.%s.mk" % x)) == 2, "X removed the empty lock and made it again: %r" % lines(s, "sign.%s.mk" % x))
        s.let_go("out." + x)
        expect(s.end(ps[("P", "Q").index(x)])[0] == 0 and names(s) is None, "X released the lock, none is left: %r" % names(s))
        return "X in %.2fs" % took
    finally:
        done(s, "gate", "out.P", "out.Q", "sign.P", "sign.Q")


def twelve_launches_without_an_exclusive_mkdir(r):
    """The stress of twelve_launches_keep_the_cap, the launches' mkdir the shim's: never more than four allowed, as many
    reservations kept as launches allowed, exactly four allowed in each round (a launch refused at the bound in a round
    that let fewer through could have run: the empty lock of a mutual back-off), no lock left."""
    t, gd = repo(r, "stress-shim")
    sig = r.scratch / "stress-shim-signals"
    sig.mkdir()
    pre = shim(r, sig)
    (sig / "go").write_text("", encoding="utf-8")
    g = str(r.package / ".uak/bin/guard")
    rounds, bad, most_looks, waited, blocked, two = 5 if os.name == "nt" else 20, [], 0, 0.0, 0, 0  # a Windows round: ~15 s

    def launch(k, i, start):
        pause = sig / ("go.%d.%d" % (k, i))
        pause.write_text("", encoding="utf-8")
        payload = json.dumps({"tool_name": "Agent", "session_id": "r%d-%d" % (k, i), "tool_input": {"subagent_type": "uak-scout"}})
        start.wait(30)
        t0 = time.monotonic()
        p = subprocess.run(pre + [g, "agent"], input=payload, capture_output=True, text=True, errors="replace", cwd=str(t),
                           env=env_of(r, {"UAK_TEST_LOCK_PAUSE": pause.as_posix(), "UAK_TEST_MKDIR_DELAY": "0.05"}), timeout=120)
        at, saw = sig / ("go.%d.%d.at" % (k, i)), sig / ("go.%d.%d.saw" % (k, i))
        looks = len(at.read_text(encoding="utf-8").splitlines()) if at.exists() else 0
        return p.returncode, p.stderr, looks, time.monotonic() - t0, saw.exists()

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for k in range(rounds):
            for f in ("uak-agents.active", "uak-agents.log"):
                (gd / f).unlink() if (gd / f).exists() else None
            start = threading.Barrier(12)
            got = list(pool.map(lambda i: launch(k, i, start), range(12)))
            allowed = sum(1 for c, _, _, _, _ in got if c == 0)
            kept = len((gd / "uak-agents.active").read_text(encoding="utf-8").splitlines()) if (gd / "uak-agents.active").exists() else 0
            for c, err, looks, took, saw in got:
                most_looks, waited, two = max(most_looks, looks), max(waited, took), two + saw
                if c not in (0, 2) or (c == 2 and "running" not in err and "being counted" not in err):
                    bad.append("round %d: exit %d %s" % (k, c, err.strip()[-300:]))
                blocked += c == 2 and "being counted" in err
            if allowed != 4 or kept != allowed or (gd / "uak-agents.lock").exists():
                bad.append("round %d: %d allowed, %d reservations kept, cap 4, lock left %s" % (k, allowed, kept, (gd / "uak-agents.lock").exists()))
    note = ("%d rounds, %d launches found another name beside theirs, at most %d looks, longest launch %.1fs, %d blocked at the bound"
            % (rounds, two, most_looks, waited, blocked))
    expect(not bad, "; ".join(bad[:6]) + " (" + note + ")")
    expect(most_looks <= LOOKS, "a launch looked at the lock %d times (the bound is %d)" % (most_looks, LOOKS))
    return note


TESTS += [two_makers_leave_one_holder, the_last_name_out_removes_the_lock, twelve_launches_without_an_exclusive_mkdir]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-alr-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, selected))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("AGENTS_LOCK_RACE_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
