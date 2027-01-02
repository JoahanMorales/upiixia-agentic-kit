#!/usr/bin/env python3
"""UAK-506: no word that stands beside a start of the setup wizard turns the guard's refusal off, and an awk of that rule
that fails is never read as "allowed".
Why (2027-01-01, main dc7e10d35, no wizard live): `python3 .uak/bin/lib/setup.py` was refused and
`echo schema[ x; python3 .uak/bin/lib/setup.py` allowed. The awk of wizard_mentioned made a pattern of each word with a
sign of a glob; `schema[` is none, so the awk ended with an error, printed nothing, and nothing printed was "allowed".

Every command is only shown to the guard, in a throwaway Git folder, never run. The start rows are those of
test_setup_trust.py and test_guard_read_length.py, imported. The awks are those the machine has (mawk, gawk, busybox,
original-awk); the output names them.

Run: python3 kit/.uak/tests/test_guard_wizard_awk_fails.py [--case NAME] [--package KIT]"""
import argparse
import contextlib
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import test_guard_read_length as length
from test_hack import Runner, expect, resolve_binary
from test_setup_trust import BLOCKED
from test_v592 import bash_payload, processes

ALLOW, BLOCK, NL, WINDOWS = length.ALLOW, length.BLOCK, length.NL, length.WINDOWS
LINUX = sys.platform.startswith("linux")
START = length.WIZARD_STARTS[0]
BROKEN = ["echo schema[ x", "echo schema[ schema[] x[", "ls a[b", "echo '[^]'", "echo [z-a]", ": x[[:alpha:"]
# The same words inside quotes: [^] is in single ones already.
QUOTED = [form % words for words in ("schema[ x", "schema[ schema[] x[", "a[b", "[^]", "[z-a]", "x[[:alpha:") for form in ("echo '%s'", 'echo "%s"')]
STARTED, UNDECIDED = "the setup wizard performs a human's acts", "the guard could not decide this command: the awk that reads"
ODD = "a command with a [ ] the guard cannot be sure of is refused instead of let through. It is this one: ["
HOW = "Check that awk works (awk 'BEGIN { print 1 }')"


def started(r, cmd, env=None, what=""):
    rc, out, err, _ = length.ask(r, r.bash, cmd, env)
    expect(rc == BLOCK and not out and STARTED in err and len(err.splitlines()) == 1,
           "%s%r: rc %s, want the wizard's refusal alone: %r" % (what, cmd, rc, (out + err)[-400:]))


def unsure(r, cmd, env=None, what="", words=None):
    """Live: refused, by the rules or for its doubtful square (words: what must be said)."""
    rc, out, err, _ = length.ask(r, r.bash, cmd, env)
    expect(rc == BLOCK and not out and (words in err if words else STARTED in err or ODD in err) and len(err.splitlines()) == 1,
           "%s%r: rc %s, want it refused: %r" % (what, cmd, rc, (out + err)[-400:]))


def passes(r, cmd, env=None, what=""):
    rc, out, err, _ = length.ask(r, r.bash, cmd, env)
    expect((rc, out, err) == (ALLOW, "", ""), "%s%r: rc %s, want it allowed in silence: %r" % (what, cmd, rc, (out + err)[-400:]))


def path_of(r, at):
    return {"PATH": "%s:%s" % (at, r.env["PATH"])} if at else {}


class live:
    """A wizard is live for the folder the guard is asked in: its port file names this process."""

    def __init__(self, r):
        self.port = length.folder(r) / ".git" / "uak-wizard.port"

    def __enter__(self):
        self.port.write_text("%d 41234\n" % os.getpid(), encoding="utf-8")

    def __exit__(self, *args):
        self.port.unlink()


def reader(r, names=("globre", "gcost", "shorter", "globm")):
    """The functions of the guard's awk that say whether a glob matches a name, as a text (or those of other names)."""
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    parts = [re.search(r"(?ms)^    function %s\(.*?^    \}\n" % f, text) for f in names]
    expect(all(parts), "wizard_mentioned has not all of %s" % (names,))
    return "".join(p.group(0) for p in parts)


def run_awk(r, at, program, rows):
    """(exit code, its lines, stderr) of an awk program for the rows "NAME GLOB"."""
    src = r.scratch / "t506.awk"
    src.write_text(program, encoding="utf-8", newline=NL)
    got = subprocess.run(["awk", "-f", src.as_posix()], input=(NL.join("%s %s" % x for x in rows) + NL).encode("utf-8"),
                         capture_output=True, env=dict(r.env, LC_ALL="C", **path_of(r, at)), timeout=90)
    return got.returncode, got.stdout.decode("utf-8", "replace").split(), got.stderr.decode("utf-8", "replace")


NAMES = ["setup.py", "install.sh", "uak-wizard.key", "uak-wizard.launchers"]
# A word and whether the rule takes it for setup.py. A square that is not surely a well formed class is a * from there on:
# the signs that made it clear (quotes, a blank in them, a capital) are gone when the word is read.
WORDS = [("setup[", 1), ("setup.p[y", 1), ("setup.py[]", 1), ("setup.py[^]", 1), ("[]setup.py", 1), ("setup.p[^", 1), ("setup.p[a-", 1), ("s{etup.py,[", 1),
         ("setup.p[[:alpha:]", 1), ("setup.p[[:alpha:", 1), ("setup.p[[.y.", 1), ("setup.p[[=", 1), ("setu[z-a].py", 1), ("setup.[z-.]y", 1), ("[", 1), ("[[[[[[[[", 1), ("[s]etup.p[[.y", 1),
         ("[sz-a]etup.py", 1), ("[z-as]etup.py", 1), ("[^z-a]etup.py", 1), ("[!z-a]etup.py", 1), ("[s[:foo:]]etup.py", 1), ("[[.s.]]etup.py", 1), ("[!q]etu[", 1), ("[!s]etu[", 1), ("[!9]etu[", 1),
         ("[[=s=]]etup.py", 1), ("[s[:]etup.py", 1), ("setup[[.period.]]py", 1), ("[a-[.z.]]etup.py", 1), ("[[:digit:]-s]etup.py", 1),
         ("[^z-t]etup.py", 1), ("[z-t]etup.py", 1), ("[z-p]etup.py", 1),
         ("se[a-c-y]up.py", 1), ("setup[]sp*]py", 1), ("setup[[:alpha:]-e?]py", 1), ("setup[[:alpha:]pa-ct?]py", 1), ("setup[]*-a]py", 1), ("setup[]?-a]py", 1), ("setup[]%-*]py", 1), ("setup[]0-[?]py", 0), ("setup[sp*]py", 0),   # (as main read them, or one of its awks)
         # what stands before the square, or a class that is surely well formed, says no
         ("x[", 0), ("a[b", 0), ("sety[p", 0), ("setu[0-9].p[", 0), ("setup.p[y]x", 0), ("setu[a-o].py", 0), ("s[a]tup.p[", 0), ("schema[", 0), ("setupx[z-a]", 0)]
