#!/usr/bin/env python3
"""UAK-416: of runs of scripts/codex_proof.py started together over a stale lock exactly one goes on, and what a killed
run left in the person's Codex config.toml is put right by the next run.

Codex is never started and the real ~/.codex never read: every run has a HOME and CODEX_HOME of its own in this test's
scratch folder and the stand-in `codex` of test_codex_config_truth.py first on PATH. Only processes this test started
are ever stopped. No text of a config.toml may appear in what a run prints (SECRET below is in every one of them)."""
import argparse
import contextlib
import inspect
import io
import os
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from test_codex_config_truth import (CONFIG_BEFORE, ProofRun, Skip, brief, can_symlink, clean_up, file_state,
                                     gone_within, load_scripts, runner_copy)
from test_hack import Runner, expect, resolve_binary

SECRET = b"notes-server"  # in CONFIG_BEFORE: a line of the person's own that no run may print
DEAD = "uak-codex-proof-ab12_x9z"  # what tempfile.mkdtemp makes of the runner's prefix


def entry(folder):
    return ("\n[projects.'%s']\ntrust_level = \"trusted\"\n" % folder).encode("utf-8")


def dead_pid():
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    return gone.pid


def make_lock(folder, owner, age=0):
    lock = Path(folder) / ".lock"
    lock.mkdir(parents=True)
    if owner is not None:
        (lock / "owner").write_text(owner, encoding="ascii")
    if age:
        os.utime(str(lock), (time.time() - age, time.time() - age))
    return lock


# One worker plays many starts: it answers each round and stays alive, so the round's winner holds its lock meanwhile.
WORKER = '''import sys, time, traceback
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import codex_proof
print("ready", flush=True)
for line in sys.stdin:
    at, folder = line.rstrip("\\n").split(" ", 1)
    while time.time() < float(at):
        pass
    try:
        lock, holder = codex_proof.take_lock(folder)
        print("won" if lock is not None else "held %d" % holder[0] if holder else "none", flush=True)
    except BaseException:
        print("traceback " + traceback.format_exc().replace("\\n", " | "), flush=True)
'''


def rounds(r, count, starts, label):
    """COUNT rounds of STARTS runs released at one instant over a stale lock; the rounds that did not end with one winner."""
    script = r.scratch / "lock-worker.py"
    script.write_text(WORKER, encoding="utf-8")
    scripts = str(r.package.parent / "scripts")
    workers = [subprocess.Popen([sys.executable, str(script), scripts], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                universal_newlines=True) for _ in range(starts)]
    # A worker that never answers must not hang the test: every worker is ended at the bound, and its answer is then "".
    bound = threading.Timer(120, lambda: [w.kill() for w in workers])
    bound.start()
    gone, bad = dead_pid(), []
    now = int(time.time())
    kinds = [("%d %d\n" % (gone, now), 0), ("%d %d\n" % (os.getpid(), 10 ** 20), 0), ("", 300), (str(gone), 300), (None, 300)]
    try:
        for w in workers:
            expect(w.stdout.readline() == "ready\n", "a worker starts")
        for n in range(count):
            folder = r.scratch / label / str(n)
            owner, age = kinds[n % len(kinds)]
            make_lock(folder, owner, age)
            at = time.time() + 0.01
            for w in workers:
                w.stdin.write("%r %s\n" % (at, folder))
                w.stdin.flush()
            answers = [w.stdout.readline().strip() for w in workers]
            winner = [w.pid for w, a in zip(workers, answers) if a == "won"]
            if len(winner) != 1 or not all(a in ("won", "held %d" % winner[0]) for a in answers):
                bad.append((n, answers))
    finally:
        bound.cancel()
        for w in workers:
            w.stdin.close()
            try:
                w.wait(timeout=10)
            except subprocess.TimeoutExpired:
                w.kill()
                w.wait()
            w.stdout.close()
    return bad


