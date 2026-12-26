#!/usr/bin/env python3
"""UAK-457: what `tokens` and the merge gate write on the published branches holds no absolute path. Seen 2026-12-16: in a
public project the claims branch carried the home folders, so the OS user names, of three machines: the `Root:` lines of the
token files and the "(log: PATH)" note of each red gate in the queue and the inbox.

  token_root_has_no_absolute_path   `Root: NAME #1a2b3c4d`, and the -wt line the same; tokens --team still tells the worktrees of
                                    a machine that published from those of one that did not, reads the full paths an older kit
                                    published, and takes C:/x and /c/x for one folder
  gate_log_note_is_relative         `(log: .git/…/uak-out/FILE)`: from the main checkout it opens the log, also when the gate ran
                                    in a worktree; a git folder with another name is not called .git
  claims_hold_no_user_folder        a published token file and a red gate, whose smoke prints paths of this machine, under
                                    /home/<a made-up user>/: neither branch has it
  gate_quoted_line_names_no_folder_of_this_machine   the log line a reason quotes: the checkout is `.`, its -wt `../NAME-wt`, the
                                    home folder `~`, the temporary folder `<tmp>`, in every form a program prints, before the
                                    cut; another folder, and somebody else's, stay as they are; a failed cleaning shows no line

Not here: the `Worktree:` field of a task and its worklog (UAK-458).
Real Git, a local bare remote. Standard library only. Run: python3 kit/.uak/tests/test_claims_no_local_paths.py [--case NAME]."""
import argparse
import os
import re
import shlex
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_review_merge as rm  # noqa: E402
from test_hack import Runner, expect, resolve_binary  # noqa: E402
from test_tokens_coverage import machine_tokens, raw_claims, remove_tree, spend, tokens, with_claims  # noqa: E402
from test_v43 import push_main  # noqa: E402

USER = "qzxwanda"
ROOT_LINE = re.compile(r"Root: (.+) #([0-9a-f]{8})")


def both(out):
    return "rc %d: %s%s" % (out.returncode, out.stdout[-1500:], out.stderr[-1500:])


def roots(text):
    return [l for l in (text or "").splitlines() if l.startswith("Root: ")]


def task_file(task, worktree):
    return "ID: %s\nState: INTEGRATED\nOwner: agent-9\nWorktree: %s\n" % (task, worktree)


def token_root_has_no_absolute_path(r):
    f = with_claims(r, "np-root")
    cfg = spend(r, f, "np-root", 800000, 100000)
    clone = f.clones[0]
    out = tokens(r, f, cfg, "--publish", cwd=clone)
    expect(out.returncode == 0, "publish: " + both(out))
    first = roots(machine_tokens(r, f))
    expect(len(first) == 2 and all(ROOT_LINE.fullmatch(l) for l in first), "two lines, each `Root: NAME #8 hex digits`: %r" % first)
    expect([ROOT_LINE.fullmatch(l).group(1) for l in first] == [clone.name, clone.name + "-wt"], "the folder's name and its -wt: %r" % first)
    expect(first[0].split("#")[1] != first[1].split("#")[1], "a number of each folder's own: %r" % first)
    # Two checkouts of one name, in two places, are two folders.
    twin = f.base / "elsewhere" / clone.name
    r.g(f.base, "clone", "-q", f.remote, twin)
    expect(tokens(r, f, cfg, "--publish", cwd=twin).returncode == 0, "publish from the twin")
    lines = roots(machine_tokens(r, f))
    expect(lines[0].split(" #")[0] == first[0].split(" #")[0] and lines[0] != first[0], "one name, two numbers: %r %r" % (lines, first))
    # The reader. The published file is the twin's now: a worktree beside it is reported, the same name elsewhere is not.
    where = r.run([r.bash, "-c", "pwd -P"], cwd=twin).stdout.strip()

    def missing(files):
        raw_claims(r, f, files)
        out = tokens(r, f, cfg, "--team")
        expect(out.returncode == 0, both(out))
        return out.stdout[out.stdout.index("NOT REPORTED"):] if "NOT REPORTED" in out.stdout else ""
    # The fixture's own task runs beside the first clone: gone from the count once its folder is one of the twin's.
    mine = {"tasks/HACK-001.md": task_file("HACK-001", where + "-wt/hack-001"), "tasks/HACK-002.md": task_file("HACK-002", where),
            "tasks/HACK-003.md": task_file("HACK-003", where + "/inside/it")}
    said = missing(mine)
    expect(said == "", "the machine's own worktrees are reported: %r" % said)
    other = "/srv/other/%s-wt" % twin.name
    said = missing({"tasks/HACK-004.md": task_file("HACK-004", other + "/hack-004")})
    expect("NOT REPORTED: 1 machine(s) (worktrees under %s)" % other in said, "a folder of the same name elsewhere is another machine: %r" % said)
    # That machine publishes with an older kit (full paths), then with this one from Git Bash (/c/…, its tasks say C:/…).
    old = "# Tokens · machine 7 · updated 2020-01-01T00:00Z · last 7 days\n\nRoot: /srv/other/%s\nRoot: %s\n\n" % (twin.name, other)
    said = missing({"tokens/7.md": old})
    expect(said == "", "the full path an older kit published is still read: %r" % said)
    win = "C:/work/app-wt/hack-004"
    said = missing({"tasks/HACK-004.md": task_file("HACK-004", win)})
    expect("worktrees under C:/work/app-wt)" in said, "nobody published that one: %r" % said)
    digits = r.run([r.bash, "-c", "printf %s /c/work/app-wt | git hash-object --stdin"], cwd=twin).stdout[:8]
    for form in (win, win.replace("/", "\\"), "/c/work/app-wt/hack-004"):
        said = missing({"tokens/7.md": old.replace("Root: " + other, "Root: app-wt #" + digits), "tasks/HACK-004.md": task_file("HACK-004", form)})
        expect(said == "", "%s is that folder: %r" % (form, said))
    return "name and number; two of one name; the older form; Windows"


