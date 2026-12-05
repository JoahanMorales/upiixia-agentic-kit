#!/usr/bin/env python3
"""UAK-320: the trend and --json of `uak metrics`, the dashboard's data and `uak garden` show a lesson through the one cleaner.
Why (review of UAK-300, 2026-12-04): the trend printed a lesson's task raw (ESC and BEL reached the terminal), garden printed a
lesson's text raw, and metrics.load and dash.build read lessons with a decoding that turns a bad byte into U+FFFD (visible, so
never a `?`) and no clean at all. Every field of a lesson is planted BY HAND, as bytes (the kit's writers refuse such text):
ESC[31m, BEL, a bidi override, U+2028, bad UTF-8, a CR, and a 5,000-character value. Each test reads the WHOLE output."""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_metrics import T0, claims, put
from test_untrusted_clean import oracle, raw_left

LIB_REL = ".uak/bin/lib"
RLO, LS = b"\xe2\x80\xae", b"\xe2\x80\xa8"
# One value with all six: ESC[31m, BEL, a bidi override, U+2028, bad bytes (a lone FF, a lead byte cut short), a CR.
EVIL = b"ev\x1b[31mil\x07" + RLO + LS + b"\xff\xc3(\rend"
MARKS = (b"\x1b[31m", b"\x07", RLO, LS, b"\xff", b"\r")
CAUSE = b"c\x1b[31m\x07" + RLO + b"\xff\xc3(z"   # a reject cause: no white space or ';' (the record's grammar)
LONG = 5000


def shown(data, cap=1000):
    return oracle(data, cap)


def records():
    """The lessons as byte fields [n, epoch, who, task, paths, text] and how each is written (LF or CRLF)."""
    long_ = lambda ch, pre=b"": pre + ch * LONG
    return [
        ([b"1", b"1800000100", b"who-" + EVIL, b"TSK-" + EVIL, b"legacy/" + EVIL, b"txt " + EVIL], b"\n"),
        ([b"2", b"1800000200", long_(b"w"), long_(b"t"), long_(b"p", b"legacy/"), long_(b"x")], b"\n"),
        ([b"3", b"1800000300", b"who-" + EVIL, b"UAK-001", b"legacy/" + EVIL, b"txt " + EVIL], b"\n"),
        ([b"4", b"1800000400", b"agent-1", b"UAK-002", b"legacy/old.txt", b"an ordinary lesson about caches, kept as it is"], b"\r\n"),
        ([b"5" + b"\x1b[31m", b"1800000500\x1b[31m", b"who", b"UAK-002", b"legacy/n.txt", b"an id with a control in it"], b"\n"),
        ([b"6", b"1800000600", b"agent-2", b"UAK-005", b"legacy/old2.txt", b"a second ordinary lesson"], b"\n"),
    ]


def lines_bytes():
    return [b"- " + b" | ".join(f) + eol for f, eol in records()]


def check_planted(raw):
    """The values really are in the records, before any command reads them (a test of a clean that plants nothing proves nothing)."""
    got = {}
    for line in raw.split(b"\n"):
        if line.startswith(b"- "):
            f = line.rstrip(b"\r")[2:].split(b" | ")
            got[f[0]] = f
    expect(len(got) == 6, "six planted records: %r" % sorted(got))
    for n, idx in ((b"1", (2, 3, 4, 5)), (b"3", (2, 4, 5))):    # lesson 3's task is a real one: its cause is what is planted
        for i in idx:
            for m in MARKS:
                expect(m in got[n][i], "lesson %s field %d holds %r: %r" % (n, i, m, got[n][i]))
    for i in (2, 3, 4, 5):
        expect(len(got[b"2"][i]) >= LONG, "lesson 2 field %d is long" % i)
    expect(b"\x1b" in got[b"5\x1b[31m"][0], "lesson 5 has the control in its id")
    expect(b"\r\n" in raw, "one record ends in CRLF")


