#!/usr/bin/env python3
"""UAK-325: every refusal of the guard that names a git word reads one result, `shell_words`: the words of a segment
as the shell reads them. Why (follow-ups 74 and 91, played again on 2026-12-06 on main 440a664): only the worktree rule
read backslash-free words (UAK-270) and only the commit / pull request words were stripped (UAK-322), so a force push
with a backslash inside the word git, push or --force, `git reset --hard` / `git branch -D` written that way, the word
git in ANSI-C quoting ($'git', $'\\x67it'), a variable as the command word, the payload's \\t at the end of gi\\t, and
`bash -c` around any of them were all let through.

Review of UAK-325 (round 1): the one reading must not refuse what only mentions the words. An escaped quote inside one
quoted message (`git commit -m "the \\"git reset --hard\\" rule"`), and an escaped space inside one argument
(`git log --grep=reset\\ --hard`), are one argument to the shell (printf '%s\\n' shows it), so they pass; their twins,
where the words are code (`bash -c "…\\"x\\"; git push -f"`, a force push after the closing quote), stay refused. Also
read: the payload's \\n that glues a refused word (git bra\\nch -D is git branch -D to the shell), the payload's \\t next to
a real TAB, and text nested past the three readings (asked, not let through).

Every command goes through `guard bash claude` (and `guard bash`, a harness that cannot ask) with a JSON payload on
stdin from a file, in a throwaway Git folder, and every row runs twice: as Linux reads it, and with UAK_TEST_SHORT=0,
the path bash 3.2 (macOS) always takes, where `shell_words` is one awk (on Windows once: see ROW_PATHS). The refused
words are built from pieces here, so that no command line of this file's author looks like a refused action."""
import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary

BLOCK, ALLOW = 2, 0
WINDOWS = os.name == "nt"
B = "\\"
NL = "\n"
GIT, PUSH, FORCE = "gi" + "t", "pu" + "sh", "--for" + "ce"
RESET, HARD = "re" + "set", "--ha" + "rd"
BRANCH, WT, REMOVE, CLEAN = "bra" + "nch", "work" + "tree", "re" + "move", "cle" + "an"
NOVERIFY, MIRROR, DELETE = "--no-" + "verify", "--mir" + "ror", "--del" + "ete"
PATHS = {"short": {}, "awk": {"UAK_TEST_SHORT": "0"}}
# Windows (Git Bash is bash 5, so SHORT is 1 KB there): each row runs on the builtin path only, the path a short command
# takes on Windows; the_portable_path_gives_the_same_words still runs the awk (the path of a long command there) on every
# row. The awk path of the other rows is proven on Linux and macOS. The answers not run are counted in the result line.
ROW_PATHS = ("short",) if WINDOWS else tuple(PATHS)
NOT_RUN = [0]

# The reason each refusal gives (the guard's own words), to tell which rule answered.
WHY = {
    "force": "forced push rewrites shared history",
    "delete": "deleting remote branches",
    "base": "skips the merge gate",
    "claims": "the claims branch is written only by uak commands",
    "reset": "destroys uncommitted work",
    "clean": "deletes untracked files",
    "branch": "delete only your merged branches",
    "worktree": "loses uncommitted changes",
    "verify": "skips the pre-commit secret scanner",
    "unread": "could not read",
}
DYNAMIC = "command word is dynamic"
DEEP = "deeper than the guard reads"


def bs(word, at=1):
    """The word with a backslash before its letter number `at` (the shell reads the same word)."""
    return word[:at] + B + word[at:]


def ansi(word, how="plain"):
    """$'word': plain, its first letter as \\xHH, \\NNN, \\uHHHH or \\UHHHHHHHH (the shell reads the same word)."""
    c = ord(word[0])
    head = {"plain": word[0], "hex": B + "x%02x" % c, "oct": B + "%03o" % c, "u": B + "u%04x" % c,
            "U": B + "U%08x" % c}[how]
    return "$'" + head + word[1:] + "'"


def payload(cmd):
    body = {"session_id": "uak325", "tool_name": "Bash", "tool_input": {"command": cmd}}
    return json.dumps(body, ensure_ascii=False)


COUNT = [0]


