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
Not read (HONEST LIMIT): an option in a variable or made by a substitution ($x, $(…)), a letter range ({p..r}), an alias,
an apostrophe alone in a here-document's body.

Every row goes through `guard bash claude` with a JSON payload, on the builtin path and with UAK_TEST_SHORT=0 (the path
of bash 3.2); on Windows on the first alone. No command of the tables is ever run."""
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
]
LONG = "git log --format='%h %s' " + "'a b' -c x{1,2} " * 60


def named(r, d, rows, harness="claude"):
    wrong = []
    for cmd, option in rows:
        _rc, out, err = guard(r, d, cmd, harness=harness)
        if option not in out + err:
            wrong.append("%r: no %s in %s" % (cmd, option, (out + err)[:200]))
    expect(not wrong, " | ".join(wrong[:4]))


def a_quote_split_option_is_asked(r):
    d = repo(r, "t378-split")
    n = each_path(r, d, [(cmd, "ask:?") for cmd, _o in SPLIT])
    named(r, d, SPLIT)
    # A harness that cannot ask refuses it.
    n += each_path(r, d, [(cmd, "block:cannot") for cmd, _o in SPLIT[:3] + SPLIT[29:34]], harness="codex")
    return "%d answers" % n


def a_frame_hides_nothing_from_either_rule(r):
    """The forced-push rule finds git behind each frame; this rule finds it behind the same ones."""
    d, end = repo(r, "t378-frames"), lambda f: '"' if f.startswith("bash") else ""
    push = "pu" + "sh --fo" + "rce"
    n = each_path(r, d, [(f + push + end(f), "block:other") for f in FRAMES])
    n += each_path(r, d, [(f + "log --o''utput=x" + end(f), "ask:?") for f in FRAMES])
    named(r, d, [(f + push + end(f), "forced push rewrites") for f in FRAMES] + [(f + "log --o''utput=x" + end(f), "--output") for f in FRAMES])
    return "%d answers" % n


def the_whole_command_is_read(r):
    d = repo(r, "t378-whole")
    n = each_path(r, d, [(cmd, "ask:?") for cmd, _o in SPLIT2])
    named(r, d, SPLIT2)
    out = guard(r, d, "git log --o''utput=x; git log --" + B + "output=y")[1]
    expect(out.count("--output of git log") == 1, "an option is named once: %s" % out[:300])
    return "%d answers" % n


def a_plain_option_is_left_to_the_settings(r):
    d = repo(r, "t378-plain")
    n = each_path(r, d, [(cmd, "allow") for cmd in PLAIN])
    n += each_path(r, d, [(cmd, "allow") for cmd in PLAIN[:6]], harness="codex")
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
    n = each_path(r, d, [(cmd, "ask:?") for cmd in HOSTNAME])
    named(r, d, [(cmd, "--hostname-bin") for cmd in HOSTNAME])
    return "%d answers" % n


def commands_without_the_options_pass(r):
    d = repo(r, "t378-pass")
    n = each_path(r, d, [(cmd, "allow") for cmd in PASSES + [LONG]])
    return "%d answers" % n


def a_long_text_asks_the_clock_first(r):
    """UAK-485: a step that nothing can stop first asks `fits`. In a copy where the Nth question asked by this rule is refused,
    a long command is at the first; there is no second reading; one that names no such option asks nothing here."""
    d, own, n = repo(r, "t378-clock"), r.package, 0
    call = "  guard_rules   # UAK-375: every"
    first, both = "gh pr view 1 --j''q .a", "gh pr view 1 '-c' q --json title"
    try:
        for at, cmd, refused in ((1, first, True), (1, both, True), (2, first, False), (2, both, False), (1, "gh pr view 1 '-c'", False)):
            r.package = length.guard_copy(r, "t378-late-%d" % n, (call, "  gx=0; fits() { [ \"$GR_RUN\" != guard_rule_asked_options ] || "
                                          "{ gx=$((gx + 1)); [ $gx -ne %d ] || block \"late: $1 ${#2}\"; }; }\n" % at + call))
            _rc, out, err = guard(r, d, cmd + " a" * 3000)
            n += 1
            expect(("late: words 6" in err) == refused, "question %d of %r: %s" % (at, cmd, (out + err)[:300]))
    finally:
        r.package = own
    return "%d answers" % n


TESTS = [a_quote_split_option_is_asked, a_frame_hides_nothing_from_either_rule, the_whole_command_is_read, a_plain_option_is_left_to_the_settings, rg_hostname_bin_is_asked,
         commands_without_the_options_pass, a_long_text_asks_the_clock_first]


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
