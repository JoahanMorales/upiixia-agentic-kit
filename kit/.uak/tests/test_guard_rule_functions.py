#!/usr/bin/env python3
"""UAK-375: the guard runs each rule added after v7.0 as a function of its own. Why (v70-final.md, read on 2026-12-15 on
main 0349420e1): `check_bash` ran from line 1952 to 2649 of the guard and held every rule inline, so UAK-325, 326 and 327
"form one chain on `check_bash`": each waited for the one before. Now `check_bash` calls `guard_rules` after its own
rules and before its question; `guard_rules` runs every function whose name starts with `guard_rule_`, in name order,
found by `compgen -A function`. A rule reads GR_CMD (the command as the .env rules read it: quoted prose of 3+ words
dropped, quotes kept) and GR_RAW (the payload's command), calls `gr_words` for the words of every segment as
`shell_words` reads them (read on the first call, kept for the next rule), refuses with `block REASON` and asks with
`gr_ask TEXT` (joined to the question `check_bash` asks, refused where the harness cannot ask).

Each case copies the guard (and the libraries it sources) into a scratch folder and, before its last `case`, adds rule
functions of its own (the probe refuses the word uakprobe_refuse and asks on uakprobe_ask), or removes the lines this
task added to `check_bash` (the guard as main ran it), or every `guard_rule_*` function (the guard with no rule). Every
command is only shown to the guard on stdin as a JSON payload, never run. Rows run twice, as Linux reads them and with
UAK_TEST_SHORT=0 (the awk readers bash 3.2 always takes); on Windows once (the short path). Of the rows of the other
guard tests: all on the short path, one in 3 on the awk path, one in 9 on Windows (the count not run is printed).
Processes are counted as test_v592 counts them (bash 4+)."""
import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary

BLOCK, ALLOW, ASK_CHECK = 2, 0, 3
WINDOWS = os.name == "nt"
NL = "\n"
B = "\\"
GIT, PUSH, FORCE = "gi" + "t", "pu" + "sh", "--for" + "ce"
HUMAN = "UAK_" + "HUMAN"
PATHS = {"short": {}, "awk": {"UAK_TEST_SHORT": "0"}}
ROW_PATHS = ("short",) if WINDOWS else tuple(PATHS)
# The rows of the other guard tests, one in SAMPLE[path]: every row on the short path, one in 3 on the awk path (the
# short path of bash 3.2, so macOS runs it once); one in 9 on Windows (a process costs 20-50 ms in Git Bash).
SAMPLE = {"short": 9} if WINDOWS else {"short": 1, "awk": 3}
NOT_RUN = [0]
COUNT = [0]
HERE = Path(__file__).resolve().parent

PROBE_REFUSE = "the probe rule refuses uakprobe_refuse."
PROBE_ASK = "the probe rule asks about uakprobe_ask."
HUMAN_SAYS = "UAK_HUMAN is human authority"
LOG = "UAK375_LOG"

# The probe: a rule as UAK-376 to 378 write one. It reads the words only when the command names it (cost), and logs
# what it saw to $UAK375_LOG (a redirection, no process).
PROBE = r'''
guard_rule_zz_probe() {
  [ -z "${UAK375_LOG:-}" ] || printf 'rule zz_probe cmd<%s> raw<%s>\n' "$GR_CMD" "$GR_RAW" >> "$UAK375_LOG"
  case "$GR_CMD" in *uakpro*) ;; *) return 0;; esac
  gr_words
  [ -z "${UAK375_LOG:-}" ] || printf 'words<%s>\n' "${GR_WORDS//$'\n'/|}" >> "$UAK375_LOG"
  local w
  set -f
  for w in $GR_WORDS; do
    case "$w" in
      uakprobe_refuse) set +f; block "the probe rule refuses uakprobe_refuse.";;
      uakprobe_ask) gr_ask "the probe rule asks about uakprobe_ask.";;
    esac
  done
  set +f
}
'''
# Rules that only log their names: name order (LC_ALL=C: digits, then _, then letters) and what is not a rule.
ORDER = r'''
guard_rule_ab() { [ -z "${UAK375_LOG:-}" ] || printf 'rule ab\n' >> "$UAK375_LOG"; }
guard_rule_a_first() { [ -z "${UAK375_LOG:-}" ] || printf 'rule a_first\n' >> "$UAK375_LOG"; }
guard_rule_a1() { [ -z "${UAK375_LOG:-}" ] || printf 'rule a1\n' >> "$UAK375_LOG"; }
guard_rulec() { [ -z "${UAK375_LOG:-}" ] || printf 'rule c (not a rule)\n' >> "$UAK375_LOG"; }
xguard_rule_d() { [ -z "${UAK375_LOG:-}" ] || printf 'rule d (not a rule)\n' >> "$UAK375_LOG"; }
'''
# A second reader of the words, and a log of every call of shell_words with its caller.
READER = r'''
guard_rule_aa_reader() {
  case "$GR_CMD" in *uakpro*) gr_words; gr_words;; esac
}
'''
COUNTER = r'''
shell_words() { [ -z "${UAK375_LOG:-}" ] || printf 'shell_words from %s\n' "${FUNCNAME[1]}" >> "$UAK375_LOG"; shell_words_real "$@"; }
'''