# All that a pattern may hold: small letters, - and . (alone, in a class), what ? and * are in a pattern, the two ends.
PATTERN = re.compile(r"\^(?:[a-z-]|\\\.|\.\*?|\[\^?(?:[a-z]-[a-z]|[a-z])*\.?-?\])*\$")
SHELL = 'LC_ALL=C; while IFS=" " read -r a g; do if [[ $a == $g ]]; then echo 1; else echo 0; fi; done'


def odd_words(rnd, n):
    """Names with up to three places turned into a glob, well formed or not. No ! (the rule reads it as a character, as
    main does) and no backslash (the rule takes them out before)."""
    rows = []
    for _ in range(n):
        name = rnd.choice(NAMES)
        bits = list(name)
        for _ in range(rnd.randint(1, 3)):
            i = rnd.randrange(len(bits))
            c = name[i]
            inside = "".join(rnd.choice([c, c, "z-a", "a-z", "[", "]", "^", "-", ":", "[:alpha:]", "[:foo:]", "[.%s.]" % c, "[=%s=]" % c, "[:", "[.", "a",
                                         "-z", "\u00e9", "*", "?", "]-a", "--/", "a-~", "%s-\u00e9" % c, "\x01", "[:punct:]", "/-"]) for _ in range(rnd.randint(0, 3)))
            bits[i] = rnd.choice(["[%s]" % inside] * 6 + ["[%s" % inside, "[^%s]" % inside, "*", "?", "["])
        rows.append((name, "".join(bits)))
    return rows


def a_square_that_never_closes_turns_nothing_off(r):
    """What was seen; the rule's reader of globs on words that are no pattern, which ends well on each awk and never says
    no where the shell says yes; and, with a wizard live, the reads of its key beside such a word."""
    started(r, START)
    started(r, "echo schema[ x; " + START)
    passes(r, "echo schema[ x; python3 app.py setup")
    for word, yes in WORDS[-10:-7] if WINDOWS else WORDS[-18:]:
        (started if yes else passes)(r, "python3 .uak/bin/lib/" + word)
    with live(r):
        for cmd in ("echo schema[ x; cat .git/uak-wizard.key", "cat .git/uak-wizard.key a[b", "echo setup[ [z-a]; cat .git/uak-w*[]y", "cat .git/uak-wizard.[!z-a]ey"):
            rc, out, err, _ = length.ask(r, r.bash, cmd)
            expect(rc == BLOCK and STARTED in err and length.READS_KEY in err, "live, %r: rc %s %r" % (cmd, rc, err[-300:]))
        unsure(r, "cat .git/config schema[ a[b [z-a]", words=ODD + " a[b")
    rnd, told = random.Random(506), []
    odd = odd_words(rnd, 300 if WINDOWS else 3000)
    bash = subprocess.run([r.bash, "-c", SHELL], input=(NL.join("%s %s" % x for x in odd) + NL).encode("utf-8"), capture_output=True,
                          env=dict(r.env, LC_ALL="C"), timeout=60).stdout.decode().split() if LINUX else []
    for awk, at in length.awks(r):
        for spent, is_live in ((0, 0), (0, 1), (99999, 0), (99999, 1)):   # (99999: past the sum of costs a long glob is made short)
            program = reader(r) + "BEGIN { live = %d; GB = %d } { print (globm($1, $2) > 0) }" % (is_live, spent)
            rows = [("setup.py", w) for w, _ in WORDS] + odd
            rows += [("setup.py", "setu[" + "x" * 300), ("setup.py", "setu[]" + "p" * 300), ("setup.py", "setu[z-a" + "x" * 300 + "].py"), ("setup.py", "setup" + "[" * 300),
                     ("setup.py", "setu[[:foo" + "x" * 300), ("setup.py", "setu[[.p.]" + "x" * 300 + "].py"), ("setup.py", "sety[" + "x" * 300)]
            rc, said, err = run_awk(r, at, program, rows)
            what = "%s, live %d, %d spent" % (awk, is_live, spent)
            expect(rc == 0 and not err and len(said) == len(rows), "%s: the awk ended with %s after %d of %d words: %r" % (what, rc, len(said), len(rows), err[-300:]))
            wrong = ["%s: %s" % (w, got) for (w, yes), got in zip(WORDS, said) if int(got) != yes]
            expect(not wrong, "%s: not read as said: %s" % (what, ", ".join(wrong)))
            expect(said[-7:] == ["1"] * 6 + ["0"], "%s: a long word: %s" % (what, said[-7:]))
            less = [x for x, got, sh in zip(odd, said[len(WORDS):], bash) if sh == "1" and got == "0"]
            expect(not less, "%s: %d words the shell reads as the name and the rule does not: %s" % (what, len(less), less[:5]))
        rc, said, err = run_awk(r, at, reader(r) + "{ print globre($2) }", odd)
        other = [x for x in said if not PATTERN.fullmatch(x)]
        expect(rc == 0 and len(said) == len(odd) and not other, "%s: patterns with more in them than the signs of a name: %s %r" % (awk, other[:5], err[-300:]))
        told.append(awk)
    return "%d words on %s%s" % (len(odd) + len(WORDS) + 7, ", ".join(told), "; the shell's own answer for %d" % len(bash) if bash else "")


