#!/usr/bin/env python3
"""UAK-272: `scripts/kit_hashes.py --check` says in one line that known-files.txt is stale and how to fix it.
  a_stale_list_says_the_fix_in_one_line  the first line names the file, how many hashes are missing and extra, the files
                                         whose hashes are missing (a few, then "and N more"), the command that fixes it, and
                                         that the file is never edited by hand; exit code 1 as before
  a_stale_list_is_an_annotation_in_ci    with GITHUB_ACTIONS set, stdout's first line is a GitHub error annotation
                                         (`::error file=...,title=...::message`, escaped as GitHub's toolkit does); the plain
                                         line follows on stderr; exit code 1
  a_stale_list_escapes_what_a_file_name_can_carry  file names with %, a comma, a colon and a literal %0A::error:: stay one annotation
  a_current_list_is_quiet_as_before      a current file: one line on stdout, nothing on stderr, exit 0, in CI too
Why: the first outside pull request (#170) edited known-files.txt by hand; CI printed a message nobody could act on.
Syntax: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands (error annotation); escaping
as actions/toolkit packages/core/src/command.ts (% \\r \\n in the message; also : and , in a property).
The script runs on a throwaway Git repository. Run: python3 kit/.uak/tests/test_kit_hashes_stale.py [--case NAME] [--script PATH]."""
import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect

REPO = Path(__file__).resolve().parents[3]
LIST = "kit/.uak/settings/known-files.txt"
FIX = "python3 scripts/kit_hashes.py"
SCRIPT = REPO / "scripts" / "kit_hashes.py"


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, timeout=60)


def fixture(tmp, name, files):
    root = Path(tmp) / name
    (root / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, root / "scripts" / "kit_hashes.py")
    (root / "kit/.uak/settings").mkdir(parents=True)
    (root / "kit/.uak/settings/keep.txt").write_text("keep\n")
    for rel, text in files.items():
        (root / "kit" / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / "kit" / rel).write_text(text)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "t")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "x")
    run(root, [])
    return root


def run(root, args, ci=False):
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
    env["GIT_TERMINAL_PROMPT"] = "0"
    if ci:
        env["GITHUB_ACTIONS"] = "true"
    return subprocess.run(["python3", str(root / "scripts" / "kit_hashes.py"), *args], cwd=str(root), env=env,
                          capture_output=True, text=True, timeout=120)


def stale(root, drop_paths, extra):
    """Rewrite the list without the hashes of drop_paths' files and with `extra` made-up hashes."""
    f = root / LIST
    keep = f.read_text().splitlines()
    for rel in drop_paths:
        sha = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD:kit/" + rel], capture_output=True, text=True,
                             check=True).stdout.strip()
        keep = [ln for ln in keep if ln != sha]
    keep += ["%040x" % (0xabc0 + i) for i in range(extra)]
    f.write_text("\n".join(keep) + "\n")


FILES = {"a.txt": "alpha\n", "b/b.txt": "bravo\n", "c.txt": "charlie\n", "d.txt": "delta\n", "e.txt": "echo\n",
         "f.txt": "foxtrot\n"}


def a_stale_list_says_the_fix_in_one_line(tmp):
    root = fixture(tmp, "one", FILES)
    stale(root, ["b/b.txt"], 2)
    r = run(root, ["--check"])
    expect(r.returncode == 1, "exit code is 1 as before, got %d" % r.returncode)
    first = r.stderr.splitlines()[0]
    expect(len(r.stderr.strip().splitlines()) == 1, "one line, got %r" % r.stderr)
    expect(r.stdout == "", "nothing on stdout, got %r" % r.stdout)
    for want in (LIST, "stale", "1 missing", "2 extra", "kit/b/b.txt", FIX, "commit", "never edit it by hand"):
        expect(want in first, "the line says %r: %r" % (want, first))
    expect("::error" not in r.stderr, "no annotation outside GitHub Actions")
    expect(" more" not in first, "no and-N-more for one file: %r" % first)
    # many files: a few, then "and N more"
    run(root, [])
    stale(root, ["a.txt", "b/b.txt", "c.txt", "d.txt", "e.txt", "f.txt"], 0)
    first = run(root, ["--check"]).stderr.splitlines()[0]
    expect("0 extra" in first, "counts: %r" % first)
    expect("and 3 more" in first, "names three files then 'and 3 more' (six files): %r" % first)
    expect(first.split("(of ")[1].split(")")[0].count("kit/") == 3, "three names only: %r" % first)
    # no file at all: everything is missing
    run(root, [])  # how many hashes a current list holds: it depends on the platform (CRLF checkouts add a second version)
    count = len([ln for ln in (root / LIST).read_text().splitlines() if not ln.startswith("#")])
    (root / LIST).unlink()
    r = run(root, ["--check"])
    expect(r.returncode == 1 and ("%d missing" % count) in r.stderr, "a missing list is stale too: %r" % r.stderr)
    return "message, counts, names, and-N-more, missing file"


