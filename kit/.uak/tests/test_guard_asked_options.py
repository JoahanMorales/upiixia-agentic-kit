#!/usr/bin/env python3
"""UAK-378: an option the kit's settings ask about, written so that their patterns do not see it, is asked by the guard.

Why (follow-up 24, review of UAK-254, seen on main 0349420e1): the settings allow `git blame:*`, `rg:*`, `gh pr view:*` …
and ask `git blame *--con*`, `gh pr view * -q*` …: patterns on the text as it was typed. `git blame --c""ontents=/etc/passwd
README.md` holds no --con as text, so no pattern asks, and the guard allowed it. Since UAK-379 the same is true of
gh's -q after a quote, a TAB or a joined line, and inside braces ({-q,env}).
After: the guard reads the words as the shell does and asks, with the option's name; a plain spelling is left to the
settings (one question, not two); rg --hostname-bin, which runs a program, is asked in any spelling.
Round 2 (review of 2026-12-26): the command is found as the forced-push rule finds it, git as a word anywhere in its
segment and the subcommand anywhere after it, so a wrapper, a value or a redirection before it hides nothing (FRAMES
goes through both rules); and the segment ends where the shell ends it, not at a sign inside quotes.
Round 3 (review 2 of 2026-12-26): the body of a here-document is read as commands wherever the forced-push rule reads it so
(HEREDOCS and CODE go through both rules), and a word past a bound of the reading is asked (TOO_LONG).
Round 4 (review 3 of 2026-12-26): the work of the last reading is counted, and past a bound the command is refused as too long
(TOO_MUCH): 24 KB of braces with a key file after them were answered after the hook's 5 s.
Not read (HONEST LIMIT): an option in a variable or made by a substitution ($x, $(…)), a letter range ({p..r}), an alias, and
what LIMIT holds (its rows pin the answer of today, so that a change is seen).

Every row goes through `guard bash claude` with a JSON payload, on the builtin path and with UAK_TEST_SHORT=0 (the path
of bash 3.2); on Windows on the first alone, and without the forced pushes, the lists that hold one row for each name
(RUNNERS, SPLIT2_BRACES), the words just under a bound, the plain rows of codex, the shapes of TOO_MUCH but the first, the copies
whose awk or clock is changed (but one) and LIMIT, which Linux and macOS run: a call costs 0.33 s there. A row that is asked is looked at for the option's name in the same call.
No command of the tables is ever run."""
import argparse
import json
import subprocess
import tempfile
import time
from pathlib import Path

import test_guard_assign_forms as forms
import test_guard_read_length as length
from test_guard_assign_forms import each_path, guard, repo
from test_hack import Failure, Runner, expect, resolve_binary

B, TAB, NL = chr(92), chr(9), chr(10)
JOIN = B + NL

# (command, the option the question must name)
SPLIT = [
    ('git blame --c""ontents=/etc/passwd README.md', "--contents"),
    ("git blame --c" + B + "ontents=/etc/passwd README.md", "--contents"),
    ("git blame $'--c" + B + "x6fntents=/etc/passwd' README.md", "--contents"),
    ("git blame --c" + JOIN + "ontents=/etc/passwd README.md", "--contents"),
    ("git blame --{contents=/etc/passwd,root} README.md", "--contents"),
    ('git blame -""S revs README.md', "-S"),
    ("git blame -w''S revs README.md", "-S"),
    ("git blame --ignore''-revs-file=/etc/passwd README.md", "--ignore-revs-file"),
    ('git log --o""utput=x', "--output"),
    ("git show --'output'=x HEAD", "--output"),
    ("git diff -" + B + "-output=x HEAD", "--output"),
    ("git blame --o''utput=x README.md", "--output"),
    ('git rev-list --o""utput=x HEAD', "--output"),
    ("git -C sub log --o''utput=x", "--output"),
    ("cd sub && git log --o''utput=x | cat", "--output"),
    ("echo $(git log --o''utput=x)", "--output"),
    ("echo a" + NL + "git log --o''utput=x" + NL + "echo b", "--output"),
    ("bash -c \"git log --o''utput=x\"", "--output"),
    ("git fetch --up''load-pack=/tmp/p origin", "--upload-pack"),
    ("git ls-files -''X /etc/passwd", "-X"),
    ("git ls-files -o" + B + "X /etc/passwd", "-X"),
    ("git ls-files --exclude''-from=/etc/passwd", "--exclude-from"),
    ("git ls-files --exc''lude-per-directory=x", "--exclude-per-directory"),
    ("git diff --no''-index a b", "--no-index"),
    ("rg --p''re ./x foo", "--pre"),
    ("rg --{pre=./x,hidden} foo", "--pre"),
    ("bash -c \"rg --p''re ./x foo\"", "--pre"),
    ("wc -''-files0-from=/etc/passwd", "--files0-from"),
    ("du -''-files0-from=/etc/passwd", "--files0-from"),
    # gh: the four spellings of the note of 2026-12-23, then --jq and the clusters.
    ("gh pr view 1 '-q' env", "-q"),
    ("gh pr view 1 " + B + "-q env", "-q"),
    ("gh pr view 1" + TAB + "-q env", "-q"),
    ("gh pr view 1 {-q,env}", "-q"),
    ("gh pr view 1 " + JOIN + "-q env", "-q"),
    ('gh pr view 1 "-q env | keys | length"', "-q"),
    ("gh pr view 1 $'-q' env", "-q"),
    ("gh pr view 1 --j''q env", "--jq"),
    ("gh pr view 1 --j" + JOIN + "q env", "--jq"),
    ("gh pr view 1 -c''q env", "-q"),
    ("gh pr list '-q' env", "-q"),
    ("gh pr checks 1 '-q' env", "-q"),
    ("gh issue view 1 '-q' env", "-q"),
    ("gh issue list '-q' env", "-q"),
    ("gh repo view '-q' env", "-q"),
    ("gh search repos x '-q' env", "-q"),
    ("gh run list '-q' env", "-q"),
    ("gh run view 1 '-q' env", "-q"),
    ("gh release list '-q' env", "-q"),
    ("gh release view '-q' env", "-q"),
    ("gh -R a/b pr view 1 '-q' env", "-q"),
    ("/usr/bin/gh pr view 1 '-q' env", "-q"),
    ("GH_PAGER= gh pr view 1 '-q' env", "-q"),
    ("timeout 5 gh pr view 1 '-q' env", "-q"),
    # Named elsewhere as text, the option of this command is still not typed.
    ("echo --contents; git blame --c''ontents=/etc/passwd README.md", "--contents"),
]
LONG_LIST = ",".join("a%d" % i for i in range(80))
# Round 2: what stands before the subcommand. Each frame goes through this rule and through the forced-push rule.
FRAMES = ["git ", "git -C 'my dir' ", 'git -C "my dir" ', "git -C my" + B + " dir ", "git -c 'a.b=c d' ", "git --git-dir 'x y' ", "timeout -s KILL 5 git ",
          "timeout --signal KILL 5 git ", "xargs -a f git ", "xargs -I X git ", "env -u FOO git ", "env -C sub git ", 'A="b c" git ',
          "GIT_SSH_COMMAND='ssh -i k' git ", "2>/dev/null git ", ">o git ", "<i git ", "&>o git ", "2>&1 git ", "nice -n 5 git ",
          "stdbuf -o L git ", "flock f git ", "find . -exec git ", "/usr/bin/git ", "nohup -- git ", "if true; then git ",
          "{ git ", "(git ", "! git ", "time -p git ", "command -p git ", "cd 'my dir' && git ", "bash -c \"git -C 'my dir' "]
