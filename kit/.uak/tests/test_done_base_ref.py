#!/usr/bin/env python3
"""UAK-482: the critic check and the test gate of `done` read the base as `origin/$BASE`. Git looks a short name up among
tags and local branches first, so a local branch called `origin/main` changed both answers, and a project whose remote has
another name had no base at all. And one changed file whose name Git quotes made any critique stale. The four named tests
run `done` in a project with a bare remote; the tables call the two functions, one row per name or ref."""
import argparse
import concurrent.futures
import os
import tempfile
from pathlib import Path

from test_critic_after_base_merge import Repo, commit, plain_merge
from test_hack import Runner, expect, resolve_binary
from test_v57 import run_as, set_project

PROJECT = ("Backlog-Approved: yes\nAutonomy: yes\nAuto-Merge: yes\nReview-Mode: claims\nEvents-Per-Session: 100\n"
           "Checkpoint-Percent: 60\nUI-Paths: src/\n")
SPEC = "def test_a():\n    assert add(1, 1) == 2\n    assert add(2, 2) == 4\n"
WEAKER = SPEC.replace("    assert add(2, 2) == 4\n", "")
WINDOWS = os.name == "nt"  # its file systems hold no quote, backslash, tab, new line, *, ? or : in a name


def criticised(r, name, ui="src/"):
    """A task with a UI commit and a SHIP critique of it; tests/test_a.py is on main."""
    f = r.fixture(name, paths={"HACK-001": "src/, docs/, tests/"}, count=1)
    commit(r, f.seed, "tests/test_a.py", SPEC, "a test on main")
    set_project(f, PROJECT.replace("UI-Paths: src/", "UI-Paths: " + ui))
    f.claim(0, "HACK-001")
    wt = f.worktrees[0]
    commit(r, wt, "src/one.txt", "ui\n", "ui")
    shots = wt / ".uak-shots/HACK-001"
    shots.mkdir(parents=True)
    (shots / "critic.txt").write_text("VERDICT: SHIP %s\n" % r.g(wt, "rev-parse", "--short=7", "HEAD").stdout.strip(), encoding="utf-8")
    for png in ("1280.png", "390.png"):
        (shots / png).write_bytes(b"\x89PNG fake")
    return f


def base_lands(r, f):
    """Main gets another task's screen and a changed test, and the task merges it. Returns main's commit before that."""
    wt = f.worktrees[0]
    old = r.g(wt, "rev-parse", "refs/remotes/origin/main").stdout.strip()
    commit(r, f.seed, "src/landed.txt", "another task's screen\n", "another task lands")
    commit(r, f.seed, "tests/test_a.py", WEAKER, "a test changed on main, with its own permission")
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(wt, "fetch", "-q", "origin", "main")
    r.g(wt, "merge", "-q", "--no-edit", "refs/remotes/origin/main")
    return old


def done(r, f, now, remote="origin"):
    r.g(f.worktrees[0], "push", "-q", remote, f.branches[0])
    out = run_as(f, 0, "done", "HACK-001", "--pr", "https://example.test/pull/1", "--evidence", "ok", now=now,
                 allowed=None, env={"UAK_REMOTE": remote})
    return out.returncode, out.stdout + out.stderr


def accepted(answer, what):
    rc, text = answer
    expect(rc == 0 and "REVIEW" in text, "Expected: %s: done accepts it; got rc %d %s" % (what, rc, text[-600:]))


def refused(answer, words, what):
    rc, text = answer
    expect(rc == 3 and words in text, "Expected: %s: done refuses with '%s'; got rc %d %s" % (what, words, rc, text[-600:]))


def a_local_branch_named_like_the_remote_changes_nothing(r):
    f = criticised(r, "br-local")
    old = base_lands(r, f)
    wt = f.worktrees[0]
    r.g(wt, "update-ref", "refs/heads/origin/main", old)
    accepted(done(r, f, 1000010), "a local branch origin/main at an old commit")
    return "old branch, accepted"


def a_quoted_name_outside_the_ui_keeps_the_critique(r):
    f = criticised(r, "br-quoted")
    wt = f.worktrees[0]
    names = ["docs/ñ.md"] + ([] if WINDOWS else ['docs/no"te.md'])
    for name in names:
        commit(r, wt, name, "note\n", "a note")
    accepted(done(r, f, 1000010), "notes %s after the critique" % names)
    return "%d names" % len(names)


