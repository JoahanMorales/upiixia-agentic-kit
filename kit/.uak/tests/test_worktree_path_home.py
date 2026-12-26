#!/usr/bin/env python3
"""UAK-458: every reader of a task's `Worktree:` takes `~/REST` as well as an absolute path.
Why (seen 2026-12-16): the record holds an absolute path, so a public project shows each person's home folder on claims. No
kit may write the short form while another reads `~/REST` as it is. On such a record the kit before this change ran
`uak red` in the main checkout and said nothing, accepted a second claim of the same worktree and refused `done` from the
main checkout (2026-12-25). So the readers learn it first, and nothing writes it in this release.
Real Git, a local bare remote, a home folder above the fixture's worktrees; the short form is written straight on claims."""
import argparse
import os
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

WINDOWS = os.name == "nt"
STATE = {}
PR = "https://example.invalid/pull/1"

# The three readers of a field, for one stored value: each prints its answer between [ and ].
READ = r'''set -u
UAK_BIN=$1 TX=$2 BACKLOG= UAK_S_TX= LEASE=1 AGENT=
. "$UAK_BIN/lib/core.sh" || exit 9
for key in Worktree Next; do
  printf '%s field [%s]\n' "$key" "$(field "$TX/tasks/HACK-001.md" "$key")"
  fv "$TX/tasks/HACK-001.md" "$key"; printf '%s fv [%s]\n' "$key" "$FV"
  sv tasks HACK-001 "$key"; printf '%s sv [%s]\n' "$key" "$SV"
done
'''


def shell_path(r, path):
    """The physical path as this bash says it (/c/... on Git Bash)."""
    return r.run([r.bash, "-c", 'cd "$1" && pwd -P', "p", path.as_posix()]).stdout.rstrip("\n")


def read(r, name, value, home, crlf=False):
    """What field, fv and sv answer for a record whose Worktree and Next both hold VALUE. HOME None: not set at all."""
    tx = r.scratch / ("tx-" + name)
    (tx / "tasks").mkdir(parents=True, exist_ok=True)
    end = "\r\n" if crlf else "\n"
    text = end.join(["# HACK-001", "ID: HACK-001", "Worktree: " + value, "Next: " + value, ""])
    (tx / "tasks" / "HACK-001.md").write_bytes(text.encode("utf-8"))
    args = [r.bash, "-c", ("unset HOME\n" if home is None else "HOME=$3\n") + READ, "read",
            (r.package / ".uak/bin").as_posix(), tx.as_posix(), home or ""]
    lines = r.run(args, cwd=tx).stdout.splitlines()
    return {line.split(" [", 1)[0]: line.split(" [", 1)[1][:-1] for line in lines if " [" in line}


def reads_as(r, name, value, home, wanted, crlf=False):
    got = read(r, name, value, home, crlf)
    expect(got == {**{"Worktree " + k: wanted for k in ("field", "fv", "sv")},
                   **{"Next " + k: value for k in ("field", "fv", "sv")}},
           "%s: %r with HOME=%r must read as %r, and Next as written: %r" % (name, value, home, wanted, got))


def write_home_form(r, f, home):
    """The records on claims with their paths under HOME as ~/REST, as a later kit writes them."""
    work = f.base / "edit-claims"
    r.g(f.base, "clone", "-q", "--branch", "claims", f.remote, work)
    r.g(work, "config", "user.name", "Fixture")
    r.g(work, "config", "user.email", "fixture@example.invalid")
    changed = 0
    for path in sorted(work.glob("tasks/*.md")) + sorted(work.glob("claims/*.md")):
        text = path.read_bytes().decode("utf-8")
        new = text.replace("Worktree: " + home + "/", "Worktree: ~/")
        changed += new != text
        path.write_bytes(new.encode("utf-8"))
    expect(changed == 4, "two tasks and two claims get the short form: %d" % changed)
    r.g(work, "commit", "-qam", "Paths from the home folder")
    r.g(work, "push", "-q", "origin", "claims")


def line_of(text, prefix):
    return next((line for line in text.splitlines() if line.startswith(prefix)), "")


def commit(r, tree, name, text):
    (tree / "src").mkdir(exist_ok=True)
    (tree / "src" / name).write_text(text, encoding="utf-8")
    r.g(tree, "add", "src/" + name)
    r.g(tree, "commit", "-q", "-m", "HACK: " + text.strip())


