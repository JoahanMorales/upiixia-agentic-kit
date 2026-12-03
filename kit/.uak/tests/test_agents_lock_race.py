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
Why (CI run 46928023905, job 143628472427, 2026-12-02): "parallel launches respect the cap: 8 allowed, 4 active, cap 4";
it was listed as a test that fails by chance. Holders A and C run the function itself, taken from the guard under test
(they must hold the lock for as long as the test says); the waiter and the launches are the real guard.
Run: python3 kit/.uak/tests/test_agents_lock_race.py [--case NAME] [--package KIT]."""
import argparse
import concurrent.futures
import json
import os
import subprocess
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
    return "\n".join(lines[start:end + 1])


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
    rounds, bad, most_looks, waited, blocked = 20, [], 0, 0.0, 0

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
    expect(not bad, "; ".join(bad[:6]))
    expect(most_looks <= LOOKS, "a launch looked at the lock %d times (the bound is %d)" % (most_looks, LOOKS))
    return "%d rounds, at most %d looks, longest launch %.1fs, %d blocked at the bound" % (rounds, most_looks, waited, blocked)


TESTS = [a_live_lock_is_never_moved_away, a_dead_holders_lock_is_broken, twelve_launches_keep_the_cap]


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