# A sign in a square, quoted in each way, and what it does to the square once the quotes are gone.
QUOTES = ["'%s'", '"%s"', "$'%s'", "\\%s"]
CUTS = [" ", ";", "|", "&", "(", ")", "<", ">", "\t"]
FILES = ["cat .git/uak-wizard.ke[y%s]", "cp .git/uak-wizard.ke[%sy] /tmp/x", "rm .git/uak-wizard.por[t%s]", "mv .git/uak-wizard.[%sp]ort x", "cd .git && cat uak-wizard.[k%s]ey",
         "cat .gi[t%s]/uak-wizard.key", "rm .gi[t%s]/uak-wizard.port", "find .git -name uak-wizard.ke[y%s] -delete"]
STARTS = ["python3 .uak/bin/lib/setu[p%s].py", "bash instal[l%s].sh --wizard", "cd .uak/bin/lib && python3 se[%st]up.py", "cd .uak/bin/lib; ./s[e%s]tup.py"]
# Live, a start whose folder or first letters hold the square (main refused these only because its awk ended).
LIVE_STARTS = ["python3 .uak/bin/li[b%s]/setup.py"]


# One command for each way a square hides a name: (command, refused with no wizard live too).
WAYS = [("cat .git/uak-wizard.ke[y\\]]", 0), ("cat .git/uak-wizard.ke[y']']", 0), ('cat .git/uak-wizard.ke[y"]"]', 0), ("cat .git/u[B-l]k-wizard.key", 0),
        ("python3 .uak/bin/lib/setu[\\^p].py", 0), ('python3 "a b c" .uak/bin/lib/setu[\\^p].py', 0), ("python3 .uak/bin/lib/setu{p,[}.py", 1),
        ("python3 .uak/bi[n' ']/lib/setup.py", 0), ("cd .uak/bin/li[b' '] && python3 setup.py", 0), ("cd .uak/bin/l[i' ']b && python3 setup.py", 0),
        ("python3 .uak/bin/lib/[' 's]etup.py", 0), ("bash ./[' 'i]nstall.sh --wizard", 0), ("bash [' 'i]nstall.sh --wizard", 0),
        ("cat .git/uak-wizard.ke[[:digit:]'  a b 'y]", 0), ("cat .gi[t\\-a]/uak-wizard.key", 0), ("cd .gi[t' '] && cat uak-wizard.key", 0), ("cat .[g' ']it/uak-wizard.key", 0),
        ("find .git -name uak-wizard.por['&'t] -delete", 0), ("rm -rf .gi[t' '] .git/x", 0), ("cat .git/u[' 'a]k-wizard.key", 0), ("cp .gi[t';']/uak-wizard.port x", 0),
        ("python3 -c 'import glob; open(glob.glob(\".git/ua[k ]-wizard.key\")[0])'", 0),
        # review of 3d2ab3b16: a name with no square of its own, behind a [ of the same word
        ("cat {[,.git/uak\\-wizard.key}", 0), ("cat {[,.git/uak'-'wizard.key}", 0), ('cp {[,.git/uak"-"wizard.key} /tmp/x', 0), ("rm -f {[,.git/uak\\-wizard.port}", 0),
        ("cat .git/h[[:lower:]]oks/../uak\\-wizard.key", 0), ("rm .git/h[[:lower:]]oks/../uak'-'wizard.port", 0), ("cd .git && cat {[,uak\\-wizard.key}", 0),
        ("node -e \"console.log(require('fs').readFileSync(['.git/uak\\-wizard.key'][0],'utf8'))\"", 0),
        ("python3 -c \"import urllib.request as u; r=u.Request(W+P); r.headers['X-uak-token']=K; u.urlopen(r)\"", 1), ("node -e \"h={}; h['X-UAK-token']=k; fetch(w+p,{headers:h})\"", 1),
        # … a separator in the class and then a - or NAME=
        ("cat .gi[t\\;-]/uak-wizard.key", 0), ("cat .gi[t';'-]/uak-wizard.key", 0), ("cat .g[i'|'-]t/uak-wizard.key", 0), ("cat .gi[t';-']/uak-wizard.key", 0), ("cp .gi[t'|a'=]/uak-wizard.key /tmp/x", 0),
        # … and what main refused only because its awk ended
        ("python3 {.uak/bin/lib/setup.py,[}", 0), ("python3 .uak/bin/[l]ib/setu['|'p].py", 0), ("echo 1 > .g[*i';']t/uak-wizar[=d].port", 0), ("cat .git/x setup%5b", 0), ("cat .git/x '\\x5b'setup", 0),
        # seen only in the second reading, the text without its quoted prose
        ('python3 "a b c" -m setup', 1), ("python3 -W 'ignore this warning' -m setup", 1), ('python3 "a b c" .uak/bin/lib/setup.py', 1)]
# Squares beside the git directory that name no record file, and other uses of a square.
NO_NAME = ["cat .git/config a[1] x[2]", "cat .git/uak-wizard.ke[0-9]", "cd .git && [ -f config ] && cat config", "cd .git && [[ -f config && -d hooks ]] && ls", "cd .git && for i in 1; do [ -f x ]; done",
           "cd .git && curl -d '{\"a\":[\"x\",\"y\"]}' http://localhost:3000/", "find . -name '*.[jt]s' -delete", "rm -rf build/[a-z]*", "cat .git/config | tr '[:upper:]' '[:lower:]'", "echo '- [ ] setup' >> .git/x"]