def flow(r, name, short):
    """One task's life with the records in one form; what each command did, with the fixture's own folder as <home>."""
    f = r.fixture(name, count=2)
    home, tree, main = shell_path(r, f.base), f.worktrees[0], f.clones[0]
    seen = {}

    def say(text):
        return text.replace(home, "<home>").replace(f.base.as_posix(), "<home>").replace(str(f.base), "<home>")

    def uak(cwd, *args, tool="uak", agent="agent-1", now="1000100"):
        env = {"HOME": home, "UAK_AGENT": agent, "UAK_NOW": now, "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_CACHE": "off"}
        return r.run([r.bash, ".uak/bin/" + tool, *args], cwd=cwd, env=env, allowed=None)

    f.claim(0, "HACK-001")
    f.claim(1, "HACK-002")
    (tree / ".uak-env").write_text("UAK_AGENT=agent-1\nUAK_TASK=HACK-001\n", encoding="utf-8")
    if short:
        write_home_form(r, f, home)
    commit(r, tree, "one.txt", "one\n")

    seen["status"] = say(line_of(uak(main, "status", "--task", "HACK-001").stdout, "Worktree: "))
    seen["next"] = say(line_of(uak(main, "next").stdout, "Worktree: "))
    seen["brief"] = say(line_of(uak(main, "HACK-001", tool="brief").stdout, "Worktree: "))
    red = uak(main, "HACK-001", "--", "git", "symbolic-ref", "--short", "HEAD", tool="red")
    logs = list((main / ".git").glob("**/uak-red/HACK-001.log"))
    seen["red"] = [p.read_text(encoding="utf-8").strip() for p in logs] or red.stdout + red.stderr
    uak(main, "heartbeat", "HACK-001")
    seen["heartbeat"] = line_of(f.show("tasks/HACK-001.md"), "Progress: ").split(" · ")[0]

    r.g(tree, "checkout", "-q", "-b", "other", "main")
    second = uak(main, "claim", "HACK-003", "--branch", "other", "--worktree", tree.as_posix(), agent="agent-9")
    seen["second claim"] = (second.returncode, say(line_of(second.stdout + second.stderr, "CONFLICT")))
    r.g(tree, "checkout", "-q", f.branches[0])

    # The worktree of agent-2, never pushed, was merged by hand: the digest knows its tip only from the worktree here.
    commit(r, f.worktrees[1], "two.txt", "two\n")
    r.g(f.seed, "fetch", "-q", f.clones[1], f.branches[1])
    r.g(f.seed, "merge", "-q", "--no-ff", "-m", "By hand", "FETCH_HEAD")
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(f.clones[1], "fetch", "-q", "origin")
    digest = uak(f.clones[1], "digest", "--full", agent="agent-2").stdout
    seen["digest"] = [line.split(" is already on ")[0].split(": its tip")[0] for line in digest.splitlines()
                      if "HACK-002" in line and ": its tip " in line]

    handed = uak(main, "handover", "HACK-001", "--to", "agent-5")
    seen["handover"] = (handed.returncode, (tree / ".uak-env").read_text(encoding="utf-8").splitlines()[0])
    r.g(tree, "push", "-q", "origin", f.branches[0])
    for where, cwd in (("main", main), ("worktree", tree)):
        done = uak(cwd, "done", "HACK-001", "--pr", PR, "--evidence", "ran", "--note", "n", agent="agent-5")
        record = f.show("tasks/HACK-001.md")
        tip = r.g(tree, "rev-parse", "HEAD").stdout.strip()
        seen["done from the " + where] = (done.returncode, "State: REVIEW" in record, "Task-Tip: " + tip in record,
                                          "" if done.returncode == 0 else say(done.stdout + done.stderr))
        commit(r, tree, "one.txt", "after done from " + where + "\n")
        if where == "main":
            r.g(tree, "push", "-q", "origin", f.branches[0])
    # A commit that was not pushed: the review reads it in the worktree and stops.
    tip = line_of(f.show("tasks/HACK-001.md"), "Task-Tip: ")[10:]
    review = uak(f.worktrees[1], "review", "HACK-001", "--sha", tip, "--verdict", "approve", "--note", "ran it", agent="agent-2")
    seen["review"] = (review.returncode != 0, "Local and remote HEAD differ" in review.stdout + review.stderr)
    return f, seen


def absolute_flow(r):
    """The life with absolute paths, run once: two cases read it."""
    if "flow" not in STATE:
        STATE["flow"] = flow(r, "wph-absolute", False)
    return STATE["flow"]


def every_reader_takes_a_home_path(r):
    whole, short = absolute_flow(r)[1], flow(r, "wph-home", True)[1]
    wanted = {"status": "Worktree: <home>/worktree-1", "next": "Worktree: <home>/worktree-1",
              "red": ["task/agent-1"], "heartbeat": "Progress: 1 commit(s) since the claim",
              "handover": (0, "UAK_AGENT=agent-5"), "done from the main": (0, True, True, ""),
              "done from the worktree": (0, True, True, ""), "review": (True, True)}
    for name, value in wanted.items():
        expect(whole[name] == value, "the absolute path, %s: %r" % (name, whole[name]))
    expect("(on this machine)" in whole["brief"] and "worktree-1" in whole["brief"], "brief: %r" % whole["brief"])
    expect(whole["second claim"][0] == 3 and "already claimed by HACK-001" in whole["second claim"][1],
           "a second claim is refused: %r" % (whole["second claim"],))
    # On Windows git lists C:/... and a record says /c/...: the digest matches no worktree there, in either form.
    expect(len(whole["digest"]) == (0 if WINDOWS else 1), "the digest lists HACK-002 from its worktree: %r" % whole["digest"])
    wrong = ["%s: %r, with the absolute path %r" % (k, short[k], whole[k]) for k in whole if short[k] != whole[k]]
    expect(not wrong, "with ~/REST: " + " | ".join(wrong))
    return "%d answers alike" % len(whole)