def guard_copy(r, name, add="", main=False, no_rules=False, counter=False):
    """The guard and the libraries it sources in scratch/name/bin; `add` goes before the guard's last top-level case.
    main: without the two lines UAK-375 added to check_bash; no_rules: without any guard_rule_* function."""
    src = r.package / ".uak" / "bin"
    d = r.scratch / name / "bin"
    (d / "lib").mkdir(parents=True)
    for f in (src / "lib").glob("*.sh"):
        shutil.copy(f, d / "lib" / f.name)
    text = (src / "guard").read_text(encoding="utf-8")
    if main:
        for line in (r"^[ \t]+guard_rules[ \t]*(#[^\n]*)?\n",r"^[ \t]*GR_RAW=\$1 GR_CMD=\$envcmd\b[^\n]*\n"):
            text, n = re.subn(line, "", text, flags=re.M)
            expect(n == 1, "the line %r of check_bash found %d times, not once" % (line, n))
    if no_rules or main:
        text = re.sub(r"(?ms)^guard_rule_\w+\(\)[ \t]*\{[^\n]*\}[ \t]*\n", "", text)
        text = re.sub(r"(?ms)^guard_rule_\w+\(\)[ \t]*\{.*?^\}[ \t]*\n", "", text)
        expect(not re.search(r"(?m)^[ \t]*(function[ \t]+)?guard_rule_\w*[ \t]*\(", text), "a guard_rule_ function is left")
    if counter:
        text, n = re.subn(r"(?m)^shell_words\(\) \{", "shell_words_real() {", text)
        expect(n == 1, "shell_words() found %d times at column 0" % n)
        add = COUNTER + add
    at = text.rfind('\ncase "${1:-}" in\n')
    expect(at > 0, "the guard's last case (its commands) not found")
    (d / "guard").write_text(text[:at + 1] + add.lstrip(NL) + text[at + 1:], encoding="utf-8", newline="\n")
    return d / "guard"


def payload(cmd):
    return json.dumps({"session_id": "uak375", "tool_name": "Bash", "tool_input": {"command": cmd}}, ensure_ascii=False)


def guard(r, g, d, cmd, path="short", harness="claude", log=None):
    """The guard g on the JSON payload of cmd → (rc, stdout, stderr). harness "check": `guard check CMD`."""
    COUNT[0] += 1
    n = COUNT[0]
    src, out, err = (r.scratch / ("p375-%d.%s" % (n, x)) for x in ("json", "out", "err"))
    src.write_bytes(payload(cmd).encode("utf-8"))
    if harness == "check":
        args = [r.bash, "-c", 'exec < /dev/null > "$1" 2> "$2"; shift 2; exec "$@"', "_", out.as_posix(),
                err.as_posix(), r.bash, g.as_posix(), "check", cmd]
    else:
        args = [r.bash, "-c", 'exec < "$1" > "$2" 2> "$3"; shift 3; exec "$@"', "_", src.as_posix(), out.as_posix(),
                err.as_posix(), r.bash, g.as_posix(), "bash"] + ([harness] if harness else [])
    env = dict(PATHS[path])
    env[LOG] = log.as_posix() if log else ""
    got = r.run(args, cwd=d, env=env, allowed=None, timeout=60)
    return got.returncode, out.read_bytes().decode("utf-8", "replace"), err.read_bytes().decode("utf-8", "replace")


def answer(rc, out, err):
    if rc == ALLOW and '"permissionDecision":"ask"' in out:
        return "ask"
    if rc == ALLOW and not out.strip() and not err.strip():
        return "allow"
    if rc == BLOCK:
        return "block"
    if rc == ASK_CHECK and "UAK_GUARD: ask" in err:
        return "ask"
    return "rc %d" % rc