def plant_claims(tmp):
    """test_metrics' synthetic claims, with the lessons above and a reject cause that holds control bytes, as bytes."""
    c = claims(tmp)
    (c / "memory").mkdir(parents=True, exist_ok=True)
    raw = b"# Lessons\n\n" + b"".join(lines_bytes())
    (c / "memory" / "LESSONS.md").write_bytes(raw)
    check_planted(raw)
    wl = sorted((c / "worklog").glob("*UAK-001*"))[0]
    wl.write_bytes(wl.read_bytes() + b"- %d | REVIEW | r-1 | review; reject; SHA abcdef1234; reviewer r-1; cause " % (T0 + 4300) + CAUSE + b"\n")
    return c


def plant(r, f, lines):
    """Lines appended by hand to claims:memory/LESSONS.md (a clone of the fixture's remote), outside `uak learn`."""
    hand = f.base / "hand"
    if not hand.exists():
        r.g(f.base, "clone", "-q", "--branch", "claims", f.remote, hand)
        r.g(hand, "config", "user.name", "Hand")
        r.g(hand, "config", "user.email", "hand@example.invalid")
    r.g(hand, "pull", "-q", "origin", "claims")
    log = hand / "memory" / "LESSONS.md"
    log.parent.mkdir(exist_ok=True)
    log.write_bytes((log.read_bytes() if log.exists() else b"# Lessons\n\n") + b"".join(lines))
    r.g(hand, "add", "memory/LESSONS.md")
    r.g(hand, "commit", "-q", "-m", "planted by hand")
    r.g(hand, "push", "-q", "origin", "HEAD:claims")


def where_raw(whole):
    """The lines that hold a raw byte, each with its number, its column and its repr (the first five, 300 characters round it)."""
    out = []
    for n, line in enumerate(whole.split(b"\n"), 1):
        why = raw_left(line)
        if why:
            col = next((i for i, ch in enumerate(line) if ch < 32 or ch == 127), 0)
            out.append("line %d, byte %d (%s): %r" % (n, col, why, line[max(0, col - 150):col + 150]))
        if len(out) == 5:
            break
    return "\n".join(out) or "no single line holds it: %r" % whole[-500:]


def run_metrics(r, c, *args):
    env = dict(os.environ, UAK_METRICS_NOW=str(T0 + 3 * 86400))
    for k in ("UAK_REMOTE", "UAK_BASE"):
        env.pop(k, None)
    p = subprocess.run([r["bash"], str(r["pkg"] / "bin" / "metrics"), "--claims", str(c)] + list(args), cwd=str(c.parent), env=env,
                       capture_output=True, timeout=240)
    whole = p.stdout + b"\n" + p.stderr
    expect(p.returncode == 0, "metrics %s: rc %d: %r" % (" ".join(args), p.returncode, whole[-1500:]))
    # Python on Windows ends every printed line with CRLF: a CR directly before a newline is the platform's line end (CI, windows,
    # 2026-12-05). A CR anywhere else stays a raw byte and fails below.
    whole = whole.replace(b"\r\n", b"\n")
    left = raw_left(whole)
    expect(not left, "metrics %s printed raw: %s\n%s" % (" ".join(args), left, where_raw(whole)))
    return p.stdout.replace(b"\r\n", b"\n").decode("utf-8")


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def metrics_trend_prints_the_cleaned_task(r):
    c = plant_claims(r["tmp"])
    out = run_metrics(r, c, "--trend")
    recs = {f[0]: f for f, _ in records()}
    # Every route of a planted task and cause: the evil one, the 5,000-character one, the cause of a real task.
    expect("lesson #1 (from %s)" % shown(recs[b"1"][3]) in out, out[-1800:])
    expect("lesson #2 (from %s)" % shown(recs[b"2"][3]) in out and "t" * 1001 not in out and "(cut: 4000 characters)" in out, out[-1800:])
    expect("(cause %s, from UAK-001)" % shown(CAUSE) in out, out[-1800:])
    expect("reject causes (2 rejects): %s 1" % shown(CAUSE) in out, out[-3000:])
    expect("c?[31m???" in out, "the cause shows ? in place of ESC, BEL and the bidi override")
    expect("(?end" in out and "\r" not in out, "the planted CR in the middle of a field shows as ?, and no CR is left (a CR before a newline is read as a line end)")
    # Plain lessons print as they did: id, task, no decoration.
    expect("lesson #4 (from UAK-002): its task has no recorded reject cause: cannot be judged (0 tasks saw it)" in out, out[-1800:])
    expect("lesson #6 (from UAK-005): its task has no recorded reject cause: cannot be judged (0 tasks saw it)" in out, out[-1800:])
    return "trend: task and cause cleaned, whole output read (%d bytes)" % len(out)


