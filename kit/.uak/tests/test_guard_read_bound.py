#!/usr/bin/env python3
"""UAK-473: a command the guard waits too long for is refused before the hook is cut, also when it is short.
Why (2026-12-26, the guard with UAK-485): with an awk that takes 4 s, `git commit -m "~/a b c"` was allowed after 8.1 s, a
here-document of 300 lines was refused only after 12.1 s, and 100 of those commits had no answer in 20 s. The hook is
cut at 5 s, and a cut hook lets the command run with no rule read. The clock of UAK-485 (4 s) is now asked for a command
of any length, after each program check_bash waits for, between two rules, and in the loops of the rules for dumps
of the environment and for credential files.

Every command is only shown to the guard (a JSON payload on stdin) in a throwaway Git folder, never run. A stand-in for a
program writes one line and then becomes the real one, called by its absolute path."""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_guard_read_length import ALLOW, BLOCK, COUNT, LATE, NL, WINDOWS, ask, folder, shells, skipped
from test_hack import Failure, Runner, expect, resolve_binary
from test_v592 import bash_major, bash_payload, processes

GIT, PUSH, B = "gi" + "t", "pu" + "sh", "\\"
COMMIT = GIT + ' commit -m "~/a b c"'
PAGE = "cat > f.txt <<'EOF'" + NL + "a line, of a page" + NL
PAGE300 = PAGE + ("a line, of a page" + NL) * 299 + "EOF" + NL + "ls"
SHORT_PATHS = [("as it is", {}), ("UAK_TEST_SHORT=0", {"UAK_TEST_SHORT": "0"})]
LOOK = "((SECONDS<gb_end)) || too_late"
NOT_READ = "cannot read an escape of this command"