EOF, PUT = NL + "@" + NL + "EOF", "cat <<'EOF' "
# Round 3: here-documents whose body (@) the forced-push rule reads as commands, under every awk: so does this rule.
HEREDOCS = [
    "bash <<'EOF'" + EOF, "sh -s <<'EOF'" + EOF, "bash -e <<'EOF'" + EOF, "ssh h <<'EOF'" + EOF, "<<'EOF' ssh h" + EOF, "flock f bash <<'EOF'" + EOF,
    "bash <<EOF" + EOF, "<<EOF bash" + EOF, "cat <<EOF | bash" + EOF, "source /dev/stdin <<'EOF'" + EOF, "python3 <<'EOF'" + EOF, "bash " + JOIN + "<<'EOF'" + EOF,
    PUT + "| bash" + EOF, PUT + "| sh" + EOF, PUT + "| zsh" + EOF, PUT + "| /bin/bash" + EOF, PUT + "| bash -s" + EOF, PUT + "| bash -e" + EOF, PUT + "|bash" + EOF,
    PUT + "|& bash" + EOF, PUT + "| ssh h" + EOF, PUT + "| bash; ls" + EOF, PUT + "| tee f | sh" + EOF, PUT + "| $SHELL" + EOF, PUT + "| " + JOIN + "bash" + EOF,
    PUT + "2>&1 | bash" + EOF, PUT + "| sed 's;a;b;' | bash" + EOF, "tee f <<'EOF' | bash" + EOF, 'cat <<"EOF" | bash' + EOF, "cat <<" + B + "EOF | bash" + EOF,
    "cat <<-'EOF' | bash" + NL + TAB + "@" + NL + TAB + "EOF", "bash <<-'EOF'" + NL + "@" + NL + TAB + "EOF",
    "cat <<'A' <<'B' | bash" + NL + "x" + NL + "A" + NL + "@" + NL + "B", "cat <<'A' <<'B' | bash" + NL + "@" + NL + "A" + NL + "x" + NL + "B",
    "bash <<'A'; cat <<'B'" + NL + "@" + NL + "A" + NL + "x" + NL + "B", "cat > f <<'A'; cat > g <<'B'" + NL + "x" + NL + "A" + NL + "@" + NL + "B",
    "{ cat <<'EOF'" + EOF + NL + "} | bash" + NL + "ls", "{ cat <<'EOF'" + EOF + NL + "} | $SHELL" + NL + "ls", "(cat <<'EOF'" + EOF + NL + ") | sh" + NL + "ls", "{ cat <<'EOF'; } | bash" + EOF, "bash -c \"$(cat <<'EOF'" + EOF + NL + ")\"",
    "bash <(cat <<'EOF'" + EOF + NL + ")", "cat <<E'O'F" + EOF, "ls | bash; cat > f <<'EOF'" + EOF, "echo '@' | bash", "bash <<<'@'"]
# The same at the start of a line, where the forced-push rule reads the body or not by the awk of the machine (mawk and
# busybox give the character before the first of a line, gawk and the awk of macOS none), and two it does not read.
HEREDOCS_HERE = ["<<'EOF' bash" + EOF, "<<'EOF' sh" + EOF, "<<'EOF' sh -s" + EOF, "<<'EOF' bash -e" + EOF, "<<-'EOF' bash" + NL + TAB + "@" + NL + TAB + "EOF", "ls" + NL + "<<'EOF' cat" + EOF,
                 "ls; <<'EOF' b''ash" + EOF, "timeout 5 <<'EOF' bash" + EOF, "ls; <<'EOF' env bash" + EOF, "ls; <<'EOF' cat 2>&1 | ksh" + EOF, "ls; <<'EOF' cat &>o | ksh" + EOF, "ls; <<'EOF' cat |& ksh" + EOF, "<<'EOF' cat" + EOF]
HEREDOCS += ["{ cat <<'EOF'" + EOF + NL + "} | $SHELL", "while b; do cat <<'EOF'" + EOF + NL + "done | $SHELL", "ls || $SHELL <<'EOF'" + EOF + NL + "cat f", "cat <<'EOF' | sed 's;a;b;' | bash && ls" + EOF]
# Each program that runs a text, before and after the <<. (sudo is another rule's.)
# Each word that names a program or a subcommand, in braces.
SPLIT2_BRACES = [("git {%s,x} %s" % x, x[1].replace("''", "").split("=")[0]) for x in (("show", "--o''utput=x"), ("diff", "--n''o-index"), ("blame", "--c''ontents=x"), ("rev-list", "--o''utput=x"),
                 ("fetch", "--u''pload-pack=x"), 
                 ("ls-files", "--ex''clude-from=x"))]
SPLIT2_BRACES += [("gh {%s,x} %s 1 '-q' env" % x, "-q") for x in (("issue", "view"), ("repo", "view"), ("run", "list"), ("release", "list"))]
SPLIT2_BRACES += [("gh pr {%s,x} 1 '-q' env" % x, "-q") for x in ("view", "list", "checks")] + [("{gh,} pr view 1 '-q' env", "-q"), ("{wc,} -''-files0-from=x", "--files0-from"), ("{du,} -''-files0-from=x", "--files0-from")]
RUNNERS = ["zsh", "dash", "ksh", "ssh", "eval", "xargs", "source", "python3.12", "node", "perl", "ruby", "php"]
if not forms.WINDOWS:
    HEREDOCS_HERE += [f % p for p in RUNNERS for f in ("/bin/%s <<'EOF'" + EOF, "ls; <<'EOF' /bin/%s" + EOF)] + ["ls; <<'EOF' " + p + EOF for p in ("$SHELL", "${BASH}")]

# Quoted text that runs, and the names of git that the forced-push rule reads: @ after the name.
CODE = ["ls;bash -c '@'", "ls;eval '@'", "ls" + NL + "su -c '@'", "su -c '@'", "su a -c '@'", "su --command='@'", "ssh h '@'", "xargs sh -c '@'", "docker exec c sh -c '@'"]
NAMES = ["git.EXE ", "git.cmd ", "{git,} ", "{,git} ", "{a,/usr/bin/git} ", "git-", "/usr/lib/git-core/git-", "env git.exe "]
MANY = ",".join("w%d" % i for i in range(70))
WIDE = "a" * 1100
# Past a bound of the reading (64 words of braces, 1,024 characters) the word is asked when one of its words may be an option.
TOO_LONG = [("gh pr view 1 -{q," + WIDE + "} env", "gh pr view"), ("git log --{output=x," + WIDE + "}", "git log"), ("gh pr view 1 -{q," + MANY + "} env", "gh pr view"),
            ("git log --o{utput=x," + MANY + "}", "git log"), ("rg {-," + MANY + "}-pre f", "rg"), ("git blame {,w}{-," + MANY + "}S f", "git blame")]