def guard(r, d, cmd, path="short", harness="claude", env=None, prefix="", timeout=60):
    """The guard on the JSON payload of cmd → (rc, stdout, stderr) as text. prefix: shell text run first (a shim)."""
    COUNT[0] += 1
    n = COUNT[0]
    src, out, err = (r.scratch / ("p325-%d.%s" % (n, x)) for x in ("json", "out", "err"))
    src.write_bytes(payload(cmd).encode("utf-8"))
    script = prefix + 'exec < "$1" > "$2" 2> "$3"; shift 3; exec "$@"'
    args = [r.bash, "-c", script, "_", src.as_posix(), out.as_posix(), err.as_posix(), r.bash,
            str(r.package / ".uak" / "bin" / "guard"), "bash"] + ([harness] if harness else [])
    e = dict(PATHS[path])
    e.update(env or {})
    got = r.run(args, cwd=d, env=e, allowed=None, timeout=timeout)
    return got.returncode, out.read_bytes().decode("utf-8", "replace"), err.read_bytes().decode("utf-8", "replace")


def answer(rc, out, err):
    """What the guard answered: allow, ask, or block:RULE (the rule its reason names)."""
    if rc == ALLOW and '"permissionDecision":"ask"' in out:
        return "ask:dynamic" if DYNAMIC in out else "ask:deep" if DEEP in out else "ask"
    if rc == ALLOW and not err.strip() and not out.strip():
        return "allow"
    if rc == BLOCK:
        if DEEP in err:
            return "block:deep"
        for k, v in WHY.items():
            if v in err:
                return "block:" + k
        return "block:?"
    return "rc %d" % rc


def repo(r, name):
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q")
    return d


def each_path(r, d, rows, harness="claude"):
    """Every row on both paths: the answer must be the one the row wants, on each."""
    seen = []
    NOT_RUN[0] += len(rows) * (len(PATHS) - len(ROW_PATHS))
    for cmd, want in rows:
        got = {}
        for path in ROW_PATHS:
            rc, out, err = guard(r, d, cmd, path=path, harness=harness)
            got[path] = answer(rc, out, err)
            expect(got[path] == want, "%r (%s path): expected %s, got %s (rc %d: %s%s)" % (
                cmd, path, want, got[path], rc, out[-300:], err[-300:]))
        seen.append(got)
    return len(rows) * len(ROW_PATHS)