def a_ui_name_with_a_space_still_invalidates_it(r):
    f = criticised(r, "br-space")
    commit(r, f.worktrees[0], "src/my screen.txt", "ui\n", "a screen after the critique")
    refused(done(r, f, 1000010), "about another commit", "a screen with a space in its name")
    return "refused"


def a_ui_entry_the_parser_splits_still_holds_its_file(r):
    for n, (ui, name) in enumerate([("src/Ventas, Compras/", "src/Ventas, Compras/x.tsx"), ("src/icon#dark.svg", "src/icon#dark.svg")]):
        f = criticised(r, "br-entry-%d" % n, ui)
        commit(r, f.worktrees[0], name, "ui\n", "a screen after the critique")
        refused(done(r, f, 1000010), "about another commit", "UI-Paths %s, %s changed" % (ui, name))
    return "2 refused"


def the_remote_is_the_configured_one(r):
    f = criticised(r, "br-remote")
    base_lands(r, f)
    wt = f.worktrees[0]
    r.g(wt, "remote", "rename", "origin", "team")
    commit(r, wt, "tests/test_a.py", WEAKER.replace("== 2", "== 3"), "weaken a test")
    refused(done(r, f, 1000010, "team"), "Tests only grow", "a weakened test, the remote named team (the critique holds)")
    commit(r, wt, "tests/test_a.py", WEAKER, "restore it")
    accepted(done(r, f, 1000020, "team"), "the test restored, the remote named team")
    return "team"


# The two functions alone, with REMOTE and BASE as uak sets them. $5: a file with UI-Paths, $6: BASE, $7: REMOTE, $8: a tool whose
# call number $9 of the critic check fails (LATE is printed when it is not called that often).
SCRIPT = r'''
set -u; set -o pipefail; export LC_ALL=C
. "$1/backlog.sh"; . "$1/tests.sh"; . "$1/done.sh"
TXROOT=$2 BASE=$6 REMOTE=$7 ID=X-1 ui=$(cat "$5") TX=$2/none EVIDENCE= NO_RED_TEXT=none
rm_task_value() { [ "$1" != Tests ] || printf '%s\n' test_added; }
coord_source_field() { printf 'warn\n'; }
say() { printf '%s\n' "$*"; }
conflict() { printf 'GATE %s\n' "$UAK_CODE"; exit 0; }
normalize_paths "$ui" > "$TXROOT/ui-paths" || exit 9
tip=$(git -C "$3" rev-parse HEAD)
if [ -n "$8" ]; then
  : > "$2/calls"; BREAK_AT=$9
  broken() { # TOOL ARGS
    echo x >> "$TXROOT/calls"
    [ "$(($(wc -l < "$TXROOT/calls")))" -ne "$BREAK_AT" ] || return 2
    command "$@"
  }
  eval "$8() { broken $8 \"\$@\"; }"
fi
if critic_covers_tip "$tip" "$3" "$4"; then echo VALID; else echo STALE; fi
if [ -n "$8" ]; then [ "$(($(wc -l < "$2/calls")))" -ge "$9" ] || echo LATE; exit 0; fi
( test_gate "$tip" "$3"; echo "GATE ok" )
'''


def ask(x, ui="src/", base="main", remote="origin", tool="", call=0):
    """(VALID or STALE, the test gate's answer)"""
    lib = (x.r.package / ".uak/bin/lib").as_posix()
    # By a file: Git Bash expands the braces and globs of an argument that a Windows process gives it.
    (x.tx / "ui-value").write_bytes(ui.encode("utf-8"))
    out = x.r.run([x.r.bash, "-c", SCRIPT, "x", lib, x.tx.as_posix(), x.wt.as_posix(), x.critic.as_posix(),
                   (x.tx / "ui-value").as_posix(), base, remote,
                   tool, str(call)], cwd=x.wt, allowed=None).stdout.split("\n")
    return out[0], (out[1] if len(out) > 1 else "").replace("GATE ", "")