def metrics_json_carries_cleaned_lessons(r):
    c = plant_claims(r["tmp"])
    recs = {f[0]: f for f, _ in records()}
    data = json.loads(run_metrics(r, c, "--trend", "--json"))
    by = {e["lesson"]: e for e in data["lessons"]}
    expect(by[1]["task"] == shown(recs[b"1"][3]) and by[2]["task"] == shown(recs[b"2"][3]), json.dumps(by)[:1500])
    expect(by[3]["cause"] == shown(CAUSE) and by[4]["task"] == "UAK-002", json.dumps(by[3]))
    causes = {k for w in data["weeks"] + [data["last_7_days"], data["before_that"]] for k in w["reject_causes"]}
    expect(shown(CAUSE) in causes and causes <= {shown(CAUSE), "no cause recorded"}, "reject causes cleaned: %r" % causes)
    run_metrics(r, c)                     # the default report and its JSON read the same records
    run_metrics(r, c, "--json")
    run_metrics(r, c, "--task", "UAK-001")
    # The loader: every field of every lesson, cleaned once where it is read (the trend shows only two of them).
    sys.path.insert(0, str(r["pkg"] / "bin" / "lib"))
    try:
        mod = load_module(r["pkg"] / "bin" / "lib" / "metrics.py", "metrics_under_test")
        got = mod.load(c)["lessons"]
    finally:
        sys.path.pop(0)
    expect(sorted(got) == [1, 2, 3, 4, 6], "lesson 5 has no number in its id: it is no lesson (as today): %r" % sorted(got))
    for n in (1, 2, 3, 4, 6):
        f = recs[str(n).encode()]
        want = {"id": n, "epoch": int(f[1]), "task": shown(f[3]).strip(), "paths": shown(f[4]).strip(), "text": shown(f[5])}
        expect(got[n] == want, "lesson %d: %r != %r" % (n, got[n], want))
    expect(got[4]["text"] == "an ordinary lesson about caches, kept as it is", "a CRLF record keeps no CR: %r" % got[4]["text"])
    expect("?" in got[1]["text"] and "�" not in json.dumps(got, ensure_ascii=False), "a bad byte is ?, never U+FFFD")
    return "trend --json, the other reports and load(): every field cleaned"