def an_escaped_command_word_is_refused_by_every_rule(r):
    d = repo(r, "t325-escaped")
    ref = " origin feat/x"
    rows = [
        # What main let through: a backslash inside the command word or the subcommand.
        (bs(GIT) + " " + PUSH + " " + FORCE + ref, "block:force"),
        (GIT + " " + bs(PUSH, 2) + " " + FORCE + ref, "block:force"),
        (GIT + " " + PUSH + " " + bs(FORCE, 4) + ref, "block:force"),
        (bs(GIT) + " " + RESET + " " + HARD, "block:reset"),
        (GIT + " " + bs(RESET, 3) + " " + HARD, "block:reset"),
        (bs(GIT, 2) + " " + BRANCH + " -D feat/x", "block:branch"),
        (GIT + " " + bs(BRANCH, 2) + " -D feat/x", "block:branch"),
        (bs(GIT) + " " + WT + " " + REMOVE + " " + FORCE + " ../wt", "block:worktree"),
        (GIT + " " + bs(WT, 3) + " " + REMOVE + " " + FORCE + " ../wt", "block:worktree"),
        # The payload's \t: gi\t is git as the shell reads it (JSON writes a tab and the letters \ and t alike).
        (bs(GIT, 2) + " " + PUSH + " " + FORCE + ref, "block:force"),
        (bs(GIT, 2) + " " + RESET + " " + HARD, "block:reset"),
        # Every other rule that names a git word reads the same words.
        (bs(GIT) + " " + PUSH + " " + MIRROR + " origin", "block:force"),
        (bs(GIT) + " " + PUSH + " origin " + DELETE + " feat/x", "block:delete"),
        (bs(GIT) + " " + PUSH + " origin main", "block:base"),
        (bs(GIT) + " " + PUSH + " origin claims", "block:claims"),
        (bs(GIT) + " " + CLEAN + " -fd", "block:clean"),
        (bs(GIT) + " commit " + NOVERIFY + " -m wip", "block:verify"),
        # The flags too: a backslash inside --delete and --no-verify.
        (GIT + " " + PUSH + " origin " + bs(DELETE, 5) + " feat/x", "block:delete"),
        (GIT + " commit " + bs(NOVERIFY, 8) + " -m wip", "block:verify"),
        # Refused before, and still: the plain forms, empty quotes, command, a path, a backslash before the word.
        (GIT + " " + PUSH + " " + FORCE + ref, "block:force"),
        ("g''it " + PUSH + " -f" + ref, "block:force"),
        ("command " + GIT + " " + RESET + " " + HARD, "block:reset"),
        ("/usr/bin/" + GIT + " " + BRANCH + " -D feat/x", "block:branch"),
        (B + GIT + " " + WT + " " + REMOVE + " -f ../wt", "block:worktree"),
        (GIT + "\t" + PUSH + "\t" + FORCE + ref, "block:force"),
        # The payload's \n is a newline or the letters \ and n (JSON writes both alike); outside quotes the shell reads
        # bra\nch as branch, so a \n that glues a refused word (branch, clean, main, a -n flag) is read both ways.
        (GIT + " bra" + B + "nch -D feat/x", "block:branch"),
        (GIT + " clea" + B + "n -fd", "block:clean"),
        (GIT + " " + PUSH + " origin mai" + B + "n", "block:base"),
        (GIT + " commit -" + B + "n -m wip", "block:verify"),
        # The payload's \t right before a real TAB: gi\t<TAB>reset is git reset.
        (bs(GIT, 2) + "\t" + RESET + " " + HARD, "block:reset"),
        # An escaped quote ends no quoted text, and what follows the closing quote is still read (review of UAK-325).
        ("bash -c \"" + GIT + " commit -m " + B + "\"x" + B + "\"; " + GIT + " " + PUSH + " -f\"", "block:force"),
        (GIT + ' commit -m "x" && ' + GIT + " " + RESET + " " + HARD, "block:reset"),
        (GIT + ' commit -m "say ' + B + '"x' + B + '"" ; ' + GIT + " " + PUSH + " " + FORCE, "block:force"),
        (GIT + ' commit -m "a ' + B + '"quoted' + B + '" word" && ' + GIT + " " + PUSH + " " + FORCE + ref, "block:force"),
        (GIT + ' commit -m "a b ' + B + B + '" ; ' + GIT + " " + PUSH + ' -f "x"', "block:force"),
        (GIT + ' commit -m "cost ' + B + '$(x) a b" ; ' + GIT + " " + PUSH + " -f", "block:force"),
        # An escaped quote outside quotes opens nothing: main read the rest up to the next quote as prose, and let the
        # force push and the reset between them through.
        ("echo don" + B + "'t; " + GIT + " " + PUSH + " -f; echo 'x'", "block:force"),
        ("echo " + B + '"a b c; ' + GIT + " " + RESET + " " + HARD + "; echo " + B + '"', "block:reset"),
        # An escaped space keeps the word before it whole; the word after it is still read (as on main), and eval
        # splits the words again.
        (GIT + " log --grep=" + RESET + B + " x && " + GIT + " " + RESET + " " + HARD, "block:reset"),
        (GIT + " " + PUSH + B + " -f" + ref, "block:force"),
        ("watch " + GIT + " " + PUSH + B + " -f" + ref, "block:force"),
        ("eval " + GIT + B + " " + RESET + " " + HARD, "block:reset"),
        # The worktree rule drops a backslash left in the words, as it read the raw text before (watch runs its words
        # as a script).
        ("watch " + GIT + B + " " + WT + B + " " + REMOVE + " " + FORCE + " ../wt", "block:worktree"),
    ]
    return "%d answers" % each_path(r, d, rows)