def guard_text(r):
    return (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")


def the_limit_is_under_every_hook_timeout(r):
    """The timeout of the shell tool's hook in the five files of the harnesses (Gemini counts milliseconds), and the one
    number the guard sets."""
    found, files = {}, [".uak/settings/settings.sprint.json", ".uak/settings/settings.marathon.json", ".codex/hooks.json",
                        ".cursor/hooks.json", ".gemini/settings.json"]
    for name in files:
        def walk(x):
            if isinstance(x, dict):
                if re.search(r"\.uak/bin/guard\"? (bash|shell)\b", str(x.get("command", ""))):
                    expect(isinstance(x.get("timeout"), int), "%s: the guard's hook has no timeout" % name)
                    found.setdefault(name, []).append(x["timeout"] / (1000.0 if ".gemini" in name else 1.0))
                x = list(x.values())
            if isinstance(x, list):
                for y in x:
                    walk(y)
        walk(json.loads((r.package / name).read_text(encoding="utf-8")))
    expect(sorted(found) == sorted(files), "a file with no hook of the guard for the shell: %s" % sorted(set(files) - set(found)))
    code = re.sub(r"(?m)^\s*#.*", "", guard_text(r))
    limits = set(int(x) for x in re.findall(r"\bgb_end=(\d+)", code)) - {999999999}
    expect(limits == {4} and not re.search(r"\bgb_end=[^0-9]", code), "the guard's limit is not the one number 4: %s" % sorted(limits))
    low = min(min(v) for v in found.values())
    expect(max(limits) < low, "the guard's limit, %d s, is not under the shortest timeout of a hook, %g s: %s" % (max(limits), low, found))
    return "%d hooks, the shortest %g s; the limit 4 s" % (sum(len(v) for v in found.values()), low)


def stand_ins(r, name, wait="", programs=("awk",)):
    """A folder to put first in PATH: each program writes its name to the file in T473_LOG, waits, and becomes the real one."""
    at = r.scratch / ("t473-" + name)
    if not at.exists():
        at.mkdir()
        for p in programs:
            real = shutil.which(p, path=r.env.get("PATH"))
            expect(real, "this machine has no " + p)
            sh = "#!/bin/sh%secho %s${T473_IN-} >> \"$T473_LOG\"%s%sexec '%s' \"$@\"%s" % (NL, p, NL, wait and "sleep %s%s" % (wait, NL), Path(real).as_posix(), NL)
            (at / p).write_text(sh, encoding="utf-8", newline=NL)
            (at / p).chmod(0o755)
    log = r.scratch / ("t473-" + name + ".log")
    return {"PATH": at.as_posix() + os.pathsep + r.env["PATH"], "T473_LOG": log.as_posix()}, log


def a_slow_awk_is_refused_after_its_first_call(r):
    """An awk that takes 4 s: each command is refused with the clock's sentence and no second awk starts, not the one of
    the black box either; and no variable of the session gives it more time."""
    if WINDOWS:
        return "SKIPPED: the PATH of Git Bash with a folder of ours (the case below asks the same with no wait)"
    env, log = stand_ins(r, "slow", "4")
    env["UAK_BLACKBOX"] = ""
    more = {"SECONDS": "-100000", "gb_end": "999999", "gb_us": "9999999999999999", "gb_pre": "-9999999", "gb_up": "99999999", "gb_sub": "7", "EPOCHREALTIME": "1.000000"}
    if not Path("/proc/self/stat").exists():   # (macOS: only SECONDS tells what the reading of the payload took)
        del more["SECONDS"]
    rows = [("a commit", COMMIT, {}), ("a here-document of 300 lines", PAGE300, {}), ("100 commits", " && ".join([COMMIT] * 100), {}),
            ("a commit, its clock set from outside", COMMIT, more)]
    bad, slowest = [], 0
    for shell, _limits, name in shells(r):
        for what, cmd, extra in rows:
            for turn in range(2):   # (its time once more, on a busy machine)
                log.write_text("", encoding="utf-8")
                rc, out, err, s = ask(r, shell, cmd, dict(env, **extra))
                n = len(log.read_text(encoding="utf-8").split())
                if s < 5:
                    break
            slowest = max(slowest, s)
            if rc != BLOCK or out or LATE + "4 s" not in err or len(err.splitlines()) != 1 or n != 1 or s >= 5:
                bad.append("%s (%s): rc %s in %.1f s, %d awks started, want refused after the first %r" % (what, name, rc, s, n, (out + err)[:160]))
    # A rule that refuses after 2 s only says it: the black box and its programs would hold the refusal past the hook.
    env, log = stand_ins(r, "slower", "2.2")
    env["UAK_BLACKBOX"] = ""
    for shell, _limits, name in shells(r):
        for turn in range(2):
            log.write_text("", encoding="utf-8")
            rc, out, err, s = ask(r, shell, "cat ~/.ssh/id_rsa", env)
            n = len(log.read_text(encoding="utf-8").split())
            if s < 5:
                break
        slowest = max(slowest, s)
        if rc != BLOCK or not err.startswith(SAYS) or n > 2 or s >= 5:
            bad.append("a rule's own refusal (%s): rc %s in %.1f s, %d awks started %r" % (name, rc, s, n, (out + err)[:160]))
    # An escape with no reading (UAK-474): check_bash then runs in a shell of its own, after an awk has read the payload. The
    # clock counts from the start of the guard, not of that shell: 3 awks of 1.35 s fit before the refusal, not 4.
    env, log = stand_ins(r, "escape", "1.35")
    env["UAK_BLACKBOX"] = ""
    for shell, _limits, name in shells(r):
        for turn in range(2):
            rc, out, err, s = ask(r, shell, GIT + ' commit -m "~/a b c ' + "x" * 5000 + ' \ud83d"', env)
            if s < 5:
                break
        slowest = max(slowest, s)
        if rc != BLOCK or out or s >= 5:
            bad.append("an escape with no reading (%s): rc %s in %.1f s %r" % (name, rc, s, (out + err)[:160]))
    # The black box on, as it is by default, and refusals said before 2 s: its programs, as slow as the ones before them,
    # are waited for only up to the guard's 4 s. The short text with an escape is refused by json_field_var when no rule
    # refuses it (6.9 s before, where the clock of check_bash was not asked); a push by force came after 12.1 s.
    for wait, what, cmd, says in (("1.35", "a short escape with no reading", COMMIT[:-1] + ' \ud83d"', NOT_READ), ("4", "a push by force", GIT + " " + PUSH + " --force", "forced push")):
        env, log = stand_ins(r, "box-" + wait, wait)
        env["UAK_BLACKBOX"] = ""
        for shell, _limits, name in shells(r):
            for turn in range(2):
                rc, out, err, s = ask(r, shell, cmd, env)
                if s < 5:
                    break
            slowest = max(slowest, s)
            if rc != BLOCK or out or not err.startswith(SAYS) or not (says in err or LATE in err) or len(err.splitlines()) != 1 or s >= 5:
                bad.append("%s, an awk of %s s (%s): rc %s in %.1f s %r" % (what, wait, name, rc, s, (out + err)[:160]))
    expect(not bad, "%d wrong:%s%s" % (len(bad), NL, NL.join(bad)))
    return "%d commands, %.1f s at most%s" % (len(rows) + 4, slowest, skipped(r))


def a_quick_refusal_is_in_the_black_box(r):
    """Each refusal and question said in time leaves its line in the black box, once, and the line is there when the guard
    has ended: it waits for the black box, also for one whose awks take 0.1 s more. In the posix mode of an older bash too, which
    does not read <( )."""
    pending, n = folder(r) / ".git" / "uak-blackbox.pending", 0
    rows = [(c, err) for c, rc, out, err in ORDINARY if rc == BLOCK] + [("UAK_HU" + "MAN=Ana bash .uak/bin/uak plan p.md", "ask: UAK_HU" + "MAN"), ("ls \ud83d", NOT_READ),
            (GIT + " " + PUSH + " --force \ud83d", "forced push"), ("ls " + "x" * 5000 + "\ud83d", NOT_READ)]
    late = {} if WINDOWS else stand_ins(r, "box", "0.1")[0]
    for shell, _limits, name in shells(r):
        for what, env, some in (("as it is", {}, rows), ("posix", {"POSIXLY_CORRECT": "1"}, rows[:1] + rows[-3:-2]), ("a slow awk", late, rows[:1] + ([] if name == "bash 3.2" else rows[-3:-2]))):
            for cmd, says in some:
                says = says.replace(SAYS, "").strip()[:40]
                # Past 2 s nothing is written: on a busy machine, and where only whole seconds are told (macOS) from 1 s on, by the
                # part of the second the call began in. (There the escape's row, which waits for several awks before, is not slowed.)
                for turn in range(6):
                    pending.write_text("", encoding="utf-8")
                    rc, out, err, s = ask(r, shell, cmd, dict(env, UAK_BLACKBOX=""))
                    lines = pending.read_text(encoding="utf-8").splitlines()
                    if len(lines) == 1 or s < 1:
                        break
                n += 1
                expect(len(lines) == 1 and says in lines[0], "%r (%s, %s): rc %s in %.1f s, the black box holds %r, want one line with %r" % (cmd[:50], name, what, rc, s, lines, says))
    return "%d refusals%s" % (n, skipped(r))


def an_escape_with_no_reading_is_refused_once(r):
    """The shell json_field_var starts says the refusal itself as it ends: once, in the same words, and not when a rule or the
    clock has refused, nor in the place of what the guard says of a rule that failed. The rules named here are of a copy."""
    own, r.package, n = r.package, r.scratch / "t473-once-guard", 0
    shutil.copytree(own / ".uak" / "bin", r.package / ".uak" / "bin")
    place, text = r.package / ".uak" / "bin" / "guard", guard_text(r)
    end = text.rindex(NL + 'case "${1')
    try:
        for rule, cmd, says in (("", "ls \ud83d", NOT_READ), ("", 'echo "a `pwd` b" \ud83d', NOT_READ), ("", "UAK_HU" + "MAN=Ana bash .uak/bin/uak plan p.md \ud83d", NOT_READ),
                                ("", GIT + " " + PUSH + " --force \ud83d", "forced push"), ("exit 5", "ls \ud83d", "ended the guard (status 5"),
                                ("return 1", "ls \ud83d", "returned status 1"), ("gb_end=0", "ls \ud83d", LATE)):
            place.write_text(text[:end] + (rule and NL + "guard_rule_z_t473() { %s; }" % rule) + text[end:], encoding="utf-8", newline=NL)
            for shell, _limits, name in shells(r):
                rc, out, err, _s = ask(r, shell, cmd)
                n += 1
                expect(rc == BLOCK and not out and says in err and len(err.splitlines()) == 1 and (says != NOT_READ or err.endswith("Write the character itself." + NL)),
                       "%r, the rule %r (%s): rc %s %r, want once %r" % (cmd[:50], rule, name, rc, (out + err)[:400], says))
    finally:
        r.package = own
    return "%d refusals%s" % (n, skipped(r))


# Commands that reach the programs check_bash, norm_cmd and the rules wait for.
# (TAB, UTAB: a tab in the command, which the payload writes as \t, and the two letters.)
TAB = "\t"
REACH = [COMMIT, PAGE300, GIT + ' add a.txt && ' + GIT + ' commit -m "fix: the parser keeps the last line"', "gh pr view 1 --json title -q '.title'",
         GIT + " " + PUSH + " -u origin feat/a && gh pr view 1", "rm -r build && curl -s http://localhost/a | jq .", "curl http://localhost/@a",
         GIT + " branch -d old", GIT + " clean -n", GIT + " log reset --hax", GIT + " worktree remove ../x", "echo kill; echo sudo_x; docker ps",
         'bash -c "ls; ' + GIT + ' status"', "cat .env.example; test -f ~/.netrc", "python3 -c \"import os; print(os.environ['HOME'])\"",
         "export A=1; ls > o 2>&1", "$x " + PUSH + " a; " + GIT + " tag -m 'by a b'", "cat > p <<'EOF'" + NL + "hello " + B + NL + "EOF" + NL + GIT + " status",
         "echo a" + B + NL + "b; " + GIT + " config user.name 'a b'", 'echo "UAK_HU' + 'MAN=1 is for people" 2>/dev/null', "echo hi | env bash", "echo `date`",
         'gh pr create --title "a' + B + '"b c d" --body "x y z"', "npm install x"]
HU, KEEP, DIRECT, NOW, CLOCK = ["UAK_" + x for x in ("HU" + "MAN", "KEEP_AI_LINE", "DIRECT_MAIN", "NOW", "TEST_CLOCK")]
JOIN = B + NL   # a line continuation
REACH += [
    GIT + TAB + "status; echo 'a" + TAB + "b' c", "python3 setup_x.py build", "ls $(pwd)", "ls mai" + NL + GIT + " status", GIT + ' log "`date`"',
    '$x ' + PUSH + '; bash -c "bash -c \'bash -c ' + B + '"l' + B * 4 + "s a" + B + '"\'"; ls a.environ', GIT + " worktree list" + B + " x; ls",
    "rg %s a; rg %s a; rg %s a; rg %s a" % (KEEP, DIRECT, NOW, HU), "echo %s=1" % HU, "gh pr list --search merge; " + GIT + " branch -d x",
    GIT + " config user.na" + JOIN + 'me "a push b `date`"', "cat > p <<'EOF'" + NL + "a b" + NL + "EOF" + NL + GIT + " config user.na" + JOIN + "me b",
    "rg UAK_HU" + JOIN + 'MAN "a push b"; ls', "cat > p <<'EOF'" + NL + "a b" + NL + "EOF" + NL + "rg UAK_HU" + JOIN + "MAN b", "rg %s `date` > o" % HU, "$x " + PUSH + "; %s=1 ls" % HU,
    "rg %s a%s b" % (HU, B), 'rg %s "a `pwd` b c"' % HU, GIT + ' tag -m "by a' + TAB + 'b" v1', GIT + " config user.name x " + "y " * 600]
# One segment that the rules of check_bash ask about one after the other, a program each; and steps that follow one another.
REACH += [
    "echo %s %s %s %s gh merge curl a@b " % (KEEP, DIRECT, NOW, HU) + GIT + " branch x " + GIT + " " + PUSH + " x reset --hax clean -x commit -x kill_ sudo_ rm -x docker npm | cat",
    GIT + ' commit -m "a' + TAB + 'b c" | tee sh_x', 'bash -c "echo a' + TAB + 'b"', "cat > p <<'EOF'" + NL + "a b" + NL + "EOF" + NL + "echo hi | env bash",
    GIT + " worktree remove a" + B + " b " + KEEP]
# Over 4,096 characters: what weighs a long command before the rules.
PAD = " b" * 2100
LONG = ["ls token $x" + PAD, "echo $x token" + PAD * 2, "ls 'a b c' " + "a" * 4100 + "; cat > f.txt <<'EOF'" + NL + ";" * 8001 + NL + "EOF"]
# Those whose weight for the rule on dumps is taken, by their words. test_guard_rule_functions reads the texts of a list of strings
# and shows them to a guard without the line that sets GR_CMD; since UAK-485 check_bash reads that name itself for these (over
# 4,096 characters, with env, environ, ...), so that copy ends with "GR_CMD: unbound variable", made from main as well.
WEIGHED = {"env": "env A=1 ls" + PAD, "environ": "python3 a.py environ" + PAD}
# With the sizes from which quotes are counted set to nothing in the copy; under bash 3.2, a text of over 16,384 characters.
QUOTED = ["echo 'a b' " + GIT]
LONG3 = ["ls" + PAD * 4, "ls 'a'" + PAD * 4]
WEIGHED4 = {"environ": "python3 a.py '~/a b c' environ token $x" + PAD * 2}   # (bash 4 and later: bash 3.2 needs over 3 s for it)
# In a project in marathon mode.
MARATHON = ["echo " + GIT + " " + PUSH + " origin feat/release-x npm", GIT + " " + PUSH + " origin feat/release-x; " + GIT + " branch -d x", "npm install; " + GIT + " branch -d x"]
# Refused by a rule of their own when there is time: the program that finds it is followed by one that words the refusal.
REFUSED = [GIT + " worktree remove --force ../x", GIT + " " + PUSH + " origin main", GIT + " " + PUSH + " $x main", GIT + " " + PUSH + " $x claims"]


# Three helpers outside the paths of UAK-473 start up to four programs without a look between them, when a command
# is longer than SHORT: the copy marks what they start with a +, and only that may start late (at most three more). A | is
# strip_prose, one end of a pipe: its other end starts at the same time. A ! is the black box, after a refusal is said.
MARKED = [("gr_words", "+"), ("runs_code", "+"), ("guard_rule_credential_paths", "+"), ("strip_prose", "|"), ("block", "!"), ("ask_human", "!")]
MARKS = "".join('%s() { T473_IN="%s" t473_%s "$@"; }%s' % (f, mark, f, NL) for f, mark in MARKED)
COUNTED = ("awk", "grep", "sed", "tr", "git")
if WINDOWS:   # Git's bash.exe puts its own folders first in PATH, before the stand-ins: there the copy counts by functions
    MARKS += "".join('%s() { echo "%s${T473_IN-}" >> "$T473_LOG"; command %s "$@"; }%s' % (p, p, p, NL) for p in COUNTED)


def late_ones(ran, k):
    """The programs that started after the k-th and that no helper of MARKED explains."""
    more = ran[k:]
    if len(more) <= 3 and all(x.endswith("+") for x in ran[k - 1:]):
        return []
    if len(more) == 1 and sorted(ran[k - 1:]) == ["awk|", "tr"]:
        return []
    return more


def no_program_starts_once_the_time_is_gone(r):
    """The clock of this copy counts programs and not seconds: with k of them allowed, for each k up to all that a command
    needs, no other starts after the k-th and the command is refused with the clock's sentence. So a look that is
    missing after a program shows, with no wait."""
    env, log = stand_ins(r, "count", "", () if WINDOWS else COUNTED)
    env["UAK_BLACKBOX"] = "off"
    text, now = guard_text(r), "  gb_now() { # sets gb_ms: the milliseconds gone by" + NL
    expect(text.count(now) == 1, "the guard has no gb_now")
    expect(text.count(LOOK) > 20, "the guard looks at its clock %d times" % text.count(LOOK))
    own, r.package = r.package, r.scratch / "t473-count-guard"
    shutil.copytree(own / ".uak" / "bin", r.package / ".uak" / "bin")
    count = '    local xl= xn=0; while read -r xl; do xn=$((xn + 1)); done < "$T473_LOG"; gb_ms=0; [ "$xn" -lt "$T473_K" ] || gb_ms=4000; return 0' + NL
    text = text.replace(LOOK, "too_late").replace(now, now + count)
    for f, _mark in MARKED:
        expect(text.count(NL + f + "() {") == 1, "the guard has no " + f)
        text = text.replace(NL + f + "() {", NL + "t473_" + f + "() {")
    end = text.rindex(NL + 'case "${1')
    text, place = text[:end] + NL + MARKS + text[end:], r.package / ".uak" / "bin" / "guard"
    few = text
    for was, new in (('    [ "${#1}" -gt 16384 ] || return 0' + NL + '    case "$1" in *[', '    case "$1" in *['), (' -gt "$qu_t" ] || return 0', ' -ge 0 ] || return 0')):
        expect(few.count(was) == 1, "the guard holds %d times %r" % (few.count(was), was))
        few = few.replace(was, new)
    top = r.scratch / "t473-marathon"
    (top / ".uak").mkdir(parents=True)
    (top / ".uak" / "PROJECT.md").write_text("Mode: marathon" + NL, encoding="utf-8", newline=NL)
    product = {"GIT_DIR": (folder(r) / ".git").as_posix(), "GIT_WORK_TREE": top.as_posix()}
    lib = r.package / ".uak" / "bin" / "lib" / "guard_credential_paths.sh"
    lib.write_text(lib.read_text(encoding="utf-8").replace(LOOK, "too_late"), encoding="utf-8", newline=NL)
    bad, n = [], 0
    try:
        for shell, _limits, name in shells(r):
            # (with SHORT=0, as bash 3.2 has it, every program of the other path starts, and more)
            for path, short in SHORT_PATHS[:1] if WINDOWS else SHORT_PATHS[1:] if name == "bash 3.2" else SHORT_PATHS:
                for cmd in REACH[:3] if WINDOWS or not short else REACH + REFUSED + LONG + list(WEIGHED.values()) + QUOTED + MARATHON + (LONG3 if name == "bash 3.2" else list(WEIGHED4.values())):
                    place.write_text(few if cmd in QUOTED else text, encoding="utf-8", newline=NL)
                    def go(k):
                        log.write_text("", encoding="utf-8")
                        got = ask(r, shell, cmd, dict(env, T473_K=str(k), **dict(short, **(product if cmd in MARATHON else {}))))
                        return got, [x for x in log.read_text(encoding="utf-8").split() if not x.endswith("!")]
                    (rc, out, err, _s), whole = go(10 ** 6)
                    expect(rc == (BLOCK if cmd in REFUSED else ALLOW), "%r (%s, %s): rc %s %r" % (cmd[:60], name, path, rc, (out + err)[:200]))
                    for k in range(1, len(whole) + 1):
                        (rc, out, err, _s), ran = go(k)
                        n += 1
                        # (the last program of a refusal may be the one that words it: refused all the same)
                        said = LATE + "4 s" in err or cmd in REFUSED and k == len(whole)
                        if rc != BLOCK or not said or late_ones(ran, k):
                            bad.append("%r (%s, %s): after %d of %d (%s) %d ran, rc %s %r" % (cmd[:60], name, path, k, len(whole), whole[k - 1], len(ran), rc, (out + err)[:120]))
                    if len(bad) > 2:
                        break
    finally:
        r.package = own
    expect(not bad, "%d of %d wrong:%s%s" % (len(bad), n, NL, NL.join(bad[:12])))
    expect(n > (5 if WINDOWS else 100), "only %d places were asked" % n)
    return "%d places%s" % (n, skipped(r))


def the_time_before_the_first_look_is_told_right(r):
    """What the clock says has gone by at its first look, in a copy that prints it. Linux tells the start of a process in
    hundredths, Git Bash in thousandths (its CLOCKS_PER_SEC is 1,000): read as hundredths it was no time at all, and the whole
    seconds of SECONDS, up to 1 s too many, refused on Windows what main answers.
    SECONDS is what the session says. Where the start is known, 3 is put right, however late the call is. Where it is not,
    the guard takes the whole seconds, and one more for each second of the clock that ends before the first look, however
    short the call: so those rows begin at 1 and any of 1, 2 and 3 is right; from 4 on the guard refuses, as it must."""
    own, r.package = r.package, r.scratch / "t473-start-guard"
    shutil.copytree(own / ".uak" / "bin", r.package / ".uak" / "bin")
    place, first = r.package / ".uak" / "bin" / "guard", '  gb_look' + NL + '  guard_read_bound "$1" ||'
    text, n, told = guard_text(r), 0, []
    whole = ["1000 1", "2000 2", "3000 3"]
    own_stat = '< "/proc/${gb_st[0]}/stat";'   # (self, or $$ in the shell json_field_var starts)
    expect(text.count(first) == 1 and text.count("< /proc/uptime && ") == 1 and text.count(own_stat) == 1, "the guard reads its start in another way")
    text = text.replace(first, '  echo "gone $gb_pre $SECONDS" >&2' + NL + first)
    up, stat = r.scratch / "t473-uptime", r.scratch / "t473-stat"
    files = text.replace("< /proc/uptime && ", '< "$T473_UP" && ').replace(own_stat, '< "$T473_STAT";')
    up.write_text("5000.00 9000.00" + NL, encoding="utf-8", newline=NL)
    try:
        for shell, _limits, name in shells(r):
            place.write_text(files, encoding="utf-8", newline=NL)
            for what, start, says, wants in (("hundredths", "499850", "3", ["1500 2"]), ("thousandths", "4998500", "3", ["1500 2"]),
                                             ("another program's", "400000", "1", whole), ("nothing", "", "1", whole)):
                stat.write_text("77 (bash) R " + "1 " * 18 + start + " 5 6" + NL, encoding="utf-8", newline=NL)
                rc, out, err, _s = ask(r, shell, "ls", {"SECONDS": says, "T473_UP": up.as_posix(), "T473_STAT": stat.as_posix()})
                n += 1
                # (a second may also end after the time is taken and before it is printed: SECONDS says one more)
                right = ["gone " + w for w in wants] + ["gone %s%d" % (w[:-1], int(w[-1]) + 1) for w in wants]
                expect(rc == ALLOW and err.strip() in right, "%s (%s): rc %s %r, want one of %s" % (what, name, rc, (out + err)[:200], right))
            if WINDOWS or Path("/proc/self/stat").exists():   # this machine's own: SECONDS=3 is not what it says
                place.write_text(text, encoding="utf-8", newline=NL)
                for turn in range(3):
                    rc, out, err, _s = ask(r, shell, "ls", {"SECONDS": "3"})
                    gone = int((re.findall(r"^gone (-?\d+) ", err) or ["9999"])[0])
                    if gone < 2500:
                        break
                n += 1
                told.append("%d ms" % gone)
                expect(rc == ALLOW and 0 <= gone < 2500, "this machine (%s): rc %s %r, want under 2500 ms gone" % (name, rc, (out + err)[:200]))
            # The shell json_field_var starts for an escape it cannot read (UAK-474), 1.2 s after the guard began: they count,
            # with the short payload (builtins) and with the long one (awk). macOS counts them by SECONDS.
            asks = '(check_bash "'
            expect(text.count(" " + asks) == 2, "json_field_var asks in another way")
            place.write_text(text.replace(" " + asks, " sleep 1.2; " + asks), encoding="utf-8", newline=NL)
            for what, pad in (("short", ""), ("long", "x" * 5000)):
                for turn in range(3):
                    rc, out, err, _s = ask(r, shell, "echo " + pad + "\ud83d")
                    gone = int((re.findall(r"^gone (-?\d+) ", err) or ["-1"])[0])
                    if 1000 <= gone < 3000:
                        break
                n += 1
                expect(rc == BLOCK and 1000 <= gone < 3000 and "cannot read an escape" in err and len(err.splitlines()) == 2,
                       "a shell of its own, %s (%s): rc %s %r, want 1000 to 3000 ms gone and one refusal" % (what, name, rc, (out + err)[:300]))
    finally:
        r.package = own
    return "%d checks; here %s%s" % (n, ", ".join(told) or "no /proc", skipped(r))


def a_loop_looks_at_the_clock(r):
    """The loops of the two rules that read words one by one: with the time gone at their first turn, they stop there."""
    text, own, n = guard_text(r), r.package, 0
    gone = "gb_end=0; "
    rows = [("the segments", "    while IFS= read -r seg; do" + NL + "      ", "env A=1 ls"), ("the words", "      for w do" + NL + "        ", "env A=1 ls"),
            ("the prefix", "      while [ $# -gt 0 ]; do" + NL + "        ", "env A=1 ls"),
            ("the redirections", "          while :; do" + NL + "            ", "env A=1 ls > o"),
            ("ps", '        ps)' + NL + "          while [ $# -gt 0 ]; do" + NL + "            ", "ps aux")]
    places = [("guard", what, at, cmd) for what, at, cmd in rows]
    places += [("lib/guard_credential_paths.sh", "the paths found", "    IFS=$gr_ifs" + NL + "    ", "cat ~/.config/x"),
               ("lib/guard_credential_paths.sh", "the places", "  for e in $gr_pl; do" + NL + "    ", "cat ~/.config/x")]
    # (and one step that is no program: the words left by the awk of no_colons are read one by one by hooks_path_off)
    places += [("guard", "the words beside the hooks' path", '"\\001uak-nc-long" : "\\001uak-nc-end") }\' 2>/dev/null)' + NL + "    ", GIT + " config user.name x " + "y " * 600)]
    try:
        for i, (part, what, at, cmd) in enumerate(places):
            r.package = r.scratch / ("t473-loop-%d" % i)
            shutil.copytree(own / ".uak" / "bin", r.package / ".uak" / "bin")
            p = r.package / ".uak" / "bin" / part
            body = p.read_text(encoding="utf-8")
            expect(body.count(at + LOOK) == 1, "%s: the loop has no look at the clock (%d)" % (what, body.count(at + LOOK)))
            p.write_text(body.replace(at + LOOK, at + gone + LOOK + "; echo went on >&2"), encoding="utf-8", newline=NL)
            for shell, _limits, name in shells(r):
                rc, out, err, _s = ask(r, shell, cmd, {"UAK_TEST_SHORT": "1024"})   # (bash 3.2 reads redirections by awk)
                n += 1
                expect(rc == BLOCK and LATE in err and "went on" not in err, "%s (%s): rc %s %r" % (what, name, rc, (out + err)[:200]))
    finally:
        r.package = own
    # and every loop of the shell part of the two has one
    rule = re.search(r"(?ms)^guard_rule_environment_dump\(\) \{\n(.*?)^\}\n", text).group(1)
    lib = (own / ".uak" / "bin" / "lib" / "guard_credential_paths.sh").read_text(encoding="utf-8")
    for name, body in (("guard_rule_environment_dump", rule), ("guard_credential_paths.sh", lib)):
        body = re.sub(r"(?ms)\bawk (?:-v \S+ )*'.*?'(?= 2>/dev/null)", "awk", body)
        loops = re.findall(r"(?m)^(?!\s*#)[^\n]*\b(?:for \w+ (?:in [^;\n]*; )?do|while [^\n]*?; do)\b[^\n]*(?:\n[^\n]*){0,2}", body)
        expect(len(loops) >= 5, "%s: only %d loops were found" % (name, len(loops)))
        for x in loops:
            expect(LOOK in x, "%s: a loop with no look at the clock: %r" % (name, x[:160]))
            n += 1
    return "%d checks%s" % (n, skipped(r))


# Processes of one call, the guard's own bash too, as counted before UAK-473.
BEFORE = [("ls -la src", 1), (GIT + " status", 1), (PAGE300, 17)]


def a_quick_command_costs_no_process_more(r):
    if bash_major(r) < 4:
        return "SKIPPED: the bash first in PATH is not bash 4 or later (bash 3.2 cannot tell its processes apart); counted on Linux"
    told = []
    for cmd, before in BEFORE:
        n, out = processes(r, folder(r), [(r.package / ".uak" / "bin" / "guard").as_posix(), "bash", "claude"], bash_payload(cmd))
        expect(out.returncode == ALLOW, "%r: rc %s %s" % (cmd[:30], out.returncode, out.stderr[-200:]))
        expect(n <= before, "%r takes %d processes, before UAK-473 %d" % (cmd[:30], n, before))
        told.append(n)
    return "%s processes" % ", ".join(map(str, told))


SAYS = "UAK_GUARD: blocked · "
ASKS = '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"UAK_GUARD: %s Run it only if the human asked for exactly this."}}' + NL
ORDINARY = [(c, ALLOW, "", "") for c in (
    "ls -la src", GIT + " status", COMMIT, "npm test", "cd web && npm ci && npm run build", GIT + ' add -A && ' + GIT + ' commit -m "feat: add the list of tasks"',
    GIT + " " + PUSH + " origin feat/a", 'gh pr create --title "a b c" --body "What and why"', "python3 -m pytest -q tests", GIT + " log --oneline -20",
    'rg -n "foo bar" src | head', "docker compose up -d", 'for f in *.md; do wc -l "$f"; done', "cp .env.example .env", PAGE300)]
ORDINARY += [
    (GIT + " " + PUSH + " --force", BLOCK, "", SAYS + "forced push rewrites shared history. Use git merge --no-edit origin/main and a normal push." + NL),
    ("cd a; " + GIT + " reset --hard", BLOCK, "", SAYS + "git reset --hard destroys uncommitted work. Use git stash or a wip: commit." + NL),
    ("cat .env", BLOCK, "", SAYS + ".env holds secrets and never enters context. Read .env.example or ask which variable exists." + NL),
    ("sudo ls", BLOCK, "", SAYS + "sudo needs the human: ask them to run it themselves. Never ask for or use their password." + NL),
    ("UAK_HU" + "MAN=Ana bash .uak/bin/uak plan p.md", ALLOW, ASKS % "UAK_HUMAN is human authority (plan, allow, retire, register-reviewer, land, handover of another agent's task, a human integrate).", "")]


def ordinary_commands_answer_as_before(r):
    """20 commands read in time: the exit code and every byte said are those of the guard before UAK-473."""
    n = 0
    for shell, _limits, name in shells(r):
        for path, env in SHORT_PATHS:
            for cmd, rc, out, err in ORDINARY:
                got = ask(r, shell, cmd, env)
                n += 1
                expect(got[:3] == (rc, out, err), "%r (%s, %s): %r, before %r" % (cmd[:60], name, path, got[:3], (rc, out, err)))
    return "%d answers%s" % (n, skipped(r))


TESTS = [the_limit_is_under_every_hook_timeout, a_slow_awk_is_refused_after_its_first_call, a_quick_refusal_is_in_the_black_box, an_escape_with_no_reading_is_refused_once, no_program_starts_once_the_time_is_gone, the_time_before_the_first_look_is_told_right,
         a_loop_looks_at_the_clock, a_quick_command_costs_no_process_more, ordinary_commands_answer_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-bound-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            t = time.monotonic()
            try:
                print("PASS %s (%s; %.1f s)" % (test.__name__, test(runner), time.monotonic() - t), flush=True)
            except (Failure, AssertionError, subprocess.TimeoutExpired, OSError) as exc:
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:6000]), flush=True)
    print("GUARD_READ_BOUND_RESULT %s (%d guard calls)" % ("PASS" if ok_all else "FAIL", COUNT[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