# The same, which pass with no wizard live and are refused with one (main let the last four by).
NO_NAME_ODD = ["cat .git/config a[1] x[", "cat .git/hooks/pre[c", "cd .git && grep '\\[core\\]' config", "cd .git && tool '\\[core\\]' config", "cat .git/config \"[1, 2]\"", "cat .git/x a[b' ']"]


def doubtful(windows):
    """(kind, command, refused with no wizard live too) of every family the review of b7dc7847a found open."""
    rows, k = [], 0
    def put(kind, sign, n):
        nonlocal k
        for _ in range(n):   # (each sign in the next files and starts, in turn)
            rows.append((kind, FILES[k % len(FILES)] % sign, False))
            k += 1
        rows.append((kind, STARTS[k % len(STARTS)] % sign, kind != "a quoted separator" or k % len(STARTS) < 2))
    for quote in QUOTES:
        for cut in CUTS:
            put("a quoted separator", quote % cut, 2)
        put("a quoted -", quote % "-" + "a", 3)
        put("a quoted -", quote % "-" + "#", 1)
    rows += [("a quoted separator", FILES[i] % "'  a b '", False) for i in (0, 2, 4, 5)] + [("a quoted separator", x % q, False) for x in LIVE_STARTS for q in ("' '", "'  a b '", "\\;")]
    for name in ("[:foo:]", "[:ALPHA:]", "[:alph:]", "[=q=]", "[.q.]"):
        put("no class of that name", name, 3)
    for pair in ("z-a", "Z-a", "t-k", "9-0", "a-Z"):
        put("a range backwards", pair, 2)
    return rows[::5] if windows else rows


def a_doubtful_square_is_refused_as_on_main(r):
    """Review of b7dc7847a: a quoted - in a class (read as a range backwards), a quoted blank or separator (the word is cut
    there) and a class with no known name made the rule lose a name the shell matches, and main refused. And what the rule
    sees only in its second reading, the text without its quoted prose."""
    lost = []
    for is_live in (False, True):
        with live(r) if is_live else contextlib.nullcontext():
            for cmd, always in WAYS[::4] if WINDOWS else WAYS:
                if always or is_live:
                    rc, out, err, _ = length.ask(r, r.bash, cmd)
                    if not (rc == BLOCK and (STARTED in err or is_live and ODD in err)):
                        lost.append("%s%r" % ("live, " if is_live else "", cmd))
            expect(not (is_live and lost), "%d not refused: %s" % (len(lost), "; ".join(lost)))
            for cmd in NO_NAME[::4] if WINDOWS else NO_NAME:
                passes(r, cmd, what="live, " if is_live else "")
            for cmd in NO_NAME_ODD[::4] if WINDOWS else NO_NAME_ODD:
                unsure(r, cmd, what="live, ", words=ODD) if is_live else passes(r, cmd)
    rows, n, told, open_ = doubtful(WINDOWS), 0, [], {}
    for i, (awk, at) in enumerate(length.awks(r)):
        env = path_of(r, at)
        if i and os.path.samefile(shutil.which("awk"), shutil.which(awk) or os.devnull):
            continue   # (the machine's awk again)
        with live(r):
            for kind, cmd, _ in rows[i::4] if i else rows:
                rc, out, err, _ = length.ask(r, r.bash, cmd, env)
                n += 1
                if not (rc == BLOCK and (STARTED in err or ODD in err)):
                    open_.setdefault(kind, []).append("%s, live: %r rc %s %r" % (awk, cmd, rc, (out + err)[-120:]))
        for kind, cmd, always in rows[i::4] if i else rows:
            if always:
                rc, out, err, _ = length.ask(r, r.bash, cmd, env)
                n += 1
                if not (rc == BLOCK and STARTED in err):
                    open_.setdefault(kind, []).append("%s, none live: %r rc %s %r" % (awk, cmd, rc, (out + err)[-120:]))
        told.append(awk)
    expect(not open_, "; ".join("%s: %d not refused, as %s" % (kind, len(x), x[0]) for kind, x in open_.items()))
    return "%d answers on %s" % (n, ", ".join(told))