# The line the gate quotes is the last one: a command of a virtualenv in the main checkout, a file at home, the worktrees.
SMOKE = r'''#!/usr/bin/env bash
uakfixturetool
printf '%s/.venv/bin/python3: not found, see %s/.npmrc %s-wt/x\n' "$UAK_MAIN_CHECKOUT" "$HOME" "$UAK_MAIN_CHECKOUT"
exit 1
'''


def red_gate(r, name):
    """HACK-001 approved, and its merge red in the project's smoke. (fixture, the merge's output)."""
    f = rm.fixture(r, name, count=2)
    push_main(f, {".uak/bin/smoke-project": SMOKE}, "A smoke that needs a tool")
    for w in f.worktrees:
        r.g(w, "merge", "--no-edit", "origin/main")
    tip = rm.ready(f, 0, "HACK-001")
    rm.judge(f)
    rm.approve(f, "HACK-001", tip)
    out = f.hack(0, "merge", "HACK-001", now=1000030, allowed=None)
    expect("Smoke red" in out.stdout + out.stderr, "the gate is red: " + both(out))
    return f, out.stdout + out.stderr


GATE_LOG = r'''UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
TXROOT=$(mktemp -d) ID=HACK-001 NOW=2000001 ROOT=$2
printf 'error: a line\n' > "$TXROOT/gate-unit.log"
rm_gate_log unit; rm -rf "$TXROOT"'''


def note_of(text):
    found = re.findall(r"\(log: ([^)]*)\)", text)
    expect(found and len(set(found)) == 1, "one log note: " + text[-1500:])
    return found[0]


def gate_log_note_is_relative(r):
    f, out = red_gate(r, "np-gate")
    note = note_of(out)
    expect(re.fullmatch(r"\.git/worktrees/[^/]+/uak-out/gate-HACK-001-smoke-1000030\.log", note), "relative to the main checkout: " + note)
    expect("uakfixturetool" in (f.clones[0] / note).read_text(encoding="utf-8"), "from the main checkout it opens the log")
    base = r.scratch / "np-unit"
    base.mkdir()

    def unit(root):
        got = r.run([r.bash, "-c", GATE_LOG, "_", (r.package / ".uak/bin").as_posix(), root.as_posix()], cwd=base)
        return note_of(got.stdout)
    r.g(base, "init", "-q", "plain")
    expect(unit(base / "plain") == ".git/uak-out/gate-HACK-001-unit-2000001.log", "in the main checkout: " + unit(base / "plain"))
    # The git folder somewhere else (a submodule, --separate-git-dir): `.git` is a file there, so the note does not say it.
    r.g(base, "init", "-q", "--separate-git-dir", base / "store", "apart")
    note = unit(base / "apart")
    expect(note == "<git folder>/uak-out/gate-HACK-001-unit-2000001.log", "a git folder that is not .git: " + note)
    expect((base / "store/uak-out/gate-HACK-001-unit-2000001.log").is_file(), "the file is where it was")
    return "the worktree, the main checkout, a separate git folder"