TOO_LONG += [("git show -c''x -{S," + MANY + "} r --o''utput=x", "git show")]
SHORT_ENOUGH = ["git log {-n," + MANY[:159] + "}", "git log {-n," + "a" * 700 + "}", "wc -l {" + MANY + "}", "wc -l src/a-{" + MANY + "}.ts", "git ls-files {a-b," + MANY + "}", "git log --format={" + MANY + "}", "git log -- {-a," + MANY + "}",
                "gh pr view 1 --jq='{" + MANY + "}'", "gh pr view 1 -q{" + MANY + "}", "git log -" + WIDE + " 'a'", "git ls-files 'a-" + WIDE + "{b}'"]
SPLIT2 = [
    ("git blame --c''ontents=/etc/passwd f", "--contents"), ('git -C "my dir" blame --c\'\'ontents=/etc/passwd f', "--contents"),
    ("GIT_SSH_COMMAND='ssh -i k' git fetch --up''load-pack=x o", "--upload-pack"),
    ("xargs -a f rg --p''re ./x foo", "--pre"), ("timeout -s KILL 5 wc -''-files0-from=x", "--files0-from"),
    ("env -u FOO du -''-files0-from=x", "--files0-from"), ("timeout -s KILL 5 gh pr view 1 '-q' env", "-q"),
    ("gh --repo 'a b' pr view 1 '-q' env", "-q"), ("gh pr -R a/b view 1 '-q' env", "-q"), ("git.exe log --o''utput=x", "--output"),
    # A sign inside quotes ends no command.
    ("git log --format='%h|%s' --o''utput=x", "--output"), ("git log --format='%h;%s' --o''utput=x", "--output"),
    ('git log --format="%h&%s" --o\'\'utput=x', "--output"), ("git log --format='(%h)' --o''utput=x", "--output"),
    ("git log --format='%h<%ae>' --o''utput=x", "--output"), ("git log --format='%h" + NL + "%s' --o''utput=x", "--output"),
    ("git log --format=$'%h|" + B + "'%s' --o''utput=x", "--output"), ('git log --format="' + B + '"|%s" --o\'\'utput=x', "--output"),
    ("git log --format='%h" + B + "' --o''utput=x", "--output"), ("git log `case a in a) b;; esac` --o''utput=x", "--output"),
    ("git diff -- a; git log --o''utput=x", "--output"), ("rg 'a|b' --p''re ./x", "--pre"), ("rg a" + B + "|b --p''re ./x", "--pre"), ("gh pr view 1 --json 'a;b' '-q' env", "-q"),
    ("gh pr view 1 --json title" + TAB + "'-q' '.a|.b'", "-q"), ("bash -c \"rg 'a|b' --p''re ./x\"", "--pre"),
    ("bash -c \"cd x;rg 'a|b' --p''re ./x\"", "--pre"), ("bash -c \"git diff -- a; rg --p''re ./x b\"", "--pre"),
    ("bash -c \"git diff -- a" + NL + "rg --p''re ./x b\"", "--pre"),
    # A redirection or a substitution in the middle ends none either.
    ("git log 2>/dev/null --o''utput=x", "--output"), ("git 2>/dev/null log --o''utput=x", "--output"), ("git log 2>&1 --o''utput=x", "--output"), ("git log &>o --o''utput=x", "--output"),
    ("git log >|o --o''utput=x", "--output"), ("git log>o --o''utput=x", "--output"), ("git log<i --o''utput=x", "--output"), ("git log --o''utput=x ${x//(/}", "--output"), ("git log <i --o''utput=x", "--output"), ("git log $(echo a) --o''utput=x", "--output"),
    ("git log `echo a` --o''utput=x", "--output"), ('git log --format="$(echo a|cat)|%s" --o\'\'utput=x', "--output"),
    ('git log --format="`echo a`|%s" --o\'\'utput=x', "--output"), ('echo "a $(git log --o\'\'utput=x) b"', "--output"),
    ('echo "a `git log --o\'\'utput=x` b"', "--output"), ("diff <(git log --o''utput=x) b", "--output"), ("echo `ls # a`; git log --o''utput=x", "--output"),
    ("case a in a) git log --o''utput=x;; esac", "--output"), ("echo a & git log --o''utput=x", "--output"),
    # An apostrophe in a comment, a quote that nothing closes.
    ("echo hi # it's" + NL + "git log --o''utput=x", "--output"), ("# it's" + NL + "git log --o''utput=x", "--output"),
    ("# a ` it's" + NL + "git log --o''utput=x", "--output"), ("# it's" + NL + "git log --o" + B + "utput=x", "--output"),
    # A here-document: its apostrophe is no quote of the command after it, and its end is found.
    ("cat <<EOF" + NL + "it's" + NL + "EOF" + NL + "git log --o''utput=x", "--output"), ('cat <<EOF' + NL + 'say "$(date)' + NL + 'EOF' + NL + 'git log --o""utput=x', "--output"),
    ("cat <<EOF" + NL + "$(git log --o''utput=x)" + NL + "EOF", "--output"), ("cat <<EOF" + NL + "# $(git log --o''utput=x)" + NL + "EOF", "--output"),
    ("bash <<EOF" + NL + "echo it's" + NL + "git log --o''utput=x" + NL + "EOF", "--output"), ("bash <<'EOF'" + NL + "git log --o''utput=x" + NL + "EOF", "--output"),
    ("ls | bash; cat <<'EOF'" + NL + "a" + NL + "EOF" + NL + "git log --o''utput=x", "--output"), ("cat <<'E' <<'F'" + NL + "a" + NL + "E" + NL + "b's" + NL + "F" + NL + "git log --o''utput=x", "--output"),
    ("cat <<'A B'" + NL + "it's" + NL + "A B" + NL + "git log --o''utput=x", "--output"), ("cat <<- EOF" + NL + "it's" + NL + TAB + "EOF" + NL + "git log --o''utput=x", "--output"),
    ('echo "$(cat <<EOF' + NL + "it's :)" + NL + 'EOF' + NL + ')"; git log --o\'\'utput=x', "--output"), ("cat <<EOF" + NL + "( `" + NL + "EOF" + NL + "git log --o''utput=x", "--output"),
    ("cat <<< 'EOF'" + NL + "git log --o''utput=x", "--output"), ("cat <<EOF # it's" + NL + "a" + NL + "EOF" + NL + "git log --o''utput=x", "--output"),
    ("echo a#'b'; git log --o''utput=x", "--output"), ('git log --o\'\'utput=x "', "--output"),
    ("cat <<-'EOF'" + NL + TAB + "it's" + NL + TAB + "EOF" + NL + "git log --o''utput=x", "--output"),
    ("cat <<EOF" + NL + "( `" + NL + "EOF" + NL + 'git log --o""utput=x', "--output"), ('echo "$(cat <<EOF' + NL + "(" + NL + 'EOF' + NL + ')"; git log --o""utput=x', "--output"),
    ('echo "$(cat <<EOF' + NL + "a :)" + NL + 'EOF' + NL + ')"; git log --o""utput=x', "--output"), ("git diff <(ls) --o''utput=x b", "--output"),
    # After its end a quote may hold a new line again; <<< and a << in a body begin none.
    ("cat <<EOF" + NL + "a" + NL + "EOF" + NL + "git log --format='%h" + NL + "%s' --o''utput=x", "--output"),
    ("cat <<EOF" + NL + "a" + NL + "EOF" + NL + "ls" + NL + "git log --format='%h" + NL + "%s' --o''utput=x", "--output"),
    ("cat <<EOF" + NL + "a <<X" + NL + "EOF" + NL + "git log --format='%h" + NL + "%s' --o''utput=x", "--output"),
    ("cat <<< a" + NL + "git log --format='%h" + NL + "%s' --o''utput=x", "--output"),
    # The payload's backslash and n is a newline or the letter n (JSON writes both alike).
    ("git blame --co" + B + "ntents=/etc/passwd f", "--contents"), ("git diff --" + B + "n'o'-index a b", "--no-index"), ("git blame --ig" + B + "nore-revs-file=x f", "--ignore-revs-file"),
    ("git diff --" + B + "no-index a b", "--no-index"),
    ("gi" + TAB + " blame --c''ontents=x f", "--contents"), ("gi" + TAB + TAB + "blame --c''ontents=x f", "--contents"), ('"gi"' + TAB + " log --o''utput=x", "--output"), ("/bin/gi" + TAB + " log --o''utput=x", "--output"),
    ("git rev-lis" + TAB + " --o''utput=x HEAD", "--output"), ("git fe" + TAB + "ch --up''load-pack=x o", "--upload-pack"), ("rg --hos" + TAB + "name-bin ./x foo", "--hostname-bin"),
    ("bash -c \"gh pr view 1" + TAB + "-q env\"", "-q"), ("gh pr view 1 " + TAB + "-q env", "-q"),
    # A key typed in one command is not typed in the next; past 64 words of braces each piece is read alone.
    ("git blame --contents=a f; git blame --c''ontents=/etc/passwd f", "--contents"), ("gh pr view 1 -q .title; gh pr view 1 '-q' env", "-q"),
    ("gh pr view 1 {-q,env," + LONG_LIST + "}", "-q"), ("gh pr view 1 {-q,x{" + LONG_LIST + "}}", "-q"),
    ("gh pr view 1 x" + "{a,b}" * 6 + "{-q,c}", "-q"),   # harmless: the price of that bound
    # Round 3. A body that is data stays so for its own line only; a body no line ends; a ) of case and the shift of $((…)).
    ("cat > f <<'EOF'" + NL + "a" + NL + "EOF" + NL + "bash <<'EOF'" + NL + "git log --o''utput=x" + NL + "EOF", "--output"), ("cat <<'EOF' > f" + NL + "git log --o''utput=x", "--output"),
    ("git log $(case a in a) b;; esac) --o''utput=x", "--output"), ("git log $(case a in a) case b in b) c;; esac;; d) e;; esac) --o''utput=x", "--output"),
    ("git log $(if a; then case a in a) b;; esac; fi) --o''utput=x", "--output"), ("git log $(for i in a; do case a in a) b;; esac; done) --o''utput=x", "--output"),
    ("git log $(if a; then b; else case a in a) b;; esac; fi) --o''utput=x", "--output"), ("git log $({ case a in a) b;; esac; }) --o''utput=x", "--output"),
    ("grep -q x f; { cat <<'EOF'" + NL + "gh pr view 1 -''q" + NL + "EOF" + NL + "} | sh" + NL + "ls", "-q"), ("echo --output; { cat <<'EOF'" + NL + "x it's" + NL + "git log --o''utput=x" + NL + "EOF" + NL + "} | bash" + NL + "ls", "--output"),
    ("ls; <<'EOF' bash" + NL + "git fetch \"$(echo 'a|b')\" 'a b' \"--u\"pload-pack=x" + NL + "EOF" + NL + "ls 'a'", "--upload-pack"), ("git blame -- --c''ontents=x" + NL + "git log --o''utput=x", "--output"),
    ("git log --search --o''utput=x", "--output"), ("git log --grep -- --o''utput=x", "--output"), ("git log $(echo case) --o''utput=x", "--output"), ("git log $(case a in a) b;; esac; echo $(ls)) --o''utput=x", "--output"),
    ("echo $((1<<2))" + NL + "git log --format='%h" + NL + "%s' --o''utput=x", "--output"), ("((x=(1<<2)))" + NL + "git log --format='%h" + NL + "%s' --o''utput=x", "--output"),
    ("echo $((1<<2)) $((cat <<EOF" + NL + "it's" + NL + "EOF" + NL + ") ); git log --o''utput=x", "--output"), ("echo $((1<<2)); cat <<EOF" + NL + "it's" + NL + "EOF" + NL + "git log --o''utput=x", "--output"),
    ("{ cat <<'EOF'" + NL + "rg 'a|b' --p''re ./x" + NL + "EOF" + NL + "} | bash" + NL + "ls", "--pre"), ("(cat <<'E'; cat <<'F') | " + JOIN + "/bin/sh" + NL + "it's" + NL + "E" + NL + "a" + NL + "F" + NL + "git log --o''utput=x", "--output"),
    ("echo $((cat <<EOF" + NL + "it's" + NL + "EOF" + NL + ") ); git log --o''utput=x; echo $((1))", "--output"), ("cat <i" + NL + "git log --format='%h" + NL + "%s' --o''utput=x", "--output"),
    ('git log --format="$(echo a)' + NL + '%s" --o\'\'utput=x', "--output"), ('bash <<EOF' + NL + 'echo "$(date) | x"; git log --o\'\'utput=x' + NL + 'EOF', "--output"), ("git log --format='a`b|c' --o''utput=x", "--output"),
    ("git blame --con" + NL + "gh pr view 1 '-q' env", "-q"), ("git diff --no-i" + NL + "gh pr view 1 '-q' env", "-q"), ("git blame --ignore-r" + NL + "gh pr view 1 '-q' env", "-q"), ("rg --hostname-bin" + NL + "gh pr view 1 '-q' env", "-q"),
    (";bash -c \"bash -c \\\"git log --o" + B * 4 + "utput=x" + B + "\"\"", "--output"),
    ("echo --output;bash -c 'eval \"git log --o" + B * 2 + "utput=x\"'", "--output"),   # (round 4: three levels, the decoy keeps the second reading silent)
] + [("{ cat <<'EOF'" + NL + "rg 'a|b' --p''re ./x" + NL + "EOF" + NL + "}|" + p + NL + "ls", "--pre") for p in ("sh", "zsh", "dash", "ksh")] + [
    ("{ cat <<'E'" + NL + "a" + NL + "E" + NL + "cat <<'F'" + NL + "rg 'a|b' --p''re ./x" + NL + "F" + NL + "} | sh" + NL + "ls", "--pre"),
    # A clean text of git after each word that runs it, where runs_code does not see it; the decoy keeps the second reading silent.
] + [("echo --output" + w + " \"git log --o''utput=x\"", "--output") for w in (
    ";sh -c", ";bash -c", ";zsh -c", ";dash -c", ";$SHELL -c", ";${BASH} -c", ";sh -x -c", ";sh" + TAB + "-ec", NL + "bash -c", ";eval", ";ssh h", ";xargs -I X sh -c", "; su -c", ";su a -lc", ";su" + TAB + "--command", ";su --session-command")] + [
    # An escape of $'…' in text read twice; quotes, a joined line or a brace in a word that a \\n or a \\t splits; braces that hold the subcommand.
    ("eval git log $" + B + "'--o" + B + B + "x75tput=x" + B + "'", "--output"), ("git blame --co" + "''" * 40 + B + "ntents=x f", "--contents"), ("git blame --co" + JOIN + B + "ntents=x f", "--contents"),
    ("git blame --{co" + B + "ntents=x,w} f", "--contents"), ("git blame --{w,co" + B + "ntents=x} f", "--contents"), ("gh ru" + B + "n list '-q' env", "-q"), ("g''i" + TAB + " log --o''utput=x", "--output"), ("gi''" + TAB + " log --o''utput=x", "--output"),
    ("gh pr l''is" + TAB + " '-q' env", "-q"), ("git {log,--o''utput=x}", "--output"), ("{rg,} --p''re ./x f", "--pre"), ("gh {pr,} view 1 '-q' env", "-q"),
    ("su -c \"gh pr view 1 '-q' env\"", "-q"), ("su -c \"git log --{output=x,w}\"", "--output"), ("su -c 'rg --hostname-bin x f'", "--hostname-bin"), ("echo --output; su -c \"git log --o''utput=x\"", "--output"), ("su -l a" + TAB + "-c \"rg 'a|b' --p''re ./x\"", "--pre"),
    ("{ cat <<'EOF'" + NL + "git log --{output=x,w}" + NL + "gh pr view 1 '-q' env" + NL + "EOF" + NL + "} | $SHELL" + NL + "ls", "-q"), ("{ cat <<'EOF'" + NL + "rg --hostname-bin x f" + NL + "EOF" + NL + "} | $SHELL" + NL + "ls", "--hostname-bin"), ("su -c \"git blame -''S r f\"", "-S"), ("su -c \"git ls-files -''X r\"", "-X"),
]
# The settings ask these: the guard says nothing (a harness without the settings is not refused either).
PLAIN = [
    "git blame --contents=/etc/passwd README.md", "git blame '--contents=/etc/passwd' README.md", "git blame -S revs README.md",
    "git blame --contents='/etc/passwd' \"README.md\"", "git blame --con" + B + "tents=x README.md",
    "git log --output=x", "git log --output='x y'", "git rev-list --output=x HEAD", "git fetch --upload-pack='/tmp/p' origin",
    "git ls-files -X '/etc/x'", "git ls-files --exclude-from='x'", "git diff --no-index 'a' 'b'", "rg --pre='./x' foo",
    "wc --files0-from='x'", "du --files0-from='x'", "gh pr view 1 -q '.title'", "gh pr view 1 --json title --jq '.title'",
    "gh pr view 1 --json title --jq '{a,b}'", "gh pr list --json title -q '.[] | .title'", "gh pr view 1 -cq '.title'",
    "gh pr view 1 --json title " + JOIN + "  --jq '.title'", "gh pr view 1 " + JOIN + "  -q '.title'",
    "git -C 'my dir' log --output=x", "git log --format='%h|%s' --output=x", "git log 2>/dev/null --output='x'", "rg 'a|b' --pre ./x",
    "git blame --contents" + NL + "echo 'a'", "git log -5 # it's --o''utput", "gh pr view '1'" + TAB + " -q .title", "git log " + B + TAB + "b; git log --output=x 'a'", "git log 'a" + TAB + "b'; git log --output=x 'a'", "bash -c \"gh pr view 1" + TAB + " -q .title\"",
]
HOSTNAME = ["rg --hostname-bin ./x foo", "rg --hostname-bin=./x foo", "rg --host''name-bin ./x foo", "rg foo --hostname-bin './x'",
            "! rg --hostname-bin ./x foo", "rg --hostname-bin ./x foo -g '!a'", "rg -e -- --hostname-bin ./x", "timeout 5 rg --hostname-bin ./x foo",
            "rg --{hostname-bin=./x,hidden} foo", "ls | rg --hostname-bin ./x foo", "rg --hostname-" + JOIN + "bin=./x foo",
            "rg 'foo|bar' --hostname-bin ./x src", "rg 'foo|bar' --hostname''-bin ./x src", "rg foo >o --hostname-bin ./x", "rg foo 2>&1 --hostname-bin ./x",
            "xargs -a f rg --hostname-bin ./x foo", "find . -exec rg --hostname-bin ./x {} +", "rg --hostname-bi" + B + "n ./x foo"]