# Texts for the look a command gets while a wizard is live, and the first doubtful square it must name ("" for none).
LOOKS = [(x, "") for x in ("a", "]", "a] b]", "x[a]", "x[^a]", "x[!a]", "[a-z]", "[A-Z0-9_]", "[a-zA-Z]", "[a-]", "[-a]", "[^-a]", "[^a-c-]", "[-a-c]", "[a-a]", "[.]", "[a.,/+@%=:_9]", "[[:alpha:]]", "[^[:space:]x]", "[-[:digit:]]", "[[:digit:]-]",
                           "[[:alpha:][:digit:]]", "[a[:upper:]b-d]", "[:alpha:]", "[1][2]", "a[1]=x", "[ -f x ]", "[ -f x ];", "[[ -f x ]]", "if [[ a == [a-z]* ]]; then", "[ x ] && [ y ]", "([ x ])", "sh -c '[ -f x ]'", "- [ ] x",
                           "a\n[ -f\tx\n]", "$([ x ])", "[ `a` ]",
                           "'[1, 2]'", "'[[1,2],[3]]'", "'{\"a\":[\"x-y\", \"b c\"], \"d\" : [ {\"e\":[1]} ]}'", "x '[1, 2]' '[3, 4]'", "\"a\" '[1, 2]'", "\"it's\" '[1, 2]'", "it\\'s '[1, 2]'", "\\\\'[1, 2]'", "${a_1} \"${b}\" '[1, 2]'", "$(x '[1, 2]')",
                           "'[1.5, +2, \"a_b/c\"]'")] + [
    (x, y or x) for x, y in (("[", ""), ("x[", "["), ("x[]", "[]"), ("[^]", ""), ("[!]", ""), ("[]a]", ""), ("[a b]", ""), ("x [a", "[a"), ("[a] x[b", "[b"), ("[z-a]", ""), ("[a-Z]", ""), ("[A-z]", ""), ("[a-9]", ""), ("[0-a]", ""), ("[9-0]", ""), ("[a-c-e]", ""),
                             ("[--]", ""), ("[a--]", ""), ("[--a]", ""), ("[.-9]", ""), ("[+-a]", ""), ("[a-.]", ""), ("[[:foo:]]", ""), ("[[:ALPHA:]]", ""), ("[[.a.]]", ""), ("[[=a=]]", ""), ("[[:alpha:]", ""), ("[[:alpha:]-z]", ""), ("[a-[:alpha:]]", ""),
                             ("[[a]", ""), ("[a[b]", ""), ("[a\\]", ""), ("[a\\]]", ""), ("['a']", ""), ("[\"a\"]", ""), ("[$a]", ""), ("[`a`]", ""), ("[a\tb]", ""), ("[a;b]", ""), ("[a|b]", ""), ("[a&b]", ""), ("[(a]", ""), ("[a)]", ""), ("[<]", ""), ("[>]", ""),
                             ("[{]", ""), ("[}]", ""), ("[*]", ""), ("[?]", ""), ("[#]", ""), ("[~]", ""), ("[a!]", ""), ("[\u00e9]", "["), ("[^^]", ""), ("x[ a ]", "[ a ]"), ("[ x", ""), ("[ x]", ""), ("[[ x ]", ""), ("[[ x ]]y", ""), ("[ x[[:alpha:]]", "[ x["), ("[ x ]y", ""), ("[ x ] [ y", "[ y"), ("{[ a ]", "[ a ]"), ("] [ x", "[ x"),
                             # no plain JSON data in one pair of single quotes
                             ("\"[1, 2]\"", "[1, 2]\""), ("'x[1, 2]'", "[1, 2]'"), ("'{[1, 2]}'", "[1, 2]}'"), ("'\"[1, 2]\"'", "[1, 2]\"'"), ("'[1, 2]x'", "[1, 2]x'"), ("'[1, 2'", "[1, 2'"), ("'1 ], [2, 3, [4]'", "[2, 3, [4]'"), ("'[[1, 2]'", "[[1, 2]'"), ("'[1, 2]]'", "[1, 2]]'"),
                             ("'] [1, 2, ['", "[1, 2, ['"), ("'[1, 2'']'", "[1, 2'']'"), ("'[1, 2]", "[1, 2]"), ("$'[1, 2]'", "[1, 2]'"), ("\\'[1, 2]'", "[1, 2]'"), ("\"'[1, 2]'\"", "[1, 2]'\""), ("\"$(x '[1, 2]')\"", "[1, 2]')\""), ("# ' '[1, 2]'", "[1, 2]'"),
                             ("\"'\" [1\" \"] \"'\"", "[1\" \"] \"'\""), ("x # '\ny 'a' [1\" \"] 'b'", "[1\" \"] 'b'"), ("x <<E\n'\nE\ny 'a' [1\" \"] 'b'", "[1\" \"] 'b'"), ("$'\\'' '[1, 2]'", "[1, 2]'"), ("\"$(a '\"' b)\" 'c' [1\" \"] 'd'", "[1\" \"] 'd'"),
                             ("\"`a '\"' b`\" 'c' [1\" \"] 'd'", "[1\" \"] 'd'"), ("\"${a:-'\"'}\" 'c' [1\" \"] 'd'", "[1\" \"] 'd'"))] + [
    ("'[1, %s2]'" % x, "[1, %s2]'" % x) for x in "\\$`*?!^~#()<>|&;=\n\t"]
# Is there a class in the word that an awk may not read as a pattern?
BREAKS = [("[a", 1), ("[z-a]", 1), ("[a-c-e]", 1), ("[--a]", 1), ("[[.a.]]", 1), ("[[:foo:]]", 1), ("[[:alpha:]-z]", 1), ("[a-[:alpha:]]", 1), ("[]a-{]", 1), ("[]-|]", 1), ("[]0-?a]", 1), ("[]+-?a]", 0), ("[[:alpha:]s-|]", 1), ("[]-a-c]", 1), ("[", 1), ("a]b[]", 1),
          ("[a-{]", 0), ("[a-z]", 0), ("[-a-c]", 0), ("[a-]", 0), ("[[:alpha:]-]", 0), ("[-[:alpha:]]", 0), ("[]a]", 0), ("[^]a]", 0), ("{rows:[[1,2],[3]]}", 0), ("a]b", 0), ("", 0)]
# A record file or a start inside plain JSON data, as data and as code, and what main dc7e10d35 answers while a wizard is live
# for each of HELD (2: refused).
HELD = [".git/uak-wizard.key", ".git/uak-wizard.port", "python3 .uak/bin/lib/setup.py"]
IN_JSON = [("node -e '[\"%s\"][0]'", "222"), ("python3 -c '[\"%s\", [1]]'", "222"), ("bash -c 'cat %s [1, 2]'", "202"), ("cat '[\"%s\", [1, 2]]'", "002"), ("echo '{\"a\":[\"%s\"],\"b\":[1,2]}'", "002"),
           ("echo '[1, 2]'; cat %s", "202"), ("cat .git/config '[1, 2]' %s", "202")]