def claims_hold_no_user_folder(r):
    f, out = red_gate(r, "np-all")
    expect(": ./.venv/bin/python3: not found, see " in out, "the reason still quotes the line: " + out[-900:])
    cfg = spend(r, f, "np-all", 800000, 100000)
    expect(tokens(r, f, cfg, "--publish").returncode == 0, "publish")
    expect(USER in str(Path(f.clones[0]).resolve()), "the project is under the made-up user's folder")
    seen, bad = [], []
    for branch in ("claims", "claims-box"):
        for name in r.g(f.remote, "ls-tree", "-r", "--name-only", branch).stdout.split():
            seen.append(name)
            for line in r.g(f.remote, "show", "%s:%s" % (branch, name)).stdout.splitlines():
                if re.match(r"-? ?\**Worktree:", line):
                    continue  # UAK-458
                # Only the words that hold it: the whole line says "command not found", which `uak red` reads as a broken test.
                held = [w for w in line.split() if any(mark in w for mark in ("/home/", "/Users/", "C:/Users", "/c/Users", USER))]
                if held:
                    bad.append("%s:%s: %s" % (branch, name, " ".join(held)[:300]))
    expect(any(n.startswith("queue/") for n in seen) and any(n.startswith("tokens/") for n in seen), "both are published: %s" % seen)
    expect(not bad, "a user's folder is published:\n" + "\n".join(bad))
    return "%d files" % len(seen)


# $1 the engine's .uak/bin, $2 the main checkout, $3 the cases: NN.env (assignments), NN.log; the answer goes to NN.out.
QUOTE = r'''UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
TXROOT=$(mktemp -d) ID=HACK-001 NOW=2000001 ROOT=$2
unset TMPDIR TMP TEMP USERPROFILE
for c in "$3"/*.log; do
  cp "$c" "$TXROOT/gate-unit.log" || exit 8
  (. "${c%.log}.env"; rm_gate_log unit) > "${c%.log}.out"
done
rm -rf "$TXROOT"'''


def quoted(r, where, main, cases, path=None):
    '''The line rm_gate_log quotes for each (assignments, log line).'''
    where.mkdir()
    for n, (env, line) in enumerate(cases):
        (where / ("%02d.env" % n)).write_text(env + "\n", encoding="utf-8", newline="\n")
        (where / ("%02d.log" % n)).write_bytes(line.encode("utf-8") + b"\n")
    out = r.run([r.bash, "-c", (path or "") + QUOTE, "_", (r.package / ".uak/bin").as_posix(), main.as_posix(), where.as_posix()],
                cwd=where, allowed=None)
    expect(out.returncode == 0, "the harness ran: " + both(out))
    said = [(where / ("%02d.out" % n)).read_bytes().decode("utf-8") for n in range(len(cases))]
    ends = [re.fullmatch(r": (.*) \(log: \.git/uak-out/gate-HACK-001-unit-2000001\.log\)", s, re.S) for s in said]
    expect(all(ends), "the line and the note: %r" % said)
    return [m.group(1) for m in ends]