def ansi_c_quoting_is_read_as_the_shell_reads_it(r):
    d = repo(r, "t325-ansi")
    rows = [
        (ansi(GIT) + " " + WT + " " + REMOVE + " " + FORCE + " ../wt", "block:worktree"),
        (ansi(GIT) + " " + RESET + " " + HARD, "block:reset"),
        (ansi(GIT, "hex") + " " + PUSH + " -f origin feat/x", "block:force"),
        (ansi(GIT, "oct") + " " + RESET + " " + HARD, "block:reset"),
        (ansi(GIT, "u") + " " + BRANCH + " -D feat/x", "block:branch"),
        (ansi(GIT, "U") + " " + CLEAN + " -f", "block:clean"),
        (GIT + " " + PUSH + " " + "$'" + B + "x2d" + B + "055" + FORCE[2:] + "' origin feat/x", "block:force"),
        (GIT + " " + PUSH + " " + "$'" + FORCE + "' origin feat/x", "block:force"),
        # $"…" is read as "…".
        ('$"' + GIT + '" ' + RESET + " " + HARD, "block:reset"),
        # \\ in $'…' is one backslash: the shell runs g\it, which is not git.
        ("$'g" + B + B + "it' " + PUSH + " " + FORCE + " origin feat/x", "allow"),
        # Inside single quotes a backslash is a letter: 'g\it' is not git.
        ("'g" + B + "it' " + RESET + " " + HARD, "allow"),
        # A code point that is no character, and one past Unicode: read, not a failure.
        ("echo $'" + B + "ud800' $'" + B + "U0011ffff' $'" + B + "xZZ'", "allow"),
    ]
    return "%d answers" % each_path(r, d, rows)


def a_dynamic_command_word_with_a_refused_pair_is_asked(r):
    d = repo(r, "t325-dynamic")
    asked = [
        ("G=" + GIT + "; $G " + PUSH + " -f origin feat/x", "ask:dynamic"),
        ("${G} " + RESET + " " + HARD, "ask:dynamic"),
        ('"$G" ' + BRANCH + " -D feat/x", "ask:dynamic"),
        ("$(echo " + GIT + ") " + WT + " " + REMOVE + " " + FORCE + " ../wt", "ask:dynamic"),
        ("`echo " + GIT + "` " + CLEAN + " -f", "ask:dynamic"),
        ("env -i $G " + PUSH + " " + FORCE + " origin feat/x", "ask:dynamic"),
    ]
    passes = [
        ("$EDITOR f", "allow"),
        ('"$PYTHON" -m pytest -q', "allow"),
        ("$G status && $G " + PUSH + " origin feat/x", "allow"),
        ("$(echo " + GIT + ") log --oneline", "allow"),
    ]
    n = each_path(r, d, asked + passes)
    # A harness that cannot ask (Codex, Cursor, Gemini): refused, with the reason.
    for cmd, _ in asked[:2]:
        rc, out, err = guard(r, d, cmd, harness=None)
        expect(rc == BLOCK and DYNAMIC in err and "cannot ask" in err, "%r without ask: rc %d %r" % (cmd, rc, err[-300:]))
    return "%d answers" % (n + 2)


def text_run_by_bash_c_is_read_the_same_way(r):
    d = repo(r, "t325-bashc")
    rows = [
        ("bash -c '" + bs(GIT) + " " + PUSH + " " + FORCE + " origin feat/x'", "block:force"),
        ('sh -c "' + bs(GIT, 2) + " " + RESET + " " + HARD + '"', "block:reset"),
        ("bash -c $'g" + B + B + "it " + PUSH + " " + FORCE + " origin feat/x'", "block:force"),
        ("eval '" + GIT + " " + bs(BRANCH, 2) + " -D feat/x'", "block:branch"),
        ("bash -c \"bash -c '" + bs(GIT) + " " + CLEAN + " -f'\"", "block:clean"),
        ("bash -c 'echo " + bs(GIT) + "'", "allow"),
        # Only the third reading drops the backslash (the first keeps one of \\, the second is in single quotes).
        ("bash -c \"bash -c 'g" + B + B + "it " + PUSH + " -f origin feat/x'\"", "block:force"),
        ("sh -c 'sh -c \"g" + B + B + "it " + RESET + " " + HARD + "\"'", "block:reset"),
    ]
    n = each_path(r, d, rows)
    # Past the bound (a fourth reading drops the backslash): asked in Claude Code, refused where the harness cannot
    # ask; main let it through. A plain force push is refused at any depth: its words need no reading.
    deep = "bash -c \"bash -c 'bash -c " + B + '"g' + B * 4 + "it " + PUSH + " -f origin feat/x" + B + "\"'\""
    plain = GIT + " " + PUSH + " -f origin feat/x"
    for _ in range(7):
        plain = "bash -c " + "'" + plain.replace("'", "'" + B + "''") + "'"
    deep_wt = deep.replace(PUSH + " -f origin feat/x", WT + " " + REMOVE + " " + FORCE + " ../wt")
    n += each_path(r, d, [(deep, "ask:deep"), (plain, "block:force"), (deep_wt, "block:worktree")])
    n += each_path(r, d, [(deep, "block:deep")], harness=None)
    return "%d answers" % n