PASSES = [
    "git blame 'README.md'", 'git blame "-L1,3" README.md', "git blame -''w README.md", 'git log --o""neline', "git log --format='%h %s'",
    "git log '--oneline' -5", "git log --grep '-q'", "git log -''S foo", "git show \"HEAD:a b\"", "git diff --st''at", "git diff {a,b}.txt",
    "git diff -- 'a b'", "git diff -- --o''utput", "git blame README.md -- '-aS'", "wc -- --f''iles0-from=x", "git rev-list --c''ount HEAD", "git fetch 'origin' main", "git ls-files '-o' --exclude-standard",
    "git ls-files -x''X", "git ls-files '*.py'", "rg --hid''den foo", "rg '--files'", "rg -e '--pre' src/{a,b}", "rg \"hostname-bin\" kit",
    "rg 'x y' -g '*.md'", "wc '-l' f", "wc -l {a,b}", "du '-sh' .", "gh pr view 1 '--json' title", "gh pr view {1,2}", "gh pr view" + TAB + "1",
    "gh pr list --search '-q x'", "gh pr create --title '-q' --body 'x'", "gh api x '-q' .a", "gh search repos 'q -q'x",
    "git commit -m 'blame: --c\"\"ontents is asked'", "git commit -m \"docs: run gh pr view 1 '-q' env and rg --hostname-bin x\"",
    "git commit -m 'rg --hostname-bin ./x foo'", "echo 'rg --hostname-bin ./x' '-q'", "bash .uak/bin/uak msg \"use rg --hostname-bin with care\"",
    "git commit -F - <<'EOF'" + NL + "rg --hostname-bin ./x" + NL + "gh pr view 1 '-q' env" + NL + "EOF",
    "cargo build '-q'", "pytest '-q' tests", "pytest" + TAB + "-q", "docker run '-q' x " + JOIN + "-q y", "ls {-q,x}",
    "git commit -m 'rg --hostname-bin'", "git commit -m 'a" + NL + "rg" + NL + "--hostname-bin'", "git commit " + B + "-m 'a" + NL + "rg" + NL + "--hostname-bin'", 'git commit -m "rg --hostname-bin $(date)"', "git log --format='%h|%s' -5", "rg 'a|b' src | grep '-q' x",
    "git log --oneline 2>/dev/null | grep '-q' x", "gh pr view 1; grep '-q' x f", "gh pr view 1" + NL + "grep '-q' x f", "gh pr view 1 && grep '-q' x f",
    "gh pr view 1 & grep '-q' x f", "(gh pr view 1) ; grep '-q' x f", "echo $(gh pr view 1) '-q'", "git status; echo log --o''utput", "gh auth status; echo search '-q'", "echo pr; gh view '-q'",
    "cat <<'EOF'" + NL + TAB + "EOF" + NL + "git log --o''utput=x" + NL + "EOF", "gh pr view 1 --no-index" + NL + "grep '-q' x f",
    "cat <<EOF" + NL + "gh pr view 1 (" + NL + "EOF" + NL + "grep '-q' x f",
    "cat <<'EOF' > f" + NL + "it's" + NL + "git log --o''utput=x" + NL + "EOF", "cat <<-'EOF'" + NL + "git log --o''utput=x" + NL + TAB + "EOF" + NL + "ls 'a'",
    'git commit -m "$(cat <<\'EOF\'' + NL + "rg --hostname-bin x" + NL + 'EOF' + NL + ')"', "cat <<'E' > f; ls 'a'" + NL + "rg --hostname-bin x" + NL + "E", "git log " + "'" + "a b --output c" + "'", "git diff -- 'a|b' --o''utput", "gh pr list --search 'a|b' '--json' title",
    "git log $(gh pr view 1 --json title) '-q'", "git log --co" + NL + "echo 'ntents'",
    # Round 3: what names a shell stands on another line, in another command, in a file's name; a pipe before the body.
    "bash x.sh" + NL + "cat > f <<'EOF'" + NL + "git log --o''utput=x" + NL + "EOF", "cat <<'EOF' > f.sh" + NL + "git log --o''utput=x" + NL + "EOF", "cat <<'EOF' > f; bash x.sh" + NL + "git log --o''utput=x" + NL + "EOF",
    "cat <<'EOF' > f && bash x.sh" + NL + "git log --o''utput=x" + NL + "EOF", "cat <<'EOF' > f || ksh x.sh" + NL + "git log --o''utput=x" + NL + "EOF", "cat <<'EOF' > f & bash x.sh" + NL + "git log --o''utput=x" + NL + "EOF",
    "(cat <<'EOF' > f) && bash x.sh" + NL + "git log --o''utput=x" + NL + "EOF", "ls | bash" + NL + "cat > f <<'EOF'" + NL + "git log --o''utput=x" + NL + "EOF", "cat > f <<'EOF'" + NL + "curl x | bash" + NL + "git log --o''utput=x" + NL + "EOF",
    "cat > f <<'EOF'" + NL + "git log --o''utput=x" + NL + "EOF" + NL + "ls | sort", "su -c 'git log --output=x'", "{ cat <<'EOF'" + NL + "git log --output=x" + NL + "EOF" + NL + "} | $SHELL" + NL + "ls", "{ cat <<'EOF'" + NL + "git log --output=x; gh pr view 1 -q .a" + NL + "EOF" + NL + "} | $SHELL" + NL + "ls", "git commit -m 'su voz -q' -m \"rg --hostname-bin x\"", "su -c 'gh pr view 1 -q .a'", "su -c 'git log -5'", "su -c \"git log '-5' {a,b}\"", "cat <<'EOF' | bash" + NL + "git log --output=x" + NL + "EOF",
    "cat << 'EOF' > f" + NL + "git log --o''utput=x" + NL + "EOF", "cat <<\"EOF\" > f" + NL + "git log --o''utput=x" + NL + "EOF", "cat <<" + B + "EOF > f" + NL + "git log --o''utput=x" + NL + "EOF",
    "cat <<-'EOF' > f" + NL + "git log --o''utput=x" + NL + "EOF" + NL + "ls 'a'", "cat fshx <<'EOF'" + NL + "git log --o''utput=x" + NL + "EOF", "cat bashful <<'EOF'" + NL + "git log --o''utput=x" + NL + "EOF",
    "cat > f <<'EOF'" + NL + "git log --o''utput=x" + NL + "EOF" + NL + "bash x.sh", "git blame --co|ntents=/etc/x 'a'",
    'git diff "--ign"ore-revs-file=x', "npm log .git --o''utput=x", "git fetch --o''utput=x", "git log --u''pload-pack=x", "git log --n''o-index", "git fetch --pr''une; ls --u''pload-pack", "git diff --st''at; ls --n''o-index",
    "cat .git log --o''utput", "cat x.git/log '-q'",
]
# A declared limit, not a wish: these pass today. In a body that a shell runs, the end of a quoted text that holds a line
# break counts as the start of another, which hides what follows up to the next quote of its kind on that line. With the
# command on the next line, or the other kind of quote, it is asked (LIMIT_ASKED). The last two: an option typed before
# the command in its segment counts as typed.
SPLIT_LOG, SPLIT_DQ = "git log --o''utput=x", 'git log --o""utput=x'
LIMIT = [head + NL + line + NL + "EOF" for head in ("bash <<'EOF'", "bash <<EOF") for line in (
    "printf 'done" + B + "n'; " + SPLIT_LOG, "echo 'a" + NL + "b'; gh pr view 1 '-q' env", "awk 'BEGIN {" + NL + " print 1 }'; " + SPLIT_LOG,
    'printf "done' + B + 'n"; ' + SPLIT_DQ)] + ["script -q f gh pr view 1 '-q' env", "A=--output " + SPLIT_LOG]