def one_winner_of_four_over_a_stale_lock(r):
    """The interleaving that lost a lock, step by step; then 60 rounds of 4 and 200 of 8 for the ones nobody thought of."""
    mod, _ = load_scripts(r.package)
    folder = r.scratch / "lock-steps"
    make_lock(folder, "%d %d\n" % (dead_pid(), int(time.time())))
    real, first, paused, go = mod.lock_holder, [], threading.Event(), threading.Event()
    got = []

    def slow(*args, **kwargs):
        answer = real(*args, **kwargs)
        if threading.current_thread().name == "slow" and not first and answer is None:
            first.append(1)
            paused.set()  # it has judged the lock stale and has not touched it yet
            go.wait(1.0)
        return answer
    mod.lock_holder = slow
    try:
        a = threading.Thread(target=lambda: got.append(mod.take_lock(folder)[0]), name="slow")
        b = threading.Thread(target=lambda: got.append(mod.take_lock(folder)[0]), name="quick")
        a.start()
        expect(paused.wait(10), "the slow run reads the stale lock")
        b.start()
        b.join(0.5)
        go.set()
        a.join(30)
        b.join(30)
    finally:
        mod.lock_holder = real
    expect(len(got) == 2 and sum(1 for x in got if x is not None) == 1,
           "a lock taken between another run's look and its take-over stays taken: winners %d of %s" % (
               sum(1 for x in got if x is not None), got))
    started = time.monotonic()
    for count, starts in ((60, 4), (200, 8)):
        bad = rounds(r, count, starts, "rounds-%d" % starts)
        expect(not bad, "%d of %d rounds of %d did not end with one winner: %s" % (len(bad), count, starts, str(bad[:3])[:1500]))
    took = time.monotonic() - started
    expect(took < 120, "the rounds are bounded in time: %.1fs" % took)
    return "60 x 4 and 200 x 8 in %.1fs" % took


def a_garbage_start_time_is_stale(r):
    """An owner file nobody can hold: the lock is taken over, with no traceback. One a live run may hold is not."""
    mod, _ = load_scripts(r.package)
    me, now = os.getpid(), int(time.time())
    stale = [("far future", "%d %d\n" % (me, 10 ** 20)), ("two minutes ahead", "%d %d\n" % (me, now + 120)),
             ("before 1970", "%d -5\n" % me), ("a pid too big", "%d %d\n" % (10 ** 30, now)), ("pid 0", "0 %d\n" % now),
             ("too old", "%d %d\n" % (me, now - mod.LOCK_STALE - 60)),
             ("the pid used again by another program", "%d %d another-birth\n" % (me, now))]
    for n, (label, owner) in enumerate(stale):
        if "again" in label and os.name == "nt":
            continue  # no birth mark on Windows: a process id used again reads as a live run there
        lock = make_lock(r.scratch / "garbage" / str(n), owner)
        try:
            holder = mod.lock_holder(lock)
        except Exception as exc:  # noqa: BLE001 - the red of this case
            raise AssertionError("%s: %s" % (label, type(exc).__name__))
        expect(holder is None, "%s: stale, not held by %s" % (label, holder))
        expect(mod.take_lock(lock.parent)[0] is not None, "%s: taken over" % label)
        expect(mod.lock_holder(lock)[0] == me, "%s: and then held by this process" % label)
    held = make_lock(r.scratch / "garbage" / "held", "%d %d\n" % (me, now + 5))
    expect(mod.lock_holder(held) == (me, now + 5), "a clock a few seconds apart is a live run")
    fresh = make_lock(r.scratch / "garbage" / "fresh", None)
    expect(mod.lock_holder(fresh) is not None, "a lock being made right now is held")
    ahead = make_lock(r.scratch / "garbage" / "ahead", None, age=-3600)
    expect(mod.lock_holder(ahead) is None, "a lock without owner dated an hour ahead is stale")
    real = mod.os.kill

    def denied(pid, sig):
        raise PermissionError(1, "another user's process")
    if os.name != "nt":
        mod.os.kill = denied
        try:
            expect(mod.lock_holder(held) is not None, "a process of another user is alive")
        finally:
            mod.os.kill = real
    run = ProofRun(r, "garbage-run", write="replace")
    make_lock(run.home / "uak-codex-proof", "%d %d\n" % (me, 10 ** 20))
    run.start()
    run.finish()
    expect("Traceback" not in run.out, "a run over it prints no traceback:\n" + run.out[-1500:])
    run.check_left_as_before(0, "restored")
    # A disk that takes no owner file: a new lock is not left behind, a stale one keeps what it holds.
    replace = mod.os.replace

    def full(_a, _b):
        raise OSError(28, "no space left")
    new, old = r.scratch / "garbage" / "full-new", make_lock(r.scratch / "garbage" / "full-old", "%d %d\n" % (dead_pid(), now))
    mod.os.replace = full
    try:
        expect(mod.take_lock(new) == (None, None) and list(new.iterdir()) == [], "a full disk: no lock, none left")
        expect(mod.take_lock(old.parent) == (None, (-1, 0)) and (old / "owner").exists(), "a full disk: the stale lock stays")
    finally:
        mod.os.replace = replace
    # Where no file lock can be had, a stale lock is never taken over by guess: the person is told what to delete.
    if os.name != "nt":
        import fcntl
        flock = fcntl.flock

        def no_locks(_fd, _op):
            raise OSError(95, "not supported")
        fcntl.flock = no_locks
        try:
            lock = make_lock(r.scratch / "garbage" / "nolocks", "%d %d\n" % (dead_pid(), now))
            before = (lock / "owner").read_bytes()
            expect(mod.take_lock(lock.parent) == (None, (-1, 0)), "no file locks: a stale lock is refused")
            expect((lock / "owner").read_bytes() == before, "no file locks: and left alone")
            expect(mod.take_lock(r.scratch / "garbage" / "nolocks-new")[0] is not None, "no file locks: a free lock is taken")
        finally:
            fcntl.flock = flock
    return "%d owner files" % len(stale)