AWK_SHIM = 'awk() { case "$*" in *"function sw_level("*) return %d;; esac; command awk "$@"; }; export -f awk; '


def the_portable_path_gives_the_same_words(r):
    """Past SHORT (1 KB) Linux reads as macOS does (one awk); the short form of each row is read by builtins. Both give
    the same answer, the awk never puts a backslash in a sub/gsub replacement (BSD awk keeps two), an awk that fails
    refuses, and a 300-line heredoc stays under the hook's 5 s."""
    d = repo(r, "t325-portable")
    pad = "echo " + "a" * 1100 + " && "
    rows = [
        (bs(GIT) + " " + PUSH + " " + FORCE + " origin feat/x", "block:force"),
        (ansi(GIT, "hex") + " " + RESET + " " + HARD, "block:reset"),
        (ansi(GIT, "u") + " " + BRANCH + " -D feat/x", "block:branch"),
        (ansi(GIT, "oct") + " " + CLEAN + " -f", "block:clean"),
        (bs(GIT, 2) + " " + WT + " " + REMOVE + " " + FORCE + " ../wt", "block:worktree"),
        ("bash -c '" + bs(GIT) + " " + PUSH + " origin main'", "block:base"),
        ("G=" + GIT + "; $G " + RESET + " " + HARD, "ask:dynamic"),
        ("echo $'caf" + B + "u00e9 " + B + "U0001F600' '" + bs(GIT) + "' " + B + "$x", "allow"),
    ]
    for cmd, want in rows:
        for c in (cmd, pad + cmd):  # short: builtins (as Linux reads it); long: the awk
            got = {p: answer(*guard(r, d, c, path=p)) for p in PATHS}
            expect(got == {"short": want, "awk": want}, "%r…: expected %s on both paths, got %r" % (c[-80:], want, got))
    # No replacement of a sub/gsub in shell_words holds a backslash (BSD awk keeps both of \\ where gawk writes one).
    src = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    m = re.search(r"(?ms)^shell_words\(\) \{[^\n]*\n.*?^\}\n", src)
    expect(m is not None, "shell_words not found at column 0 in the guard")
    reps = re.findall(r'\bg?sub\(\s*/(?:[^/\\\n]|\\.)*/\s*,\s*"((?:[^"\\\n]|\\.)*)"', m.group(0))
    expect(reps and not [x for x in reps if B in x], "a sub/gsub replacement in shell_words holds a backslash: %r" % reps)
    # An awk that fails (a program it cannot parse, or none at all) refuses, and says why; a plain command passes.
    for fail in (2, 127):
        for cmd in (bs(GIT) + " " + PUSH + " " + FORCE + " origin feat/x", 'echo "hello"'):
            rc, out, err = guard(r, d, cmd, path="awk", prefix=AWK_SHIM % fail)
            expect(rc == BLOCK and WHY["unread"] in err and "awk" in err, "awk exits %d: %r -> rc %d %r" % (fail, cmd, rc, err[-300:]))
        rc, out, err = guard(r, d, GIT + " status", path="awk", prefix=AWK_SHIM % fail)
        expect(rc == ALLOW, "awk exits %d: a command with nothing to read passes: rc %d %r" % (fail, rc, err[-300:]))
    # A 300-line heredoc that is read (its delimiter is not quoted): quotes, backslashes, $'…', a tab on each line.
    body = NL.join('\tv_%d = "x" \\ $\'' % i + B + "x41' && " + GIT + " log -%d 'a b' # \\\\t" % i for i in range(300))
    cmd = "cat > big.txt <<EOF" + NL + body + NL + "EOF"
    took = {}
    for path in PATHS:
        for attempt in (1, 2):  # a slow runner, once: only a second time over the limit counts (as test_v592)
            t = time.monotonic()
            got = answer(*guard(r, d, cmd, path=path))
            took[path] = time.monotonic() - t
            if took[path] < 5:
                break
        expect(got == "allow" and took[path] < 5, "a 300-line heredoc (%s path): %s in %.1f s" % (path, got, took[path]))
    got = answer(*guard(r, d, cmd + NL + bs(GIT) + " " + PUSH + " -f origin feat/x", path="awk"))
    expect(got == "block:force", "a force push after the heredoc: %s" % got)
    return "%d rows on both paths and lengths; 300-line heredoc %.1f s (short) / %.1f s (awk)" % (
        len(rows), took["short"], took["awk"])