def repo(r, name):
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q")
    return d


def read_log(log):
    if not log.exists():
        return []
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    log.unlink()
    return lines


def a_rule_function_is_run_by_check_bash(r):
    """Every guard_rule_* function runs, in name order, after check_bash's own rules and before its question; GR_CMD
    is the command with its prose dropped and its quotes kept, GR_RAW the payload's command."""
    g = guard_copy(r, "t375-order", ORDER + PROBE)
    d = repo(r, "t375-order-repo")
    log = r.scratch / "t375-order.log"
    rules = ["rule a1", "rule a_first", "rule ab"]
    for path in ROW_PATHS:
        rc, out, err = guard(r, g, d, "ls -la src", path=path, log=log)
        seen = read_log(log)
        expect(rc == ALLOW and not out and not err, "ls (%s): rc %d %r %r" % (path, rc, out, err))
        expect([x for x in seen if x.startswith("rule ")][:3] == rules and seen[3].startswith("rule zz_probe"),
               "the rules ran in name order, and only they (%s): %r" % (path, seen))
        # GR_CMD: the .env rules' reading (a 3-word message is "", a quote kept); GR_RAW: the payload's command.
        cmd = GIT + " commit -m \"three word message\" && echo 'x' \"y z\""
        rc, out, err = guard(r, g, d, cmd, path=path, log=log)
        seen = read_log(log)
        want = "rule zz_probe cmd<" + GIT + " commit -m \"\" && echo 'x' \"y z\"> raw<" + cmd + ">"
        expect(rc == ALLOW and want in seen, "GR_CMD and GR_RAW (%s): rc %d %r, want %r" % (path, rc, seen, want))
        # check_bash's own rules first: a force push is refused with its reason, and no rule ran.
        rc, out, err = guard(r, g, d, GIT + " " + PUSH + " " + FORCE + " origin feat/x", path=path, log=log)
        seen = read_log(log)
        expect(rc == BLOCK and "forced push" in err and not seen, "a force push (%s): rc %d %r %r" % (path, rc, err, seen))
        # Before the question: a command check_bash asks about still runs every rule.
        rc, out, err = guard(r, g, d, HUMAN + "=x bash .uak/bin/uak plan f.md", path=path, log=log)
        seen = read_log(log)
        expect(rc == ALLOW and HUMAN_SAYS in out and [x for x in seen if x.startswith("rule ")][:3] == rules,
               "asked, after the rules (%s): rc %d %r %r" % (path, rc, out[-200:], seen))
    # A rule's name that compgen's reading cannot list in order (a letter other than 0-9, _ and a-z) refuses every
    # command, so no rule is skipped unseen.
    odd = guard_copy(r, "t375-odd", "guard_rule_Upper() { :; }\n")
    rc, out, err = guard(r, odd, d, "ls")
    expect(rc == BLOCK and "guard_rule_" in err, "an odd rule name: rc %d %r" % (rc, err[-300:]))
    return "%d paths: order a1 < a_first < ab < zz_probe; GR_CMD, GR_RAW; after the refusals, before the question" % len(
        ROW_PATHS)