def gate_quoted_line_names_no_folder_of_this_machine(r):
    base = r.scratch / "np-line"
    main = base / "my app"
    main.mkdir(parents=True)
    r.g(main, "init", "-q")
    here = r.run([r.bash, "-c", "pwd -P"], cwd=main).stdout.strip()
    person = r.run([r.bash, "-c", "unset HOME; printf %s ~"], cwd=main).stdout
    home = "HOME=/home/" + USER
    odd = "/home/%s.x [1]&b*\u00e9" % USER
    win = "HOME= USERPROFILE='C:\\Users\\%s'" % USER
    U = USER
    rows = [
        # The checkout lies in the home folder: the longest first. The -wt beside it, and a folder that only begins like it.
        ("HOME=" + shlex.quote(here.rsplit("/", 1)[0]), "error %s/a.js %s: %s-wt/t/b %s2/c" % (here, here, here, here),
         "error ./a.js .: ../my app-wt/t/b ~/my app2/c"),
        (home, "/home/%s/.venv/bin/python3: No module named x" % U, "~/.venv/bin/python3: No module named x"),
        (home + "/", "error '/home/{0}' \u2018/home/{0}\u2019 \x1b[36m/home/{0}\x1b[0m /home/{0}. -I/home/{0}/i /home/{0}->x".format(U),
         "error '~' \u2018~\u2019 ?[36m~?[0m ~. -I~/i ~->x"),
        # Other folders, whose names begin like it, and somebody else's.
        (home, "error /home/{0}bel/a /home/{0}-old/b /home/{0}.bak /home/{0}_c /home/{0}\u00e9/d /home/joe/e".format(U), None),
        # The path is text, not a pattern: what a pattern would match is another folder.
        ("HOME=" + shlex.quote(odd), "error %s/a /home/%sqx 1&bb\u00e9/a" % (odd, U), "error ~/a /home/%sqx 1&bb\u00e9/a" % U),
        ("HOME=" + shlex.quote("/home/%s \u00e9" % U), "error file:///home/%s%%20%%C3%%A9/a.mjs \\/home\\/%s \u00e9\\/b" % (U, U),
         "error file://~/a.mjs \\~\\/b"),
        # Windows: the drive in its three forms, escaped, in another case.
        (win, "error C:\\Users\\{0}\\a C:/Users/{0}/b /c/Users/{0}/c 'C:\\\\Users\\\\{0}\\\\d' c:\\users\\{1}\\e C:\\Users\\joe".format(U, U.upper()),
         "error ~\\a ~/b ~/c '~\\\\d' ~\\e C:\\Users\\joe"),
        # The temporary folder, as the shell has it and where it leads; a folder of the project named tmp is not it.
        (home + " TMPDIR=/private/tmp", "error /private/tmp/a /tmp/b \u2018/tmp/c\u2019 src/tmp/d ./tmp/e /tmpx https://tmp/f file:///tmp/g",
         "error <tmp>/a <tmp>/b \u2018<tmp>/c\u2019 src/tmp/d ./tmp/e /tmpx https://tmp/f file://<tmp>/g"),
        (home + " TMPDIR=/var/folders/zz/T/", "error /var/folders/zz/T/a", "error <tmp>/a"),
        # Inside the home folder (Windows): the longest wins whatever the order they are listed in.
        (home + " TMPDIR=/home/%s/Temp" % U, "error /home/{0}/Temp/a /home/{0}/b".format(U), "error <tmp>/a ~/b"),
        # Before the cut: no half path at the end, and what the names leave free is used.
        (home, "error " + "x" * 120 + " /home/%s/a" % U, "error " + "x" * 120 + " ~/a"),
        (home, "error " + ("/home/%s/a " % U) * 60, ("error " + "~/a " * 60)[:140]),
        ("HOME=", "error /usr/lib//x \\ & % 100%2 a//b C:/ C:\\ ~ /", None),
        ("HOME=/", "error /usr/lib/x /", None),
        ("HOME=/c", "error C:/x /c/z /c", None),
        ("HOME=C:/ USERPROFILE='C:\\'", "error C:/x C:\\y /c/z", None),
    ]
    if person.count("/") > 1:  # the account's own home folder, when HOME is not set or says another
        rows += [("unset HOME", "error %s/a" % person, "error ~/a"), (home, "error %s/a" % person, "error ~/a")]
    wrong = []
    for (env, line, want), got in zip(rows, quoted(r, base / "rows", main, [row[:2] for row in rows])):
        if got != (line if want is None else want):
            wrong.append("%s\n  line %r\n  got  %r\n  want %r" % (env, line, got, line if want is None else want))
    # The names come from the test's own folder and its made-up user. `not found` is not said: `uak red` reads it as a broken test.
    expect(not wrong, "%d of %d lines:\n%s" % (len(wrong), len(rows), "\n".join(wrong)))
    # The first cleaning fails and the next would not: no line, never the raw one.
    fake = base / "fake"
    fake.mkdir()
    (fake / "awk").write_text("#!/bin/sh\nif [ ! -e \"$UAK_T_ONCE\" ]; then : > \"$UAK_T_ONCE\"; cat; exit 2; fi\nexec \"$UAK_T_AWK\" \"$@\"\n",
                              encoding="utf-8", newline="\n")
    os.chmod(str(fake / "awk"), 0o755)
    path = 'UAK_T_AWK=$(command -v awk) UAK_T_ONCE=$3/once; export UAK_T_AWK UAK_T_ONCE; PATH="$(cd ../fake && pwd):$PATH"\n'
    got = quoted(r, base / "fails", main, [(home + '; rm -f "$UAK_T_ONCE"', "error /home/%s/a" % U)], path)
    expect(got == ["the last error line is not shown: the kit's cleaner of untrusted text failed (exit 2)"], "a failed cleaning: %r" % got)
    return "%d lines, a failed cleaning" % len(rows)


TESTS = [token_root_has_no_absolute_path, gate_log_note_is_relative, claims_hold_no_user_folder,
         gate_quoted_line_names_no_folder_of_this_machine]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results, tmp = [], tempfile.mkdtemp(prefix="uak-no-paths-")
    home = Path(tmp) / "home" / USER
    home.mkdir(parents=True)
    runner = Runner(args.package.resolve(), home, resolve_binary("bash"), resolve_binary("git"))
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        started = time.monotonic()
        try:
            note = test(runner)
            results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
        except Exception as exc:  # noqa: BLE001
            results.append((test.__name__, False, str(exc)[:2500]))
    remove_tree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("CLAIMS_NO_LOCAL_PATHS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