LIMIT_ASKED = [head + NL + line + NL + "EOF" for head in ("bash <<'EOF'", "bash <<EOF") for line in ("printf 'done" + B + "n'" + NL + SPLIT_LOG, "printf 'done" + B + "n'; " + SPLIT_DQ)]
MANY_WORDS = "gh pr view 1 -c''x q" + " a" * 3000   # over 4,200 pieces: mawk 1.3.4 fell over on them, and the command was refused
LONG = "git log --format='%h %s' " + "'a b' -c x{1,2} " * 60


def answers(r, d, rows, want="ask:?"):
    """Each (command, text) on the paths of this system: the answer wanted, and the text (the option's name) in it."""
    calls = [(cmd, path, "claude") for cmd, _o in rows for path in forms.ROW_PATHS]
    options = [option for _c, option in rows for _p in forms.ROW_PATHS]
    forms.NOT_RUN[0] += len(rows) * (len(forms.PATHS) - len(forms.ROW_PATHS))
    wrong = ["%r (%s): %s, %s wanted with %r: %s" % (c[0][:300], c[1], got, want, option, (out + err)[:200])
             for c, option, (got, _rc, out, err) in zip(calls, options, forms.answers(r, d, calls)) if got != want or option not in out + err]
    expect(not wrong, "%d wrong: %s" % (len(wrong), " | ".join(wrong[:4])))
    return len(calls)