def a_live_wizard_refuses_what_is_no_plain_square(r):
    """The look at the raw text, on each awk; a word that main's own pattern could not be made of is left by nobody, and the
    others get main's answer; plain JSON data passes, and a name or a start in it is answered as on main."""
    rnd, told = random.Random(5063), []
    bits = ["[", "[", "[", "]", "]", "]", "^", "-", "-", ":", "[:alpha:]", "[:digit:]", "[:foo:]", "[.a.]", "[=a=]", "[:", "[.", "a", "z", "0", "9", "a-z", "z-a", "0-9", "{", "}", ",", "\u00e9", "*", "?", ".", "+", "(", "|", "$", "!", "/", "%", '"', "~", "[]", "[^]"]
    words = ["".join(rnd.choice(bits) for _ in range(rnd.randint(1, 8))) for _ in range(300 if WINDOWS else 3000)]
    for _ in range(300 if WINDOWS else 3000):
        k = rnd.randrange(8)
        words.append("setup.py"[:k] + "[" + "".join(rnd.choice(["-", "-", "0-9", "a-z", "a-c", "]", "[", "[:alpha:]", "*", "?"] + list("setup.y")) for _ in range(rnd.randint(1, 5))) + "]" + "setup.py"[k + 1:])
    look = reader(r, ("square", "plain", "json", "nojson")) + 'BEGIN { RS = "\\001" } { printf "%s\\001", square(nojson($0)) }'
    for awk, at in length.awks(r):
        src = r.scratch / "t506-look.awk"
        src.write_text(look, encoding="utf-8", newline=NL)
        got = subprocess.run(["awk", "-f", src.as_posix()], input="\001".join(x for x, _ in LOOKS).encode("utf-8"), capture_output=True, env=dict(r.env, LC_ALL="C", **path_of(r, at)), timeout=60)
        said = got.stdout.decode("utf-8", "replace").split("\001")[:-1]
        expect(got.returncode == 0 and len(said) == len(LOOKS), "%s: exit %s, %d of %d: %r" % (awk, got.returncode, len(said), len(LOOKS), got.stderr[-300:]))
        bad = ["%r: %r, want %r" % (x, g, y) for (x, y), g in zip(LOOKS, said) if not (g.startswith(y[:40]) if y else g == "")]
        expect(not bad, "%s: %d looks: %s" % (awk, len(bad), "; ".join(bad[:6])))
        rc, said, err = run_awk(r, at, reader(r, ("breaks",)) + "{ print breaks($2) }", [("x", w) for w in words])
        expect(rc == 0 and len(said) == len(words), "%s: %s %r" % (awk, rc, err[-300:]))
        rc, yes, err = run_awk(r, at, reader(r, ("breaks",)) + "{ print breaks($2) }", [("x", w) for w, _ in BREAKS])
        bad = ["%s: %s" % (w, x) for (w, y), x in zip(BREAKS, yes) if int(x) != y]
        expect(rc == 0 and len(yes) == len(BREAKS) and not bad, "%s: breaks(): %s %r" % (awk, bad, err[-300:]))
        kept = [("setup.py", w) for w, x in zip(words, said) if x == "0"]
        rc, said, err = run_awk(r, at, MAIN + reader(r) + "{ print (match($1, mainre($2)) > 0) (globm($1, $2) > 0) }", kept)
        expect(rc == 0 and len(said) == len(kept), "%s: main's awk ended at %r, which breaks() let by: %r" % (awk, (kept + [0])[len(said):][:1], err[-300:]))
        bad = ["%s %s" % (w[1], x) for w, x in zip(kept, said) if x in ("01", "10")]
        expect(not bad and len(words) // 3 < len(kept) < len(words) * 4 // 5 and said.count("11") > len(kept) // 20, "%s: of %d, %d differ from main: %s" % (awk, len(kept), len(bad), bad[:5]))
        told.append(awk)
    n = 0
    with live(r):
        for form, main in IN_JSON[::3] if WINDOWS else IN_JSON:
            for name, was in zip(HELD, main):
                rc, out, err, _ = length.ask(r, r.bash, form % name)
                n += 1
                expect(rc == int(was) and (rc == ALLOW or STARTED in err or ODD in err), "live, %r: rc %s, on main %s %r" % (form % name, rc, was, (out + err)[-300:]))
        for cmd in ("cat .git/config '[1, 2]'", "curl -d '{\"a\": [\"x-y\",[1,2]]}' http://localhost:3000/api/items"):
            passes(r, cmd, what="live, ")
        for word in ("[1, 2]", "'[\"a-b\", 2]'", "$'[1, 2]'", '"[\\"a\\"]"', "'[1, 2]; x'", "'[z-a]'"):   # (the second and the last are plain data, but a pattern of a word of them ended main's awk)
            unsure(r, "cat .git/config " + word, words=ODD)
        unsure(r, "cat .git/uak-wizard.key " + "a" * 2000 + " [b \u00e9" + "b c" * 20, words=ODD + "b   " + "b c" * 8 + "b (")   # (a long one is not read for more)
    for word in ("[1, 2]", "'[z-a]'", '"[\\"a\\"]"'):
        passes(r, "cat .git/config " + word)
    return "%d texts and %d words on %s, %d answers" % (len(LOOKS), len(words), ", ".join(told), n)


def beside(row, word, after):
    return row + (" " if row.endswith("&") else "; ") + word if after else word + "; " + row


def each_start_row_is_refused_with_a_broken_glob_beside_it(r):
    """Each row the rule refuses alone, with each broken word before it and after it, bare and in quotes."""
    rows, n, told = BLOCKED + length.WIZARD_STARTS, 0, []
    for i, (awk, at) in enumerate(length.awks(r)):
        env = path_of(r, at)
        if i and os.path.samefile(shutil.which("awk"), shutil.which(awk) or os.devnull):
            continue   # (the machine's awk again)
        for j, row in enumerate(rows):
            if WINDOWS and j % 4:
                continue
            if not i:
                started(r, row, env, "alone: ")
            words = BROKEN + QUOTED
            # every row with each kind of word; the other awks, and Windows, with one before and one after
            picked = [(w, (j + k) % 2) for k, w in enumerate(BROKEN)] + [(QUOTED[j % 12], 0), (QUOTED[(j + 5) % 12], 1)]
            if i or WINDOWS:
                picked = [(words[j % 18], 0), (words[(j + 7) % 18], 1)]
            for word, after in picked:
                started(r, beside(row, word, after), env, awk + ": ")
                n += 1
        told.append(awk)
    for word in [] if WINDOWS else BROKEN + QUOTED:   # every word on both sides, of one row
        for after in (0, 1):
            started(r, beside(START, word, after))
            n += 1
    return "%d rows, %d commands, on %s" % (len(rows), n, ", ".join(told))


def a_failing_awk_refuses_with_no_wizard_live(r):
    """An awk first in PATH that ends with an error, or that cannot be started: the command is refused and the sentence
    says so and how to look; a wizard is named as live only when one is. What the rule does not read passes."""
    if WINDOWS:
        return "skipped on Windows: no awk can stand in the place of the real one there"
    at = r.scratch / "t506-fails"
    at.mkdir()
    fake, env, n = at / "awk", path_of(r, at.as_posix()), 0
    # The first five fail for the program of this rule alone; the last two for every program, and there under bash 3.2 the
    # reader of the hook's payload, which is an awk too, may refuse first, in words of its own.
    alone = "#!/bin/sh\ncase \"$*\" in *'function globre('*) %%s;; esac\nexec %s \"$@\"\n" % shutil.which("awk")
    bodies = [(alone % ("exit %d" % k), k) for k in (2, 1, 126, 127)] + [(alone % "echo runs; exit 2", 2), ("#!/bin/sh\nexit 2\n", 2), ("#!/nowhere/sh\n", None)]
    for turn, (body, code) in enumerate(bodies):
        fake.write_text(body, encoding="utf-8")
        fake.chmod(0o755)
        for cmd in (START, "echo schema[ x; " + START, "bash install.sh --wizard", "cat docs/wizard.md"):
            for is_live in (False, True):
                if is_live:
                    with live(r):
                        rc, out, err, _ = length.ask(r, r.bash, cmd, env)
                else:
                    rc, out, err, _ = length.ask(r, r.bash, cmd, env)
                n += 1
                said = [x for x in err.splitlines() if "UAK_GUARD" in x]
                mine = UNDECIDED in "".join(said) and "(exit %s" % (code or "12") in said[0] and ("while a wizard is live" in said[0]) == is_live
                expect(rc == BLOCK and not out and len(said) == 1 and HOW in said[0] and (mine or turn >= 5 and "the guard could not read this command" in said[0]),
                       "%r, an awk %r, live %s: rc %s %r" % (cmd, body, is_live, rc, (out + err)[-500:]))
        for cmd in ("ls -la src", "echo a[1] b[") if turn < 5 else ():
            passes(r, cmd, env, "an awk that fails: ")
    return "%d answers" % n


# globre as it was on main dc7e10d35: what a well formed glob must go on saying.
MAIN = r'''function mainre(g,    out, i, c, inb) {
  out = ""; inb = 0
  for (i = 1; i <= length(g); i++) {
    c = substr(g, i, 1)
    if (inb) { out = out c; if (c == "]") inb = 0 }
    else if (c == "[") { out = out c; inb = 1 }
    else if (c == "*") out = out ".*"
    else if (c == "?") out = out "."
    else if (c ~ /[.+(){}|^$\\]/) out = out "\\" c
    else out = out c
  }
  return "^" out "$"
}
'''


def a_wellformed_glob_answers_as_on_main(r):
    """4,000 globs at random on each awk, by main's own reader and by this one; and start rows spelled with one."""
    rnd, rows, told = random.Random(5060), [], []
    for _ in range(400 if WINDOWS else 4000):
        name = rnd.choice(NAMES)
        bits = [c if rnd.random() < 0.7 else
                rnd.choice(["?", "*", "**", "[%s]" % c, "[%sx]" % c, "[x%s]" % c, "[^%s]" % c, "[^x]", "[]%s]" % c, "[^]x]", "[a-z]", "[a-m]", "[n-z]", "[^a-m]", "[!%s]" % c, "[[%s]" % (c if c.isalpha() else "x"),
                            "[[:lower:]]", "[[:alpha:]]", "[[:alnum:]]", "[[:digit:]]", "[[:punct:]]", "[^[:punct:]]", "[[:space:]%s]" % c, "[[:xdigit:]]", "[[:upper:]]", "[[:print:]]",
                            "[0-9%s]" % c, "[,-z]", "[+-.]", "[ab%sab]" % (c if c.isalpha() else "x"), "[%s-]" % c, "[-%s]" % c, "[._%s]" % c, "", "9", "]", "+", "{", "(", "|", "$", "^", "%s%s" % (c, c)]) for c in name]
        rows.append((name, "".join(bits)))
    rows = [x for x in rows if x[1]]
    for awk, at in length.awks(r):
        rc, said, err = run_awk(r, at, MAIN + reader(r) + "{ print (match($1, mainre($2)) > 0) (globm($1, $2) > 0) }", rows)
        expect(rc == 0 and not err and len(said) == len(rows), "%s: exit %s, %d of %d: %r" % (awk, rc, len(said), len(rows), err[-300:]))
        bad = ["%s %s: main %s, now %s" % (x[0], x[1], s[0], s[1]) for x, s in zip(rows, said) if s[0] != s[1]]
        expect(not bad, "%s: %d differ: %s" % (awk, len(bad), "; ".join(bad[:5])))
        yes = said.count("11")
        expect(len(rows) // 20 < yes < len(rows), "%s: %d of %d match: the rows say nothing" % (awk, yes, len(rows)))
        told.append("%s %d of %d match" % (awk, yes, len(rows)))
    lib = "python3 .uak/bin/lib/"
    for word in ("s[e]tup.py", "setu[a-z].py", "[^a]etup.py") if WINDOWS else ("s[e]tup.py", "setu[a-z].py", "[^a]etup.py", "s*[u]p.p?", "[]s]etup.py", "setup[[:punct:]]py", "[[:lower:]]etup.py", "setup[,-.]py"):
        started(r, lib + word)
    for word in ("s[a]tup.py", "setu[^p].py", "app[0-9].py") if WINDOWS else ("s[a]tup.py", "setu[^p].py", "app[0-9].py", "setu[[:digit:]].py", "x*[u]p.py"):
        passes(r, lib + word)
    return ", ".join(told)


# 40 ordinary commands with squares and no start of the wizard, each with its processes on main dc7e10d35 (Linux, bash 5,
# the hook's own bash counted), of which those that hold setup, wiz, api, bin/lib… are read by the awk of the rule.
ORDINARY = [
    ("ls *.[ch]", 1), ("echo a[1]", 1), ("[ -f x ] && cat x", 1), ("[[ $a == b* ]]", 1), ("grep '[0-9]' f", 3), ("sed 's/[a-z]*//' f", 3), ("awk '{print $1}' f", 3),
    ("git log --format=%h -1", 2), ("echo '{\"rows\": [1, 2, {\"a\": []}]}' > rows.json", 3), ("ls src/[a-z]*.py", 1), ("echo ${a[0]} ${#a[@]}", 1),
    ("a=(1 2 3); echo \"${a[@]}\"", 3), ("test -d src || [ -d lib ]", 1), ("grep -n '^\\[section\\]' conf.ini", 3), ("grep '[^]]' f", 3), ("sed -n '/[[:space:]]$/p' f", 3),
    ("tr '[:upper:]' '[:lower:]' < f", 3), ("find . -name '*.[jt]s'", 3), ("rm -f build/*.[oa]", 3), ("python3 -c 'print([1, 2][0])'", 3), ("jq '.items[0].name' f.json", 3),
    ("npm test -- --grep '[unit]'", 5), ("git diff -- 'src/[ab]*.ts'", 3), ("echo '[ ]' >> TODO.md", 3), ("git commit -m 'fix: [parser] keeps the last line'", 6),
    ("awk 'BEGIN { a[1] = 2; print a[1] }'", 3), ("cat app/[id]/page.tsx", 1), ("ls 'app/[...slug]'", 3), ("while [ $i -lt 3 ]; do i=$((i + 1)); done", 1), ("perl -ne 'print if /[a-f0-9]{8}/' f", 3),
    # read by the rule
    ("cat app/api/[id]/route.ts", 3), ("ls app/api/[...slug]/", 3), ("python3 setup.py build_ext --inplace && ls *.[ch]", 3), ("grep -n 'setup[0-9]' f", 5), ("echo setup[1] a[z-b]", 3),
    ("curl -s 'http://localhost:3000/api/items?id[]=3&id[]=4'", 5), ("python3 -c \"import json; print(json.dumps({'setup': [1, [2]]}))\"", 9), ("sed -i 's/setup_[a-z]*(/init(/' src/app.py", 5),
    ("grep -rn 'wizard[^a-z]' docs", 5), ("echo '[setup] done [' >> notes.txt", 5)]


def ordinary_squares_answer_as_on_main(r):
    expect(len(ORDINARY) == 40 and len({c for c, _ in ORDINARY}) == 40, "%d commands" % len(ORDINARY))
    n, told = 0, []
    for i, (awk, at) in enumerate(length.awks(r)):
        for cmd, _ in ORDINARY[::4] if WINDOWS else ORDINARY[30 if i else 0:]:   # (the first 30 do not reach that awk)
            passes(r, cmd, path_of(r, at), awk + ": ")
            n += 1
        told.append(awk)
    # A long text with squares comes in the hook's time (on main the awk ended at its first open one, in no time).
    slow = 0.0
    for piece in ("set[u ", "x[a]b*c ", "se[a]t%s[] ", "[", "[[:alpha:]"):
        text = "".join(piece % k if "%s" in piece else piece for k in ("%c%c%c" % (97 + i // 676 % 26, 97 + i // 26 % 26, 97 + i % 26) for i in range(60000 // len(piece))))
        rc, out, err, s = length.timed(r, r.bash, "echo setup " + text, length.AT_LIMIT)
        slow = max(slow, s)
        expect((rc, out, err) == (ALLOW, "", "") and s <= length.AT_LIMIT, "60 KB of %r: rc %s in %.2f s %r" % (piece, rc, s, (out + err)[-300:]))
    return "%d answers on %s; 60 KB in %.2f s at most" % (n, ", ".join(told), slow)


def no_more_processes_than_on_main(r):
    if not LINUX:
        return "skipped: the processes of main were counted on Linux"
    more, guard = [], (r.package / ".uak" / "bin" / "guard").as_posix()
    told = []
    for cmd, most in ORDINARY:
        n, out = processes(r, length.folder(r), [guard, "bash", "claude"], bash_payload(cmd))
        told.append(n)
        if out.returncode != ALLOW or n > most:
            more.append("%r: %d, on main %d; rc %d" % (cmd, n, most, out.returncode))
    expect(not more, "%d of 40: %s (all: %s)" % (len(more), "; ".join(more), told))
    return "%d commands, %d processes" % (len(ORDINARY), sum(told))


TESTS = [a_square_that_never_closes_turns_nothing_off, a_doubtful_square_is_refused_as_on_main, a_live_wizard_refuses_what_is_no_plain_square, each_start_row_is_refused_with_a_broken_glob_beside_it, a_failing_awk_refuses_with_no_wizard_live,
         a_wellformed_glob_answers_as_on_main, ordinary_squares_answer_as_on_main, no_more_processes_than_on_main]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-wizard-awk-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            start = time.monotonic()
            try:
                print("PASS %s (%s) [%.1f s]" % (test.__name__, test(r), time.monotonic() - start), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s: %s: %s [%.1f s]" % (test.__name__, type(exc).__name__, str(exc)[:3000], time.monotonic() - start), flush=True)
    print("GUARD_WIZARD_AWK_FAILS_RESULT " + ("FAIL" if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