def again(run, label):
    """A second run in the same HOME as RUN, with a temp folder of its own."""
    nxt = ProofRun(run.r, label, write="replace")
    nxt.home, nxt.cfg, nxt.target = run.home, run.cfg, run.target
    nxt.shape, nxt.before, nxt.target_before = run.shape, run.before, run.target_before
    nxt.env.update(HOME=run.env["HOME"], USERPROFILE=run.env["HOME"], CODEX_HOME=run.env["CODEX_HOME"])
    return nxt


SAID = "An earlier run of this command was killed"


def a_killed_runs_trust_entry_is_cleared(r):
    """The next run removes it, says so in one line, and leaves everything of the person's."""
    own = r.scratch / "mine" / "uak-codex-proof-notes"  # a folder of the person's own with a name like the runner's
    own.mkdir(parents=True)
    more = (b"# a comment of mine\n[projects.'/home/me/work']\ntrust_level = \"trusted\"\n\n[tui]\ntheme = \"x\"\n"
            b"note = '''\n[projects.'/tmp/" + DEAD.encode() + b"/project']\ntrust_level = \"trusted\"\n[x]\n'''\n" + entry(own.as_posix()))
    hook = ("\n[hooks.state.\"/tmp/%s/project/.codex/hooks.json:stop:0:0\"]\ntrusted_hash = \"sha256:00\"\n" % DEAD).encode()
    windows = ("\n[projects.\"C:\\\\Temp\\\\%s\\\\project\"]\ntrust_level = \"trusted\"\n" % DEAD).encode()
    kept = ("\n[projects.'/tmp/%s/other']\ntrust_level = \"trusted\"\nmine = 1\n" % DEAD).encode()
    dead = entry("/tmp/%s/project" % DEAD)
    cases = [("end", CONFIG_BEFORE + dead, CONFIG_BEFORE), ("middle", CONFIG_BEFORE + dead + b"\n" + more, CONFIG_BEFORE + b"\n" + more),
             ("hook-and-windows", CONFIG_BEFORE + dead + hook + windows + more, CONFIG_BEFORE + more),
             ("crlf", (CONFIG_BEFORE + dead).replace(b"\n", b"\r\n"), CONFIG_BEFORE.replace(b"\n", b"\r\n")),
             ("own-key", CONFIG_BEFORE + kept, CONFIG_BEFORE + kept), ("nothing", CONFIG_BEFORE, CONFIG_BEFORE)]
    for label, data, want in cases:
        run = ProofRun(r, "dead-" + label, write="replace")
        run.cfg.write_bytes(data)
        run.start()
        run.finish()
        now = file_state(run.cfg)
        expect(now[2] == want, "%s: only the dead run's entry is gone (%d bytes, wanted %d)" % (label, len(now[2] or b""), len(want)))
        expect(now[3] == run.before[3], "%s: the mode is kept" % label)
        expect(run.out.count(SAID) == (1 if data != want else 0), "%s: said in one line, only when done:\n%s" % (label, run.out[-1500:]))
        expect(run.proc.returncode == 0 and SECRET.decode() not in run.out, "%s: passes, prints nothing of the file" % label)
    # A copy this version does not know (another version's, a damaged one) is not used, and stops nothing.
    for n, text in enumerate(('{"path": 1}', "[1]", "{")):
        run = ProofRun(r, "copy-%d" % n, write="replace")
        run.cfg.write_bytes(CONFIG_BEFORE + dead)
        (make_lock(run.home / "uak-codex-proof", "%d 1\n" % dead_pid()) / "config-before").write_text(text, encoding="ascii")
        run.start()
        run.finish()
        run.check_left_as_before(0, "restored")
    if os.name == "nt":
        return "entries by hand (a run killed inside codex exec: POSIX only)"
    # A run really killed inside codex exec, for each kind of config.toml; the next one puts back kind, bytes and mode.
    for shape in ("file", "symlink", "absent"):
        run = ProofRun(r, "killed-" + shape, shape=shape, mode="sleeps", write="replace")
        try:
            run.start()
            run.wait_for_codex(1)
            run.proc.kill()
            run.finish()
        finally:
            clean_up(r, run.pids, [run.proc] if run.proc else [])
        expect(not gone_within(run.pids, 3), "%s: the stand-in is gone" % shape)
        expect(DEAD[:16].encode() in run.cfg.read_bytes(), "%s: the killed run left its entry" % shape)
        nxt = again(run, "after-" + shape)
        nxt.start()
        nxt.finish()
        nxt.check_left_as_before(0, "restored")
        expect(nxt.out.count(SAID) == 1 and SECRET.decode() not in nxt.out, "%s: said once:\n%s" % (shape, nxt.out[-1500:]))
    # The next run has another CODEX_HOME: the killed run's file is put right all the same.
    run = ProofRun(r, "killed-elsewhere", mode="sleeps", write="replace")
    try:
        run.start()
        run.wait_for_codex(1)
        run.proc.kill()
        run.finish()
    finally:
        clean_up(r, run.pids, [run.proc] if run.proc else [])
    nxt = again(run, "after-elsewhere")
    nxt.env["CODEX_HOME"] = str(nxt.base / "other")
    (nxt.base / "other").mkdir()
    nxt.start()
    nxt.finish()
    expect(file_state(run.cfg) == run.before and nxt.proc.returncode == 0, "the killed run's own file is put right:\n" + nxt.out[-1500:])
    # The person edits the file after the kill: the entry goes, the edit stays.
    run = ProofRun(r, "killed-edited", mode="sleeps")
    try:
        run.start()
        run.wait_for_codex(1)
        run.proc.kill()
        run.finish()
    finally:
        clean_up(r, run.pids, [run.proc] if run.proc else [])
    run.cfg.write_bytes(b"# mine, later\n" + run.cfg.read_bytes())
    nxt = again(run, "after-edited")
    nxt.start()
    nxt.finish()
    expect(run.cfg.read_bytes() == b"# mine, later\n" + CONFIG_BEFORE, "an edit made after the kill stays, the entry goes")
    # A run that is older than the lock's rule but still alive keeps its entry.
    run = ProofRun(r, "older-alive", write="replace")
    run.cfg.write_bytes(CONFIG_BEFORE + dead)
    make_lock(run.home / "uak-codex-proof", "%d %d\n" % (os.getpid(), int(time.time()) - 13 * 3600))
    run.start()
    run.finish()
    expect(run.cfg.read_bytes() == CONFIG_BEFORE + dead and SAID not in run.out, "the entry of a run still alive is left")
    return "%d files, 3 kills, an edit after one, an older live run" % len(cases)