# A file committed after the critique, and whether the critique holds. A name the parser of Paths would split, cut or trim gets
# the parser's answer too (main's), so some names outside the UI are stale. UI-Paths of the rows:
UI = "src/, Web/App.tsx, Pantalla/Botón, app/[id]/page.tsx, mis pantallas/"
NAMES = [("docs/a space.md", "VALID"), ("-dash.md", "VALID"), ("docs/ñandú.md", "VALID"), ("srcs/a.txt", "VALID"),
         ("src.txt", "VALID"), ("web/App.tsx.md", "VALID"), ("docs/a,src/b.md", "STALE"),
         ("app/[slug]/page.tsx", "VALID"), ("docs/{a,b}.md", "VALID"), ("docs/it's.md", "VALID"), (" src/a.md", "STALE"),
         ("src/a space.txt", "STALE"), ("src/-dash.txt", "STALE"), ("src/ñ.txt", "STALE"), ("src/a,b.txt", "STALE"),
         ("src/a#b.txt", "STALE"), ("web/app.tsx", "STALE"), ("pantalla/BOTÓN/x.txt", "STALE"),
         ("app/[id]/page.tsx", "STALE"), ("mis pantallas/a.txt", "STALE")]
POSIX_NAMES = [('docs/a"b.md', "VALID"), ("docs/a\\b.md", "STALE"), ("docs/a\tb.md", "STALE"), ("src\\a.md", "STALE"),
               ("\tsrc/a.md", "STALE"), ("docs/a*.md", "VALID"), ("app/*/a.md", "STALE"), ("c:/a.md", "STALE"), ('"src/a.md', "VALID"),
               ("docs/a\nb.md", "VALID"), ("docs/a\nsrc/b.md", "VALID"), ("srcs\nb.md", "VALID"), ("mis\nb.md", "VALID"),
               ("app\nb.md", "VALID"), ("\nsrc/a.md", "VALID"), ("docs/`a`.md", "VALID"), ("docs/a.md (old)", "VALID"),
               ('src/a"b.txt', "STALE"), ("src/a\\b.txt", "STALE"), ("src/a\tb.txt", "STALE"), ("src/a\nb.txt", "STALE"),
               ("src/\nb.txt", "STALE"), ("web/App.tsx\nb", "STALE"), ('src/"ñ\n\t\\', "STALE")]


# The same under UI-Paths with no character of the parser.
PLAIN = [("docs/mi nota.md", "VALID"), ("docs/año nuevo.md", "VALID"), (" src/b.md", "VALID"), ("docs/a,src/c.md", "STALE"),
         ("docs/a, b.md", "VALID"), ("docs/(shop)/a.md", "VALID"), ("src/a b.tsx", "STALE")]
POSIX_PLAIN = [('docs/no"te.md', "VALID"), ('"src"/a.md', "VALID"), ("docs/c\nd.md", "VALID"), ("docs/a\n,src/b", "STALE"),
               ("docs/c\\d.md", "STALE"), ("docs/c\td.md", "STALE"), ("docs/c\x1bd.md", "STALE"), ("docs/c\rd.md", "STALE"),
               ("docs/c,\nsrc/d.md", "STALE"), ("d*/a.md", "STALE"), ("docs/e, *.md", "STALE"), ("c:/b.md", "STALE"), ('src/no"te.tsx', "STALE")]


def changed_names_are_compared_whole(r):
    rows = [(UI,) + row for row in NAMES + ([] if WINDOWS else POSIX_NAMES)]
    rows += [("src/",) + row for row in ([] if WINDOWS else PLAIN + POSIX_PLAIN)]
    x, wrong = Repo(r, "names"), []
    for ui, name, want in rows:
        x.commit(name, "x\n", "one file")
        got = ask(x, ui)[0]
        if got != want:
            wrong.append("UI-Paths %r, %r: %s, want %s" % (ui, name, got or "(nothing)", want))
        # The next row is judged from this commit on.
        x.critic.write_text("VERDICT: SHIP %s\n" % x.g("rev-parse", "HEAD").strip(), encoding="utf-8")
    expect(not wrong, "Expected: every name one name; got " + "; ".join(wrong))
    return "%d names%s" % (len(rows), ", on Windows only those of NAMES" if WINDOWS else "")


def the_kinds_of_ui_path_keep_their_meaning(r):
    wrong = []
    x = Repo(r, "kinds")
    for ui, name, want in [(".", "docs/a.md", "STALE"), ("css/a.css#block:top", "css/a.css", "STALE"),
                           ("css/a.css#block:top", "css/b.css", "VALID"), ("lib/ui/", "lib", "STALE"),  # lib: as a submodule
                           ("lib/ui/", "li", "VALID"), ("web/*.tsx", "web/z.txt", "STALE"),
                           ("docs/ui#1.css", "docs/ui#1.css", "STALE"), ("docs/ui#1.css", "docs/ui#2.css", "VALID")]:
        x.commit(name, ui + "\n", "one file")
        got = ask(x, ui)[0]
        if got != want:
            wrong.append("UI-Paths %s, %s: %s, want %s" % (ui, name, got or "(nothing)", want))
        x.critic.write_text("VERDICT: SHIP %s\n" % x.g("rev-parse", "HEAD").strip(), encoding="utf-8")
    expect(not wrong, "Expected: UI paths as before; got " + "; ".join(wrong))
    return "8 kinds"