def a_stale_list_is_an_annotation_in_ci(tmp):
    root = fixture(tmp, "ci", FILES)
    stale(root, ["b/b.txt"], 1)
    r = run(root, ["--check"], ci=True)
    expect(r.returncode == 1, "exit code is 1, got %d" % r.returncode)
    lines = r.stdout.splitlines()
    expect(len(lines) == 1, "stdout is the annotation only: %r" % r.stdout)
    head, _, message = lines[0].partition("::error ")[2].partition("::")
    expect(lines[0].startswith("::error file=" + LIST + ",title="),
           "annotation starts '::error file=%s,title=': %r" % (LIST, lines[0]))
    props = dict(p.split("=", 1) for p in head.split(","))
    expect(set(props) == {"file", "title"} and props["file"] == LIST and props["title"], "properties: %r" % head)
    expect(":" not in props["title"], "title is escaped (no raw colon): %r" % props["title"])
    for want in (FIX, "1 missing", "1 extra", "kit/b/b.txt", "stale"):
        expect(want in message, "the annotation says %r: %r" % (want, message))
    expect("\n" not in message and "\r" not in message, "one line")
    expect(r.stderr.splitlines() and FIX in r.stderr.splitlines()[0], "the plain line follows on stderr: %r" % r.stderr)
    return "annotation %d chars" % len(lines[0])


def a_stale_list_escapes_what_a_file_name_can_carry(tmp):
    """File names with % , : and a literal '%0A::error::' must not forge a second annotation or lose a character."""
    names = {"a%0A::error::b.txt": "a%250A::error::b.txt", "co:lon,x.txt": "co:lon,x.txt", "p%25c.txt": "p%2525c.txt"}
    if os.name == "nt":  # Windows cannot hold a colon in a file name
        names = {"a%0A,error,b.txt": "a%250A,error,b.txt", "co,x.txt": "co,x.txt", "p%25c.txt": "p%2525c.txt"}
    root = fixture(tmp, "esc", dict(FILES, **{n: n + "\n" for n in names}))
    stale(root, list(names), 0)
    r = run(root, ["--check"], ci=True)
    expect(r.returncode == 1, "exit code is 1, got %d" % r.returncode)
    lines = r.stdout.splitlines()
    expect(len(lines) == 1 and lines[0].startswith("::error "), "stdout is exactly one '::error ' line: %r" % r.stdout)
    expect("%0A" not in lines[0].partition("::error ")[2].partition("::")[2].replace("%250A", ""),
           "no raw %%0A made from a file name: %r" % lines[0])
    expect(lines[0].count("::") == 2 + sum(w.count("::") for w in names.values()), "no second '::' made by a name: %r" % lines[0])
    for want in names.values():
        expect(want in lines[0], "the name is escaped as %r: %r" % (want, lines[0]))
    expect(lines[0].startswith("::error file=%s,title=known-files.txt is stale::" % LIST), "properties: %r" % lines[0])
    return "names with %, comma, colon and %0A::error::"


def a_current_list_is_quiet_as_before(tmp):
    root = fixture(tmp, "ok", FILES)
    for ci in (False, True):
        r = run(root, ["--check"], ci=ci)
        expect(r.returncode == 0, "exit 0, got %d: %r" % (r.returncode, r.stderr))
        expect(r.stderr == "", "nothing on stderr: %r" % r.stderr)
        expect(r.stdout.startswith("kit_hashes: ") and r.stdout.endswith("known versions, up to date\n")
               and len(r.stdout.splitlines()) == 1, "today's line: %r" % r.stdout)
        expect("::" not in r.stdout, "no annotation for a current list")
    return "quiet, plain and in CI"


TESTS = [a_stale_list_says_the_fix_in_one_line, a_stale_list_is_an_annotation_in_ci,
         a_stale_list_escapes_what_a_file_name_can_carry, a_current_list_is_quiet_as_before]


def main():
    global SCRIPT
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path)  # accepted for the kit's runners; the script is not part of kit/
    parser.add_argument("--script", type=Path, default=SCRIPT)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    SCRIPT = args.script.resolve()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-khs-") as tmp:
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(tmp)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2000]))
    print("KIT_HASHES_STALE_RESULT %s" % ("FAIL" if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