EDITS_STEP = '''"""A test step: codex exec, and another program (this step plays it) that changes config.toml: EDIT says how."""
import os
import subprocess
import sys


def run(proof, args):
    how, cfg = os.environ["EDIT"], str(proof.user_config)
    if how == "during":
        with open(cfg, "ab") as f:
            f.write(b"# by another program\\n")
    session = proof.codex_exec(proof.throwaway("project"), ["--trust", "--json"], "wait")
    proof.check("exec", session.returncode == 0, "ok", "exit-%d" % session.returncode, session.seconds)
    if how == "after":
        with open(cfg, "ab") as f:
            f.write(b"# by another program\\n")
    elif how == "deleted":
        os.remove(cfg)
    elif how == "stopped":
        code = ("import signal, sys, time\\n"
                "def late(*_a):\\n    open(sys.argv[1], 'ab').write(b'# late, by the run itself\\\\n')\\n    sys.exit(0)\\n"
                "signal.signal(signal.SIGTERM, late)\\nopen(sys.argv[1], 'ab').write(b'# by another program\\\\n')\\ntime.sleep(60)\\n")
        proof.run([sys.executable, "-c", code, cfg], timeout=2)
'''


def a_config_changed_by_another_program_is_left(r):
    """What the run did not write is not put back over: the file stays as it is and the block says it was left."""
    note = b"# by another program\n"
    hows = [("during", 1), ("after", 1), ("deleted", 0)] + ([] if os.name == "nt" else [("stopped", 1)])
    (runner_copy(r).parent / "codex_proof_steps/edits.py").write_text(EDITS_STEP, encoding="utf-8")
    for how, notes in hows:
        run = ProofRun(r, "edit-" + how, extra={"EDIT": how})
        run.argv[-1] = "edits"
        run.start()
        run.finish()
        now = file_state(run.cfg)
        data = now[2] or b""
        expect(data.count(note) == notes and (now[0] == "absent") == (how == "deleted"),
               "%s: the other program's change is still there: %s" % (how, brief(now)))
        if notes:
            expect(data.startswith(CONFIG_BEFORE) and now[3] == run.before[3] and b"[projects." in data,
                   "%s: the file is as it was found: %s" % (how, brief(now)))
        facts = run.facts()
        expect(facts.get("codex_config") == "left-changed-by-another", "%s: the block says it was left, not %s:\n%s" % (
            how, facts.get("codex_config"), run.out[-1500:]))
        expect("left as it is" in run.out and run.proc.returncode == 1, "%s: a sentence says so, exit 1:\n%s" % (how, run.out[-1500:]))
        expect(SECRET.decode() not in run.out and "by another program" not in run.out, "%s: nothing of the file is printed" % how)
        expect(not (run.home / "uak-codex-proof/.lock").exists(), "%s: the lock is gone" % how)
    mod, _ = load_scripts(r.package)
    # Only the mode changed, by someone else: also left.
    if os.name != "nt":
        run = ProofRun(r, "edit-mode")
        proof = mod.Proof("hang")
        proof.user_config, proof.user_config_before = run.cfg, mod.FileState(run.cfg)
        os.chmod(str(run.cfg), 0o640)
        mod.restore_user_config(proof)
        expect(stat.S_IMODE(os.stat(str(run.cfg)).st_mode) == 0o640, "a mode another program set is left")
    return "/".join(h for h, _n in hows)