def the_dashboard_data_holds_cleaned_lessons(r):
    c = plant_claims(r["tmp"])
    recs = {f[0]: f for f, _ in records()}
    mod = load_module(r["pkg"] / "bin" / "lib" / "dash.py", "dash_under_test")
    old = os.environ.get("UAK_NOW")
    os.environ["UAK_NOW"] = str(T0 + 3 * 86400)
    try:
        data = mod.build(c, "", "demo")
    finally:
        os.environ.pop("UAK_NOW") if old is None else os.environ.__setitem__("UAK_NOW", old)
    got = data["lessons"]
    expect([x["n"] for x in got] == ["1", "2", "3", "4", shown(recs[b"5\x1b[31m"][0]), "6"], [x["n"] for x in got])
    for x in got:
        f = recs[x["n"].encode() if x["n"] in "12346" else b"5\x1b[31m"]
        want = {"n": shown(f[0]), "t": int(f[1]) if f[1].isdigit() else 0, "agent": shown(f[2]).strip(), "task": shown(f[3]).strip(),
                "paths": shown(f[4]).strip(), "text": shown(f[5])}
        expect(x == want, "lesson %s: %r != %r" % (x["n"], x, want))
    expect(got[3]["text"] == "an ordinary lesson about caches, kept as it is", "a CRLF record keeps no CR")
    # The whole build, not only the lessons: no string of it holds a control, a hidden character or a surrogate.
    bad = []

    def walk(v, where):
        if isinstance(v, str):
            for ch in v:
                if ch != "\n" and (ord(ch) < 32 or 127 <= ord(ch) < 160 or ch in "  ‮​�" or 0xD800 <= ord(ch) <= 0xDFFF):
                    bad.append("%s: U+%04X" % (where, ord(ch)))
                    break
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, "%s.%s" % (where, k))
        elif isinstance(v, (list, tuple)):
            for i, x in enumerate(v):
                walk(x, "%s[%d]" % (where, i))
    walk(data, "build")
    expect(not bad, "the whole data of the dashboard: %r" % bad[:5])
    json.dumps(data, ensure_ascii=False).encode("utf-8")   # and it serialises
    return "dash.build: %d lessons, every field cleaned, the whole data walked" % len(got)


def garden_run(r, f, extra_env=None, path_shim=None):
    """`uak garden` in the fixture's worktree, the claims branch fetched; the whole output as bytes (stdout, newline, stderr)."""
    wt = f.worktrees[0]
    r.g(wt, "fetch", "-q", "origin", "claims:refs/remotes/origin/claims")
    home = r.scratch / "garden-claude"
    home.mkdir(exist_ok=True)
    env = {**r.env, "CLAUDE_CONFIG_DIR": str(home), "UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_REMOTE": "origin", **(extra_env or {})}
    if path_shim:
        script = 'real=$(command -v awk); d=$(cygpath -u "$2" 2>/dev/null || printf %s "$2"); REAL_AWK=$real; export REAL_AWK; PATH="$d:$PATH"; export PATH; exec bash .uak/bin/uak garden'
        cmd = [r.bash, "-c", script, "_", "x", path_shim.as_posix()]
    else:
        cmd = [r.bash, ".uak/bin/uak", "garden"]
    p = subprocess.run(cmd, cwd=str(wt), env=env, capture_output=True, timeout=300)
    return p.returncode, p.stdout + b"\n" + p.stderr


def garden_lines(whole):
    return whole.decode("utf-8").splitlines()