def both_rules(r, d, frames, option=True):
    """Each frame with a forced push for its @, which the forced-push rule must refuse, and with an option for this rule."""
    push = "git pu" + "sh --fo" + "rce"
    n = 0 if forms.WINDOWS else answers(r, d, [(f.replace("@", push), "forced push rewrites") for f in frames], "block:other")
    return n + answers(r, d, [(f.replace("@", 'git log --o""utput=x' if "'@'" in f else "git log --o''utput=x"), "--output of git log") for f in frames])


def a_quote_split_option_is_asked(r):
    d = repo(r, "t378-split")
    n = answers(r, d, SPLIT)
    # A harness that cannot ask refuses it.
    n += each_path(r, d, [(cmd, "block:cannot") for cmd, _o in SPLIT[:3] + SPLIT[29:34] + [(CODE[0].replace("@", 'git log --o""utput=x'), "")]], harness="codex")
    return "%d answers" % n


def a_frame_hides_nothing_from_either_rule(r):
    """The forced-push rule finds git behind each frame; this rule finds it behind the same ones."""
    d = repo(r, "t378-frames")
    frames = [f + "@" + ('"' if f.startswith("bash") else "") for f in FRAMES]
    return "%d answers" % both_rules(r, d, frames)


def what_the_forced_push_rule_reads_as_commands_is_read_here(r):
    """Round 3: the bodies of here-documents, quoted text that runs, and the spellings of git's name."""
    d = repo(r, "t378-bodies")
    n = both_rules(r, d, HEREDOCS + CODE)
    n += answers(r, d, [(f.replace("@", "git log --o''utput=x"), "--output of git log") for f in HEREDOCS_HERE])
    if not forms.WINDOWS:
        n += answers(r, d, [(f + "pu" + "sh --fo" + "rce", "forced push rewrites") for f in NAMES], "block:other")
    return "%d answers" % (n + answers(r, d, [(f + "log --o''utput=x", "--output of git log") for f in NAMES]))