def a_rule_can_refuse_and_ask(r):
    """block REASON refuses; gr_ask TEXT asks (one question with check_bash's own), and is refused where the harness
    cannot ask; the words are read as the shell reads them, and prose does not count."""
    g = guard_copy(r, "t375-probe", PROBE)
    d = repo(r, "t375-probe-repo")
    rows = [
        ("echo uakprobe_refuse", "block"),
        ("ec''ho uakpro''be_refuse | cat", "block"),
        ("echo $'uakprobe_" + B + "x72efuse'", "block"),
        ("bash -c 'echo uakpro\"\"be_refuse'", "block"),
        ("cat f && echo uakprobe_ask", "ask"),
        ("echo uakpro" + B + "be_ask", "ask"),
        (GIT + ' commit -m "a message that names uakprobe_refuse here"', "allow"),
        ("echo uakprobe_refuse_not uakprobe_asked", "allow"),
        ("ls -la", "allow"),
    ]
    n = 0
    for cmd, want in rows:
        for path in ROW_PATHS:
            rc, out, err = guard(r, g, d, cmd, path=path)
            got = answer(rc, out, err)
            n += 1
            expect(got == want, "%r (%s): expected %s, got %s (rc %d: %s%s)" % (cmd, path, want, got, rc, out[-300:],
                                                                                err[-300:]))
            if want == "block":
                expect(PROBE_REFUSE in err, "%r: the probe's reason: %r" % (cmd, err[-300:]))
            if want == "ask":
                expect(PROBE_ASK in out, "%r: the probe's question: %r" % (cmd, out[-300:]))
    # Where the harness cannot ask: refused, with the question's words; `guard check` says ask (exit 3).
    rc, out, err = guard(r, g, d, "echo uakprobe_ask", harness=None)
    expect(rc == BLOCK and PROBE_ASK in err and "cannot ask the human" in err, "no harness: rc %d %r" % (rc, err[-300:]))
    rc, out, err = guard(r, g, d, "echo uakprobe_ask", harness="check")
    expect(rc == ASK_CHECK and PROBE_ASK in err, "guard check: rc %d %r" % (rc, err[-300:]))
    # One question names both reasons: check_bash's and the rule's.
    rc, out, err = guard(r, g, d, HUMAN + "=x bash .uak/bin/uak plan f.md && echo uakprobe_ask")
    q = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"] if rc == ALLOW and out.strip() else ""
    expect(q.count("UAK_GUARD") == 1 and HUMAN_SAYS in q and PROBE_ASK in q and q.index(HUMAN_SAYS) < q.index(PROBE_ASK),
           "one question with both reasons: rc %d %r %r" % (rc, out[-400:], err[-300:]))
    # A refusal of a rule wins over a question of check_bash.
    rc, out, err = guard(r, g, d, HUMAN + "=x bash .uak/bin/uak plan f.md && echo uakprobe_refuse")
    expect(rc == BLOCK and PROBE_REFUSE in err, "a refusal over a question: rc %d %r %r" % (rc, out[-200:], err[-200:]))
    return "%d answers" % (n + 4)


def words_are_read_once_and_only_when_asked(r):
    """gr_words runs shell_words once per command however many rules (or calls) ask, never when none asks, and gives
    the same words on both paths: one segment a line, quotes and escapes read."""
    g = guard_copy(r, "t375-once", READER + PROBE, counter=True)
    none = guard_copy(r, "t375-once-none", "", no_rules=True, counter=True)
    d = repo(r, "t375-once-repo")
    log = r.scratch / "t375-once.log"
    cmd = "ec''ho \"uakpro\"be_ok 'a b' | gr" + B + "ep -c x; cat < f.txt"
    words = {}
    for path in ROW_PATHS:
        rc, out, err = guard(r, g, d, cmd, path=path, log=log)
        seen = read_log(log)
        from_rules = [x for x in seen if x == "shell_words from gr_words"]
        expect(rc == ALLOW and len(from_rules) == 1, "read once for 3 calls in 2 rules (%s): rc %d %r" % (path, rc, seen))
        got = [x for x in seen if x.startswith("words<")]
        expect(len(got) == 1, "the probe logged its words (%s): %r" % (path, seen))
        words[path] = got[0]
        # A command no rule asks about: no reading by gr_words (check_bash still reads its own words).
        rc, out, err = guard(r, g, d, "echo \"a b\" 'c' " + B + "x", path=path, log=log)
        seen = read_log(log)
        expect(rc == ALLOW and "shell_words from gr_words" not in seen and "shell_words from check_bash" in seen,
               "not asked (%s): %r" % (path, seen))
        rc, out, err = guard(r, none, d, cmd, path=path, log=log)
        seen = read_log(log)
        expect(rc == ALLOW and "shell_words from gr_words" not in seen, "no rule (%s): %r" % (path, seen))
    want = "words<echo uakprobe_ok a b | grep -c x| cat | f.txt>"
    expect(all(w == want for w in words.values()), "the words, one segment a line (| here): %r, want %r" % (words, want))
    return "once per command on %d paths; never when no rule asks" % len(ROW_PATHS)


def other_rows():
    """The commands of the module-level tables of the other test_guard_*.py files: every string, or the first string of
    a row (cmd, want, …)."""
    sys.path.insert(0, str(HERE))
    seen, rows = set(), []
    for f in sorted(HERE.glob("test_guard_*.py")):
        if f.name == Path(__file__).name:
            continue
        m = importlib.import_module(f.stem)
        for k, v in sorted(vars(m).items()):
            if k.startswith("_") or not isinstance(v, (list, tuple)):
                continue
            for e in v:
                c = e if isinstance(e, str) else e[0] if isinstance(e, (list, tuple)) and e and isinstance(e[0], str) else None
                if c is not None and c not in seen:
                    seen.add(c)
                    rows.append(c)
    return rows