def an_empty_codex_folder_the_run_made_is_removed(r):
    """No ~/.codex before, none after; one that was there, or that something else was put in, stays."""
    (runner_copy(r).parent / "codex_proof_steps/makes.py").write_text(
        "import os\n\n\ndef run(proof, args):\n    home = proof.user_config.parent\n    home.mkdir(exist_ok=True)\n"
        "    if os.environ['EDIT'] == 'file':\n        (home / 'auth.json').write_text('{}')\n"
        "    proof.codex_exec(proof.throwaway('project'), ['--trust', '--json'], 'wait')\n", encoding="utf-8")
    for label, there, how, stays in (("made", False, "none", False), ("was-there", True, "none", True), ("used", False, "file", True)):
        run = ProofRun(r, "folder-" + label, shape="absent", extra={"EDIT": how})
        if not there:
            run.cfg.parent.rmdir()
        run.argv[-1] = "makes"
        run.start()
        run.finish()
        expect(run.pids, "%s: codex exec ran:\n%s" % (label, run.out[-1500:]))
        expect(run.cfg.parent.is_dir() == stays and not run.cfg.exists(), "%s: ~/.codex %s:\n%s" % (
            label, "stays" if stays else "is gone", run.out[-1500:]))
    return "made, was there, used"


# One run without its step, that dies at the Nth write to the disk (KILL_AT): lock, copy, Codex's write, restore, release.
KILLED = '''import builtins, os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import codex_proof as m
at, folder, seen = int(sys.argv[2]), sys.argv[3], [0]
codex_replaces = os.replace  # Codex's own write, whole: not a step of the runner; os.rename onto a file fails on Windows


def step():
    seen[0] += 1
    if seen[0] == at:
        os._exit(9)


def wrap(name):
    real = getattr(os, name)

    def call(*args, **kwargs):
        step()
        return real(*args, **kwargs)
    setattr(os, name, call)


class Torn(object):
    def __init__(self, f):
        self.f = f

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.f.close()

    def write(self, data):
        self.f.write(data[:len(data) // 2])
        self.f.flush()
        step()
        self.f.write(data[len(data) // 2:])


def opened(path, mode="r", *args, **kwargs):
    if "w" not in mode:
        return builtins.open(path, mode, *args, **kwargs)
    step()
    return Torn(builtins.open(path, mode, *args, **kwargs))


def codex(cfg):
    cfg.parent.mkdir(exist_ok=True)
    old = cfg.read_bytes() if cfg.exists() else b""
    part = cfg.with_name("config.toml.part")
    part.write_bytes(old + sys.argv[4].encode())
    codex_replaces(str(part), str(cfg))


m.open = opened
for name in ("mkdir", "replace", "remove", "unlink", "rmdir", "symlink", "chmod", "fsync"):
    wrap(name)
proof = m.Proof("config")
lock, _holder = m.take_lock(folder)
assert lock is not None and m.restore_user_config(proof, lock)
proof.user_config_before = m.FileState(proof.user_config)
step()
codex(proof.user_config)
step()
m.restore_user_config(proof)
m.release_lock(lock)
print("END %d" % seen[0])
'''