# UI-Paths, a changed file inside it (the critique is stale) and one outside (it holds). The parser of UI-Paths splits or
# cuts each entry, and a changed name in the same way: with such a character on either side its answer counts too.
ENTRIES = [("src/a,b/", "src/a,b/x.tsx", "docs/a.md"), ("src/Ventas, Compras/", "src/Ventas, Compras/x.tsx", "src/Rentas/x.tsx"),
           ("src/ventas, compras/", "src/Ventas, Compras/y.tsx", "docs/b.md"),
           ("lib/, src/Ventas, Compras/, web/", "src/Ventas, Compras/z.tsx", "docs/c.md"),
           ("src/Uno, Dos/**", "src/Uno, Dos/x.tsx", "docs/d.md"), ("src/Uno, Tres/*", "src/Uno, Tres/x.tsx", "docs/e.md"),
           ("src/Uno, Seis/a[bc].tsx", "src/Uno, Seis/ab.tsx", "docs/f.md"),
           ("src/icon#dark.svg", "src/icon#dark.svg", "src/other.svg"), ("src/{a}/", "src/{a}/x.tsx", "docs/g.md"),
           ("src/{{name}}/", "src/{{name}}/x.tsx", "docs/h.md"), ("src/{{name}}/a[bc].tsx", "src/{{name}}/ab.tsx", "docs/i.md"),
           ("src/{p,q}/", "src/q/x.tsx", "docs/j.md"), ("src/{p,q}/", "src/{p,q}/x.tsx", "src/r/x.tsx"),
           ("src/a`b/", "src/a`b/x.tsx", "docs/k.md"), ("`src/t1/`, `src/t2/`", "src/t2/x.tsx", "src/t3/x.tsx"),
           ("app/Home (old)", "app/Home (old)", "app/Homes"), ("mis pantallas/", "mis pantallas/x.tsx", "mis/x.tsx"),
           ("app/[id]/", "app/[id]/x.tsx", "app/[slug]/x.tsx"), ("app/[a, b]/", "app/[a, b]/x.tsx", "docs/l.md"),
           ("src/**", "src/y1.tsx", "docs/y1.md"), ("src/*, web/*", "src/y2.tsx", "docs/y2.md"),
           ("mis pantallas/x (the screens)", "mis pantallas/x/a.tsx", "docs/z.md"),
           ("src/Ventas, Compras/ (the screens)", "src/Ventas, Compras/n1.tsx", "docs/n1.md"),
           ("src/, web/a,b.tsx (home)", "web/a,b.tsx", "docs/n2.md"),
           ("lib/, src/a,b/ (screens), web/", "src/a,b/n3.tsx", "docs/n3.md"),
           ("src/a, b/", "src/a,b/n4.tsx", "docs/n4.md"), ("src/a,b/", "src/a, b/n5.tsx", "docs/n5.md"),
           ("src/a,b/", " src/a/n6.tsx", "docs/n6 a.md"),
           ("src/, web/", " web/n7.tsx", "docs/n7 a.md")]
POSIX_ENTRIES = [("src/w\\v/", "src/w\\v/x.tsx", "docs/m.md"), ("src\\win\\", "src/win/x.tsx", "docs/n.md"),
                 ("src/t\tu/", "src/t\tu/x.tsx", "docs/o.md"), ("src/s*r/", "src/s*r/x.tsx", "docs/p.md"),
                 ("src/m?n/", "src/m?n/x.tsx", "docs/q.md"), ("app/[id]/", "app/[id]/\"y\".tsx", "docs/\"r\".md"),
                 ("src/{{name}}/a[bc].tsx", 'src/{{name}}/a"b.tsx', "docs/s.md"),
                 ("web/{k,l}/", "web/l/x.tsx", 'docs/"t".md'), ("src/{ { , 'z/**/", "src/{ { , 'z/p, q.tsx", "docs/u.md")]