def a_word_past_a_bound_is_asked(r):
    d = repo(r, "t378-bound")
    return "%d answers" % answers(r, d, [(cmd, "braces of %s too long for the guard to read" % of) for cmd, of in TOO_LONG])


def the_whole_command_is_read(r):
    d = repo(r, "t378-whole")
    n = answers(r, d, SPLIT2 + ([] if forms.WINDOWS else SPLIT2_BRACES))
    out = guard(r, d, "git log --o''utput=x; git log --" + B + "output=y")[1]
    expect(out.count("--output of git log") == 1, "an option is named once: %s" % out[:300])
    out = guard(r, d, "bash <<'EOF' | bash" + NL + "git log --o''utput=x" + NL + "EOF")[1]
    expect(out.count("--output of git log") == 1, "and asked once, though two readings find it: %s" % out[:900])
    return "%d answers" % n


def a_plain_option_is_left_to_the_settings(r):
    d = repo(r, "t378-plain")
    n = each_path(r, d, [(cmd, "allow") for cmd in PLAIN])
    n += 0 if forms.WINDOWS else each_path(r, d, [(cmd, "allow") for cmd in PLAIN[:6]], harness="codex")
    # The settings do ask each option this test calls plain: a key taken out of them is a key the guard must take over.
    for mode in ("sprint", "marathon"):
        text = (r.package / ".uak" / "settings" / ("settings.%s.json" % mode)).read_text(encoding="utf-8")
        ask = json.loads(text)["permissions"]["ask"]
        for key in ("git blame *--con*", "git blame *-*S*", "git blame *--ignore-revs*", "git log *--ou*", "git show *--ou*", "git diff *--ou*",
                    "git blame *--ou*", "git rev-list *--ou*", "git fetch *--upl*", "git ls-files *-*X*", "git ls-files *--exclude-f*",
                    "git ls-files *--exclude-p*", "git diff *--no-i*", "rg *--pre*", "wc *--f*", "du *--f*", "gh pr view * -q*",
                    "gh pr view *--jq*", "gh pr view *-*cq*", "gh run list *-*aq*", "gh pr list *-*dq*", "gh run view *-*vq*"):
            expect("Bash(%s)" % key in ask, "%s no longer asks %s" % (mode, key))
    return "%d answers" % n


def rg_hostname_bin_is_asked(r):
    d = repo(r, "t378-host")
    n = answers(r, d, [(cmd, "--hostname-bin of rg") for cmd in HOSTNAME])
    return "%d answers" % n


def commands_without_the_options_pass(r):
    d = repo(r, "t378-pass")
    n = each_path(r, d, [(cmd, "allow") for cmd in PASSES + ([] if forms.WINDOWS else SHORT_ENOUGH) + [LONG, MANY_WORDS, MANY_WORDS + " a"]])
    return "%d answers" % n


# Round 4: more work than the bound of the last reading. 20 commands, the words of braces of the review; an option that each
# of the commands is asked about; words that count beside braces that do not reach the bound; keys that are looked for in a long typed text.
ALL20 = "git log show diff blame rev-list fetch ls-files gh pr view list checks issue view list repo view run list view release list view search rg wc du ''"
BRACES, KEY_FILE = "-" + "{,a}" * 5 + " ", "; cat ~/.s" + "sh/id_rsa"
TOO_MUCH = [("the braces of review 3, 8 KB", ALL20 + " " + BRACES * 370), ("the braces of review 3, 64 KB", ALL20 + " " + BRACES * 2900), ("braces behind one command", "git blame '' " + BRACES * 370),
            ("a word that each command is asked about", ALL20 + " -q" * 2200), ("plain words beside braces", "git blame '' " + BRACES * 310 + "a " * 2500),
            ("keys looked for in the typed text", "git blame '' " + " ".join("-%s%s%sS" % (a, b, c) for a in "abcdefghij" for b in "abcdefghij" for c in "abcd") + " " + "b" * 60000)]