def garden_prints_the_cleaned_lesson(r):
    git = resolve_binary("git")
    run = Runner(r["kit"], Path(r["tmp"]), r["bash"], git)
    f = run.fixture("garden-clean", paths={"HACK-001": "src/a.txt"}, count=1)
    f.claim(0, "HACK-001")
    recs = lines_bytes()
    check_planted(b"".join(recs))
    plant(run, f, recs)
    rc, whole = garden_run(run, f)
    expect(rc == 0, "garden rc %d: %r" % (rc, whole[-1500:]))
    left = raw_left(whole)
    expect(not left, "garden printed raw: %s\n%r" % (left, whole[-2500:]))
    lines = garden_lines(whole)
    want = []
    for fl, _ in records():
        n, paths, text = shown(fl[0], 0), shown(fl[4], 0), shown(fl[5], 0)
        want.append("  " + ("#%s (%s): %s → uak learn --forget %s" % (n, paths, text, n))[:160])
    for w in want:
        expect(w in lines, "garden shows %r in\n%s" % (w, "\n".join(lines[-14:])))
    expect(any("(cut" not in x and x.startswith("  #2 (legacy/ppp") and len(x) == 162 for x in lines), "the long lesson is cut at 160 characters, silently, as before")
    expect("  #4 (legacy/old.txt): an ordinary lesson about caches, kept as it is → uak learn --forget 4" in lines, "a plain CRLF lesson: no CR, nothing added")
    # An ordinary lesson whose line is cut inside the tail prints byte for byte as it did (the old cut was 160 bytes; the arrow is 3).
    plant(run, f, [b"- 7 | 1800000700 | agent-1 | UAK-002 | gone/two | " + b"x" * 130 + b"\n"])
    rc, whole = garden_run(run, f)
    expect(b"\n  #7 (gone/two): " + b"x" * 130 + b" \xe2\x86\x92 uak learn \n" in whole, "the cut of an ordinary line is where it was: %r" % whole[-700:])
    # The cleaner refuses (an awk that reads characters, here a stand-in that says what the real one says): no lesson is printed raw.
    shim = Path(r["tmp"]) / "refusing-awk"
    shim.mkdir()
    refuse = ('#!/bin/sh\ncase "$*" in *uak_hidden*) printf \'uak: this awk does not read bytes under LC_ALL=C: text from an untrusted source is not shown\\n\' >&2; exit 3;; esac\n'
              'exec "$REAL_AWK" "$@"\n')
    (shim / "awk").write_bytes(refuse.encode())
    (shim / "awk").chmod(0o755)
    rc, whole = garden_run(run, f, path_shim=shim)
    text = whole.decode("utf-8")
    expect("an ordinary lesson" not in text and "ev?[31mil" not in text and "legacy/" not in text, "a refused cleaner shows no lesson: %s" % text[-1500:])
    expect("lessons are not shown" in text and "not shown" in text and not raw_left(whole), text[-1500:])
    expect("GARDEN:" in text, "the report goes on: %s" % text[-300:])
    # No new process per lesson: the cleaner's awk runs once for the batch, however many lessons.
    counts = []
    for rnd in range(2):
        if rnd:
            plant(run, f, [b"- %d | 1800000700 | who | HACK-001 | legacy/g%d.txt | " % (n, n) + EVIL + b"\n" for n in range(8, 28)])
        log = Path(r["tmp"]) / ("awk-log-%d" % rnd)
        log.write_bytes(b"")
        counter = Path(r["tmp"]) / ("counting-awk-%d" % rnd)
        counter.mkdir()
        (counter / "awk").write_bytes(('#!/bin/sh\nprintf x >> "%s"\nexec "$REAL_AWK" "$@"\n' % log.as_posix()).encode())
        (counter / "awk").chmod(0o755)
        rc, whole = garden_run(run, f, path_shim=counter)
        expect(rc == 0 and not raw_left(whole), "garden with %d lessons: rc %d" % (7 + 20 * rnd, rc))
        counts.append(len(log.read_bytes()))
    expect(counts[0] > 0 and counts[1] == counts[0], "awk started %d times with 7 lessons, %d with 27" % tuple(counts))
    return "garden: whole output read, no raw byte; refused cleaner shows no lesson; awk starts %d times with 7 lessons and with 27" % counts[0]


TESTS = [metrics_trend_prints_the_cleaned_task, metrics_json_carries_cleaned_lessons, garden_prints_the_cleaned_lesson,
         the_dashboard_data_holds_cleaned_lessons]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--case", action="append")
    a = ap.parse_args()
    bash = resolve_binary("bash")
    failed = 0
    tests = [t for t in TESTS if not a.case or t.__name__ in a.case]
    with tempfile.TemporaryDirectory(prefix="uak lessons é ") as tmp:
        for t in tests:
            sub = Path(tempfile.mkdtemp(dir=tmp))
            started = time.monotonic()
            try:
                print("PASS %s (%s, %.1fs)" % (t.__name__, t({"pkg": a.package.resolve() / ".uak", "kit": a.package.resolve(), "bash": bash, "tmp": sub}), time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (t.__name__, str(exc)[:4000]))
            sys.stdout.flush()
    print("LESSONS_SHOWN_CLEAN_RESULT %s passed=%d failed=%d" % ("PASS" if not failed else "FAIL", len(tests) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