def honest_commands_still_pass(r):
    d = repo(r, "t325-honest")
    rows = [
        ('git commit -m "fix: ' + PUSH + ' -d flag parsing"', "allow"),
        ("rg '" + GIT + " " + PUSH + " " + FORCE + "' docs", "allow"),
        ("cat > notes.md <<'EOF'" + NL + bs(GIT) + " " + PUSH + " " + FORCE + NL + ansi(GIT) + " " + RESET + " " + HARD
         + NL + "EOF", "allow"),
        ("echo " + bs(GIT), "allow"),
        ("echo '" + bs(GIT) + " " + PUSH + "' && " + GIT + " " + PUSH + " origin feat/x", "allow"),
        ("printf '%s" + B + "t%s" + B + "n' a b && cut -d$'" + B + "t' -f1 f.tsv", "allow"),
        ("awk -F'" + B + "t' '{print $1}' f.tsv | sort", "allow"),
        ('git log --grep "' + PUSH + ' ' + FORCE + ' handling" --oneline', "allow"),
        ("git commit -m $'docs: g" + B + B + "it and " + B + "x67it are read as git'", "allow"),
        (GIT + " " + PUSH + " -u origin feat/uak-325", "allow"),
        ("git -C \"$WT\" " + PUSH + " origin feat/x", "allow"),
        ("$EDITOR notes.md", "allow"),
        # Review of UAK-325: one quoted argument with an escaped quote inside is one message, as the shell reads it
        # (printf '%s\\n' shows the words); \\, \\$ and \\` inside it too; an escaped space joins one argument.
        (GIT + ' commit -m "docs: the ' + B + '"' + GIT + " " + RESET + " " + HARD + B + '" rule"', "allow"),
        (GIT + ' commit -m "docs: say ' + B + '"never ' + GIT + " " + PUSH + " " + FORCE + B + '" here"', "allow"),
        (GIT + ' commit -m "fix: refuse ' + B + '"' + NOVERIFY + B + '" in hooks"', "allow"),
        ('gh pr create --title t --body "Blocks ' + B + '"' + GIT + " " + PUSH + " -f" + B + '" now"', "allow"),
        (GIT + " log --grep=" + RESET + B + " " + HARD, "allow"),
        (GIT + ' commit -m "docs: ' + B + '"' + GIT + " " + RESET + " " + HARD + " now" + B + '""', "allow"),
        (GIT + ' commit -m "say ' + B + '"' + GIT + " " + PUSH + " " + FORCE + B + '" for ' + B + "$HOME, " + B + "`x" + B
         + '` and ' + B + B + '"', "allow"),
        ('gh pr create --title "fix: ' + B + '"' + GIT + " " + BRANCH + " -D" + B + '" is refused" --body x', "allow"),
        # In a here-document an escaped quote is two letters, as before (its body is not shell-quoted text).
        ("cat > f.md <<EOF" + NL + B + '"' + GIT + " " + PUSH + " " + FORCE + B + '"' + NL + "EOF", "allow"),
        # A real newline between two commands is not a glued word.
        (GIT + " " + PUSH + " origin feat/x" + NL + "rm -f tmp.txt", "allow"),
    ]
    n = each_path(r, d, rows)
    return "%d answers" % (n + each_path(r, d, rows[-10:], harness=None))


TESTS = [an_escaped_command_word_is_refused_by_every_rule, ansi_c_quoting_is_read_as_the_shell_reads_it,
         a_dynamic_command_word_with_a_refused_pair_is_asked, text_run_by_bash_c_is_read_the_same_way,
         the_portable_path_gives_the_same_words, honest_commands_still_pass]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-cmdwords-") as tmp:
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
    print("GUARD_COMMAND_WORDS_RESULT %s (%d guard calls; not run on this system: %d answers of the awk path)" % (
        "PASS" if ok_all else "FAIL", COUNT[0], NOT_RUN[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