def answers(r, g, d, cmds, path, tag):
    """The guard's answers (rc, stdout, stderr) to many payloads, from one bash loop (a guard per payload)."""
    work = r.scratch / ("rows-" + tag)
    work.mkdir()
    for i, c in enumerate(cmds):
        (work / ("%d.json" % i)).write_bytes(payload(c).encode("utf-8"))
    listing = work / "list"
    listing.write_text("".join("%d\n" % i for i in range(len(cmds))), encoding="utf-8", newline="\n")
    script = ('g=$1; w=$2; while IFS= read -r i; do bash "$g" bash claude < "$w/$i.json" > "$w/$i.out" 2> "$w/$i.err"; '
              'echo $? > "$w/$i.rc"; done < "$w/list"')
    env = dict(PATHS[path])
    env[LOG] = ""
    r.run([r.bash, "-c", script, "_", g.as_posix(), work.as_posix()], cwd=d, env=env, timeout=1200)
    COUNT[0] += len(cmds)
    return [tuple((work / ("%d.%s" % (i, x))).read_bytes() for x in ("rc", "out", "err")) for i in range(len(cmds))]


def no_rule_costs_no_process(r):
    """With no rule function the guard answers as main did on every row of the other guard tests, and no command
    starts a process more than on main; with a rule that does not name the command, none either."""
    from test_v592 import bash_payload, bash_major, processes
    main = guard_copy(r, "t375-main", main=True)
    none = guard_copy(r, "t375-none", no_rules=True)
    probe = guard_copy(r, "t375-cost-probe", PROBE, no_rules=True)
    d = repo(r, "t375-cost-repo")
    # Processes: ls, git status, a 300-line heredoc that is read (as test_guard_command_words builds it).
    body = NL.join('\tv_%d = "x" \\ $\'' % i + B + "x41' && " + GIT + " log -%d 'a b' # \\\\t" % i for i in range(300))
    heredoc = "cat > big.txt <<EOF" + NL + body + NL + "EOF"
    counted = []
    if bash_major(r) >= 4:
        for cmd in ("ls -la src", GIT + " status", heredoc):
            for path in ROW_PATHS:
                n = {}
                for name, g in (("main", main), ("none", none), ("probe", probe)):
                    n[name], out = processes(r, d, [g.as_posix(), "bash", "claude"], bash_payload(cmd), env=PATHS[path])
                    expect(out.returncode == 0, "%s %r: rc %d %r" % (name, cmd[:40], out.returncode, out.stderr[-300:]))
                expect(n["none"] == n["main"] and n["probe"] == n["main"], "%r (%s): processes %r" % (cmd[:40], path, n))
                counted.append(n["main"])
    # Answers: every row of the other guard tests, on main's guard and on the guard with no rule.
    rows = other_rows()
    paths = ("short",) if bash_major(r) < 4 else ROW_PATHS  # bash 3.2: SHORT is 0, the short path is the awk path
    run = 0
    for path in paths:
        picked = rows[::SAMPLE[path]]
        run += len(picked)
        want = answers(r, main, d, picked, path, "main-" + path)
        got = answers(r, none, d, picked, path, "none-" + path)
        differ = [(c, w, x) for c, w, x in zip(picked, want, got) if w != x]
        expect(not differ, "%d of %d rows answered otherwise (%s), the first: %r" % (
            len(differ), len(picked), path, differ[:1]))
    NOT_RUN[0] += len(rows) * len(PATHS) - run
    return "processes %r (main = none = probe); %d rows of the other guard tests, %d answers each" % (
        counted, len(rows), run)


TESTS = [a_rule_function_is_run_by_check_bash, a_rule_can_refuse_and_ask, words_are_read_once_and_only_when_asked,
         no_rule_costs_no_process]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-rules-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            t = time.monotonic()
            try:
                print("PASS %s (%s; %.1f s)" % (test.__name__, test(runner), time.monotonic() - t), flush=True)
            except (Failure, AssertionError, subprocess.TimeoutExpired, OSError, ValueError, KeyError) as exc:
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("GUARD_RULE_FUNCTIONS_RESULT %s (%d guard calls; not run on this system: %d answers)" % (
        "PASS" if ok_all else "FAIL", COUNT[0], NOT_RUN[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