def a_run_killed_at_any_step_is_put_right_by_the_next(r):
    """Killed before each write to the disk and in the middle of each: the next run leaves kind, link, bytes and mode."""
    mod, _ = load_scripts(r.package)
    expect("lock" in inspect.signature(mod.restore_user_config).parameters, "the restore keeps a copy in the lock's folder")
    script = r.scratch / "killed.py"
    script.write_text(KILLED, encoding="utf-8")
    notes = []
    saved = {k: os.environ.get(k) for k in ("CODEX_HOME", "HOME")}
    try:
        # entry: an earlier run's entry is there from the start, so the killed one dies while it removes that one too.
        for label in ["file", "entry", "absent", "no-folder"] + (["symlink"] if can_symlink(r.scratch) else []):
            shape = {"entry": "file", "no-folder": "absent"}.get(label, label)
            at = 0
            while True:
                at += 1
                expect(at < 80, "%s: a run has an end" % shape)
                run = ProofRun(r, "step-%s-%d" % (label, at), shape=shape)
                if label == "entry":
                    run.cfg.write_bytes(CONFIG_BEFORE + entry("/tmp/%s/earlier" % DEAD))
                elif label == "no-folder":
                    run.cfg.parent.rmdir()
                folder = run.home / "uak-codex-proof"
                done = subprocess.run([sys.executable, str(script), str(r.package.parent / "scripts"), str(at), str(folder),
                                       entry("/tmp/%s/project" % DEAD).decode()], env=run.env, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
                out = done.stdout.decode("utf-8", "replace")
                expect(done.returncode in (0, 9), "%s step %d: killed or ended, no error: %s" % (label, at, out[-1500:]))
                lock = folder / ".lock"
                if lock.is_dir():  # an owner file never written is waited for 60 s; here it is made that old
                    if os.name != "nt":
                        for left in lock.glob("config-*"):
                            expect(stat.S_IMODE(left.stat().st_mode) == 0o600, "%s step %d: the copy is the person's only" % (label, at))
                    os.utime(str(lock), (time.time() - 300, time.time() - 300))
                os.environ["CODEX_HOME"], os.environ["HOME"] = run.env["CODEX_HOME"], run.env["HOME"]
                proof = mod.Proof("config")
                taken, holder = mod.take_lock(folder)
                expect(taken is not None, "%s step %d: the next run takes the lock, not held by %s" % (label, at, holder))
                with contextlib.redirect_stdout(io.StringIO()) as said:
                    right = mod.restore_user_config(proof, taken)
                expect(right and SECRET.decode() not in said.getvalue(), "%s step %d: the next run puts it right" % (label, at))
                now = file_state(run.cfg)
                expect(now == run.before, "%s killed at step %d: config.toml is %s, not %s" % (label, at, brief(now), brief(run.before)))
                if run.target is not None:
                    expect(file_state(run.target) == run.target_before, "%s step %d: the link's target too" % (label, at))
                there = [p.name for p in run.cfg.parent.iterdir()] if run.cfg.parent.is_dir() else None
                expect(there == {"no-folder": None, "absent": []}.get(label, ["config.toml"]),
                       "%s step %d: ~/.codex is as before, not %s" % (label, at, there))
                proof.user_config_before = mod.FileState(proof.user_config)
                mod.restore_user_config(proof)
                expect(not (taken / "config-before").exists(), "%s step %d: no copy outlives a restore" % (label, at))
                mod.release_lock(taken)
                expect(list(folder.iterdir()) == [], "%s step %d: nothing is left: %s" % (label, at, list(folder.iterdir())))
                if done.returncode == 0:
                    break
            notes.append("%s %d" % (label, at - 1))
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return "steps: " + ", ".join(notes)


def a_copy_that_cannot_be_kept_stops_the_run(r):
    """No room for the copy: the run ends before Codex starts, with one sentence, and config.toml is untouched."""
    if os.name == "nt" or os.geteuid() == 0:
        raise Skip("a file its owner cannot write: POSIX, and not as root")
    run = ProofRun(r, "no-copy")
    run.cfg.write_bytes(CONFIG_BEFORE + entry("/tmp/%s/project" % DEAD))
    os.chmod(str(run.cfg), 0o400)
    before = file_state(run.cfg)
    run.start()
    run.finish()
    expect(run.proc.returncode == 4 and "could not be put right" in run.out and "Traceback" not in run.out,
           "exit 4 and one sentence: rc %d %s" % (run.proc.returncode, run.out[-1500:]))
    expect(not run.pids and file_state(run.cfg) == before, "codex never ran, the file is as it was")
    os.chmod(str(run.cfg), 0o600)
    nxt = again(run, "no-copy-next")
    nxt.start()
    nxt.finish()
    expect(nxt.proc.returncode == 0 and run.cfg.read_bytes() == CONFIG_BEFORE, "once it can be written the next run does it")
    expect(file_state(run.cfg)[3] == 0o600, "and the mode the person gave it since is kept")
    # A write that ends without an error and without its effect is not believed.
    mod, _ = load_scripts(r.package)
    run.cfg.write_bytes(CONFIG_BEFORE + entry("/tmp/%s/project" % DEAD))
    proof, put_back = mod.Proof("config"), mod.put_back
    proof.user_config, mod.put_back = run.cfg, lambda _path, _before: None
    try:
        expect(mod.restore_user_config(proof, mod.take_lock(r.scratch / "no-effect")[0]) is False, "an entry still there is not called gone")
    finally:
        mod.put_back = put_back
    return "read-only config.toml, a write without effect"


TESTS = [one_winner_of_four_over_a_stale_lock, a_garbage_start_time_is_stale, a_killed_runs_trust_entry_is_cleared,
         a_config_changed_by_another_program_is_left, an_empty_codex_folder_the_run_made_is_removed,
         a_run_killed_at_any_step_is_put_right_by_the_next, a_copy_that_cannot_be_kept_stops_the_run]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = skips = 0
    with tempfile.TemporaryDirectory(prefix="uak-codex-lock-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Skip as exc:
                skips += 1
                print("SKIP %s (%s)" % (test.__name__, exc))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
            sys.stdout.flush()
    print("CODEX_PROOF_LOCK_RESULT %s failed=%d skipped=%d" % ("PASS" if not fails else "FAIL", fails, skips))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