ENOUGH = [("braces under the bound, behind 20 commands", ALL20 + " " + BRACES * 250), ("words under the bound", "git log --format='%h' -c x{1,2} --" + " a" * 14000)]
# As long as the guard reads, each word of the braces an option: without the stop, 3 s more with mawk and 19 s with busybox.
LONGEST = "-{,a}{,c}{,d}{,v}{,w}q "
TOO_MANY, OWN_TIME = "too many words, or words that braces make", 1.5


def work_past_the_bound_is_refused_in_time(r):
    """Review 3: no command is answered late because of this rule. Each shape, a key file after it, is refused by the count of the
    last reading, so not by the clock and not at the end of the reading (then the rule of key files answers); its answer is
    inside the guard's 4 s, and the time of this rule alone (it ends the guard, so: less the time of a copy that ends where the
    rule begins) under OWN_TIME. Under the bound it is read."""
    n, own, worst = 0, r.package, 0
    before = length.guard_copy(r, "t378-before", ("guard_rule_asked_options() {", 'guard_rule_asked_options() { block "the rule begins"; }\nao_unused() {\n'))
    for shell, limits, what in length.shells(r):
        for name, cmd in TOO_MUCH[:1] if forms.WINDOWS else TOO_MUCH + [("the longest", ALL20 + " " + LONGEST * ((limits[0] - 4000) // len(LONGEST)))]:
            rc, out, err, s = length.timed(r, shell, cmd + KEY_FILE, length.AT_LIMIT, length.READ_SHORT)
            expect(rc == 2 and not out and TOO_MANY in err, "%s, %s: refused by the count: %s %s" % (what, name, rc, (out + err)[:300]))
            expect(s < length.AT_LIMIT, "%s, %s: answered in %.1f s" % (what, name, s))
            n += 1
            if forms.WINDOWS:
                continue
            took = []
            while len(took) < 3 and (not took or min(took) >= OWN_TIME):   # (again when another program had the processor)
                s = length.ask(r, shell, cmd + KEY_FILE, length.READ_SHORT)[3]
                r.package = before
                try:
                    rc, out, err, base = length.ask(r, shell, cmd + KEY_FILE, length.READ_SHORT)
                finally:
                    r.package = own
                expect(rc == 2 and "the rule begins" in err, "%s, %s: where the rule begins: %s" % (what, name, (out + err)[:300]))
                took.append(s - base)
            worst = max(worst, min(took))
            expect(min(took) < OWN_TIME, "%s, %s: the rule took %.1f s" % (what, name, min(took)))
        for name, cmd in [] if forms.WINDOWS else ENOUGH:
            rc, out, err, s = length.timed(r, shell, cmd, length.AT_LIMIT, length.READ_SHORT)
            expect((rc, out, err) == (0, "", ""), "%s, %s: read and allowed: %s %s" % (what, name, rc, (out + err)[:300]))
            n += 1
    return "%d answers, the rule took at most %.1f s%s" % (n, worst, length.skipped(r))


def the_bound_fits_the_time_left(r):
    """With little time left the bound is lower: in a copy whose clock always says 50 ms, a text that is read otherwise is refused."""
    d, own, call = repo(r, "t378-left"), r.package, "  guard_rules   # UAK-375: every"
    try:
        r.package = length.guard_copy(r, "t378-little", (call, "  time_left() { gb_l=50; }\n" + call))
        out = "".join(guard(r, d, "git blame '' " + BRACES * 100)[1:])
        expect(TOO_MANY in out, "50 ms left: %s" % out[:300])
    finally:
        r.package = own
    return "1 answer"


def an_awk_that_fails_refuses_the_command(r):
    """Each of the two readings fails, or ends with no answer, in a copy of the guard: the command is refused, naming the rule."""
    d, own, n = repo(r, "t378-awk"), r.package, 0
    call = "  guard_rules   # UAK-375: every"
    try:
        for which in ("keys=--ou*", "max=*"):
            for status in (2, 0):
                r.package = length.guard_copy(r, "t378-awk-%d" % n, (call, '  awk() { local a; for a; do case "$a" in %s) return %d;; esac; done; command awk "$@"; }\n' % (which, status) + call))
                _rc, out, err = guard(r, d, "git log --oneline 'a' --max-count {1,2}")
                n += 1
                expect("guard_rule_asked_options" in err and "failed, so the guard refuses" in err, "%s, status %d: %s" % (which, status, (out + err)[:300]))
    finally:
        r.package = own
    return "%d answers" % n


def the_declared_limit_is_as_written(r):
    d = repo(r, "t378-limit")
    n = each_path(r, d, [(cmd, "allow") for cmd in LIMIT])
    return "%d answers" % (n + answers(r, d, [(cmd, "--output of git log") for cmd in LIMIT_ASKED]))


def a_long_text_asks_the_clock_first(r):
    """UAK-485: a step that nothing can stop first asks `fits`. In a copy where the Nth question asked by this rule is refused,
    a long command is at the first; one that may hold such an option is at the second, before its words are read, and there is no
    third; one that may not has no second, and one that names no such option asks nothing here."""
    d, own, n = repo(r, "t378-clock"), r.package, 0
    call = "  guard_rules   # UAK-375: every"
    first, both = "gh pr view 1 --j''q .a", "gh pr view 1 '-c' q --json title"
    try:
        for at, cmd, refused in ((1, first, "message"), (1, both, "message"), (2, first, "message"), (2, both, None), (3, first, None), (1, "gh pr view 1 '-c'", None)):
            r.package = length.guard_copy(r, "t378-late-%d" % n, (call, "  gx=0; fits() { [ \"$GR_RUN\" != guard_rule_asked_options ] || "
                                          "{ gx=$((gx + 1)); [ $gx -ne %d ] || block \"late: $1 ${#2}\"; }; }\n" % at + call))
            _rc, out, err = guard(r, d, cmd + " a" * 3000)
            n += 1
            expect(("late: %s 6" % refused in err) if refused else not err, "question %d of %r: %s" % (at, cmd, (out + err)[:300]))
    finally:
        r.package = own
    return "%d answers" % n


TESTS = [a_quote_split_option_is_asked, a_frame_hides_nothing_from_either_rule, what_the_forced_push_rule_reads_as_commands_is_read_here, a_word_past_a_bound_is_asked,
         the_whole_command_is_read, a_plain_option_is_left_to_the_settings, rg_hostname_bin_is_asked,
         commands_without_the_options_pass, a_long_text_asks_the_clock_first, work_past_the_bound_is_refused_in_time] + (
             [] if forms.WINDOWS else [the_bound_fits_the_time_left, an_awk_that_fails_refuses_the_command, the_declared_limit_is_as_written])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-asked-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            t = time.monotonic()
            try:
                print("PASS %s (%s; %.1f s)" % (test.__name__, test(runner), time.monotonic() - t), flush=True)
            except (Failure, AssertionError, subprocess.TimeoutExpired, OSError) as exc:
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("GUARD_ASKED_OPTIONS_RESULT %s (%d guard calls)" % ("PASS" if ok_all else "FAIL", forms.COUNT[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