def ui_entries_hold_their_own_files(r):
    rows = ENTRIES + POSIX_ENTRIES
    if WINDOWS:  # one per character of the parser that its file systems hold (see SLOW)
        rows = [row for row in ENTRIES if row[0] in ("src/Ventas, Compras/", "src/icon#dark.svg", "src/{{name}}/", "src/a`b/",
                                                     "src/Ventas, Compras/ (the screens)", "app/[id]/")]
    x, wrong = Repo(r, "entries"), []
    for ui, inside, outside in rows:
        for name, want in (() if WINDOWS else ((outside, "VALID"),)) + ((inside, "STALE"),):  # Windows: see SLOW
            x.commit(name, "x\n", "one file")
            # As uak reads the field: every backtick of the value is dropped before the parser sees it.
            got = ask(x, ui.replace("`", ""))[0]
            if got != want:
                wrong.append("UI-Paths %r, %r changed: %s, want %s" % (ui, name, got or "(nothing)", want))
            x.critic.write_text("VERDICT: SHIP %s\n" % x.g("rev-parse", "HEAD").strip(), encoding="utf-8")
    expect(not wrong, "Expected: every entry holds its own files; got " + "; ".join(wrong))
    return "%d entries%s" % (len(rows), ", on Windows one per character" if WINDOWS else "")


# UI-Paths with an entry the parser misreads (a comma in its note, an unclosed brace, a note stuck to the path, a folder that
# ends in a blank), and a folder. The misreading is the parser's: here every name of a folder gets the answer of a plain one.
MISREAD = [("docs/, src/screens/ (home, login)", "src/screens/"), ("docs/, src/screens/ (home, login)", "docs/"),
           ("src/a{b, web/", "web/"), ("src/a{b, web/", "src/a{b/"), ("src/a{b, web/", "src/"),
           ("docs/, src/forms(login)", "src/forms/"), ("docs/, src/forms(login)", "docs/"),
           ("docs/, src/end , web/", "src/end /"), ("docs/, src/end , web/", "web/")]
PARSER = r'''
. "$1/backlog.sh"
normalize_paths "$(cat "$2")" > "$4/ui" && normalize_paths "$3" > "$4/name" || exit 9
if overlaps "$4/name" "$4/ui"; then echo STALE; else echo VALID; fi
'''


def a_quoted_name_gets_the_answer_of_a_plain_one(r):
    x, wrong = Repo(r, "misread"), []
    for n, (ui, folder) in enumerate(MISREAD):
        answers = []
        for name in ("ab%d.tsx", 'a"b%d.tsx', "ñ%d.tsx", "a b%d.tsx"):
            x.commit(folder + name % n, "x\n", "one file")
            answers.append(ask(x, ui)[0])
            x.critic.write_text("VERDICT: SHIP %s\n" % x.g("rev-parse", "HEAD").strip(), encoding="utf-8")
        parser = x.r.run([x.r.bash, "-c", PARSER, "x", (x.r.package / ".uak/bin/lib").as_posix(), (x.tx / "ui-value").as_posix(),
                          folder + "ab%d.tsx" % n, x.tx.as_posix()]).stdout.strip()
        if answers != [parser] * 4:
            wrong.append("UI-Paths %r, in %r: plain, quoted, non-ASCII, blank %s; the parser on the plain one %s" % (ui, folder, answers, parser))
    expect(not wrong, "Expected: one answer in a folder; got " + "; ".join(wrong))
    return "%d folders" % len(MISREAD)


def a_failing_tool_never_keeps_the_critique(r):
    """The critique holds here only because the base is read: whichever single call fails, the answer is STALE."""
    x = Repo(r, "broken")
    plain_merge(x)
    x.commit("docs/a.md", "note\n", "a note")
    wrong, total = [], 0
    for ui in ("src/", "src/, web/{a}/"):  # the second one takes the parser's comparison too
        expect(ask(x, ui)[0] == "VALID", "Expected: VALID with every tool working, UI-Paths " + ui)
        for tool in ("git", "tr", "cut", "awk"):
            for call in range(1, 30):
                got = ask(x, ui, tool=tool, call=call)
                if got[1] == "LATE":
                    break
                total += 1
                if got[0] != "STALE":
                    wrong.append("%s, %s call %d: %s" % (ui, tool, call, got[0] or "(nothing)"))
    expect(total > 16, "Expected: more than 16 calls to break; got %d" % total)
    expect(not wrong, "Expected: STALE when a tool fails; got " + "; ".join(wrong))
    return "%d calls" % total