def another_persons_folder_stays_as_written(r):
    home = r.scratch / "José Pérez home"
    (home / "app wt" / "año 1").mkdir(parents=True)
    (home / "file").write_text("x", encoding="utf-8")
    here = shell_path(r, home)
    # The folder is here: blanks and accents in both parts.
    reads_as(r, "here", "~/app wt/año 1", here, here + "/app wt/año 1")
    reads_as(r, "here-crlf", "~/app wt/año 1", here, here + "/app wt/año 1", crlf=True)
    # It is not, or it is no folder: as written, never a path of this machine.
    reads_as(r, "absent", "~/app wt/año 2", here, "~/app wt/año 2")
    reads_as(r, "file", "~/file", here, "~/file")
    reads_as(r, "alone", "~/", here, "~/")
    # No home to speak of: /tmp and the folder tasks beside us exist, and neither is taken for one under a home.
    reads_as(r, "unset", "~/tmp", None, "~/tmp")
    reads_as(r, "empty", "~/tmp", "", "~/tmp")
    reads_as(r, "root", "~/tmp", "/", "~/tmp")
    reads_as(r, "relative", "~/tasks", ".", "~/tasks")
    if not WINDOWS:  # a link needs a privilege there
        link = r.scratch / "linked home"
        link.symlink_to(home, target_is_directory=True)
        # A claim records the physical path, so the comparison needs that one and not the link's.
        reads_as(r, "link", "~/app wt/año 1", link.as_posix(), here + "/app wt/año 1")
    # What a person sees of a teammate's task.
    f = r.fixture("wph-other", count=2)
    f.claim(0, "HACK-001")
    f.claim(1, "HACK-002")
    write_home_form(r, f, shell_path(r, f.base))
    out = f.hack(1, "status", "--task", "HACK-001").stdout
    expect("Worktree: ~/worktree-1" in out.splitlines(), "status shows it as written: " + out)
    return "as written"


def absolute_records_are_unchanged(r):
    home = r.scratch / "plain-home"
    (home / "wt").mkdir(parents=True)
    (home / "~" / "wt").mkdir(parents=True)
    here = shell_path(r, home)
    values = [here + "/wt", "/nowhere/of anyone/wt", "/nowhere/~/wt", "C:/Users/x/wt", "C:\\Users\\x\\wt", "/c/Users/x/wt",
              "-", "~", "~wt", "~x/wt", " ~/wt", "$HOME/wt", "wt"]
    for i, value in enumerate(values):
        reads_as(r, "same-%d" % i, value, here, value)
    reads_as(r, "same-crlf", here + "/wt", here, here + "/wt", crlf=True)
    empty = read(r, "same-empty", "", here)
    expect(set(empty.values()) == {""}, "an empty value stays empty: %r" % empty)
    return "%d values" % (len(values) + 2)


def nothing_writes_the_new_form(r):
    f, _ = absolute_flow(r)
    env = {"HOME": shell_path(r, f.base), "UAK_AGENT": "agent-7", "UAK_NOW": "1000200", "UAK_REMOTE": "origin", "UAK_HUMAN": ""}
    made = r.run([r.bash, ".uak/bin/wt", "new", "HACK-004", "--agent", "agent-7"], cwd=f.clones[0], env=env, allowed=None)
    expect(made.returncode == 0, "wt new: " + made.stdout + made.stderr)
    for path in ("tasks/HACK-001.md", "claims/HACK-001.md", "tasks/HACK-004.md", "claims/HACK-004.md"):
        value = line_of(f.show(path), "Worktree: ")
        expect(value.startswith("Worktree: " + env["HOME"] + "/"), path + " holds an absolute path: " + value)
    found = r.g(f.remote, "grep", "-n", "-F", "~/", "claims", "--", "tasks", "claims", "inbox", allowed=(0, 1)).stdout
    expect(found == "", "no record or message holds ~/: " + found)
    # Why it waits is written where a rule's reason is looked for.
    row = [line for line in (r.package / ".uak/docs/WHY.md").read_text(encoding="utf-8").splitlines() if line.startswith("| UAK-458")]
    expect(len(row) == 1 and "~/" in row[0] and "older kit" in row[0], "WHY.md has its row: %r" % row)
    return "absolute only"


TESTS = [every_reader_takes_a_home_path, another_persons_folder_stays_as_written, absolute_records_are_unchanged,
         nothing_writes_the_new_form]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[t.__name__ for t in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-home-path-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("WORKTREE_PATH_HOME_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