def on_ref(x, ref):
    """The base's commit is known only by `ref`."""
    x.g("update-ref", ref, "refs/remotes/origin/main")
    x.g("update-ref", "-d", "refs/remotes/origin/main")


def the_base_is_the_full_remote_ref(r):
    good, blind = ("VALID", "ok"), ("STALE", "tests-unread")
    wrong = []

    def row(what, want, prepare, base="main", remote="origin"):
        x = Repo(r, "ref-%d" % len(seen))
        seen.append(what)
        old = x.g("rev-parse", "refs/remotes/origin/main").strip()
        x.commit("tests/test_b.py", "def test_added():\n    assert True\n", "the named test")
        plain_merge(x)
        prepare(x, old)
        got = ask(x, base=base, remote=remote)
        if got != want:
            wrong.append("%s: %s, want %s" % (what, got, want))

    seen = []
    row("the remote's ref alone", good, lambda x, old: None)
    row("a local branch origin/main at an old commit", good, lambda x, old: x.g("update-ref", "refs/heads/origin/main", old))
    row("a local branch origin/main at the tip", good, lambda x, old: x.g("update-ref", "refs/heads/origin/main", "HEAD"))
    row("a tag origin/main at an old commit", good, lambda x, old: x.g("update-ref", "refs/tags/origin/main", old))
    row("a tag origin/main at the tip", good, lambda x, old: x.g("update-ref", "refs/tags/origin/main", "HEAD"))
    row("a remote named upstream", good, lambda x, old: on_ref(x, "refs/remotes/upstream/main"), remote="upstream")
    row("a base with a slash", good, lambda x, old: on_ref(x, "refs/remotes/origin/release/1.x"), base="release/1.x")
    row("a file named like the ref", good, lambda x, old: x.commit("refs/remotes/origin/main", "x\n", "a file"))
    row("no remote ref", blind, lambda x, old: x.g("update-ref", "-d", "refs/remotes/origin/main"))
    row("no remote ref, a local branch origin/main", blind, lambda x, old: on_ref(x, "refs/heads/origin/main"))
    expect(not wrong, "Expected: the base read from the remote's ref; got " + "; ".join(wrong))
    return "%d refs" % len(seen)


TESTS = [a_local_branch_named_like_the_remote_changes_nothing, a_quoted_name_outside_the_ui_keeps_the_critique,
         a_ui_name_with_a_space_still_invalidates_it, the_remote_is_the_configured_one, changed_names_are_compared_whole,
         a_ui_entry_the_parser_splits_still_holds_its_file, ui_entries_hold_their_own_files,
         a_quoted_name_gets_the_answer_of_a_plain_one,
         the_kinds_of_ui_path_keep_their_meaning, a_failing_tool_never_keeps_the_critique, the_base_is_the_full_remote_ref]

# Not run on Windows, where the file took 193 s with more cases (run 51296061535): each says which case
# there reads the same code, or why none is needed.
SLOW = {a_local_branch_named_like_the_remote_changes_nothing: "the_base_is_the_full_remote_ref has this branch",
        a_ui_name_with_a_space_still_invalidates_it: "changed_names_are_compared_whole has this name",
        a_ui_entry_the_parser_splits_still_holds_its_file: "ui_entries_hold_their_own_files has both entries",
        a_quoted_name_outside_the_ui_keeps_the_critique: "changed_names_are_compared_whole has the one name Windows can hold",
        a_quoted_name_gets_the_answer_of_a_plain_one: "Windows holds no quote in a name and no blank at the end of a folder",
        the_kinds_of_ui_path_keep_their_meaning: "shell logic with no path or name of Windows",
        a_failing_tool_never_keeps_the_critique: "some 40 calls of the function; shell logic with no path or name of Windows"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    parser.add_argument("--jobs", type=int, default=1 if WINDOWS else 3, help="independent scenes at once")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-done-base-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            if WINDOWS and test in SLOW and not args.case:
                return True, "SKIP %s (Windows, for time: %s)" % (test.__name__, SLOW[test])
            try:
                return True, "PASS %s (%s)" % (test.__name__, test(runner))
            except Exception as exc:  # noqa: BLE001
                return False, "FAIL %s (%s)" % (test.__name__, str(exc)[:3500])

        # Each scene has a repository, a transaction folder and a clock (UAK_NOW) of its own: they run three at a time.
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            for ok, line in pool.map(one, [t for t in TESTS if not args.case or t.__name__ == args.case]):
                ok_all = ok_all and ok
                print(line, flush=True)
    print("DONE_BASE_REF_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
