#!/usr/bin/env python3
"""UAK-451: `critic_covers_tip` counted every file between the critic's commit and the tip, so a merge of the base that
brought another task's screen made `done` refuse "critic.txt is about another commit" (20 times in one project). A file
counts when the branch changed it; what the base brought does not. The two named tests run `done`; the table calls the
function on throwaway repositories, one row per way of getting a false "still valid". Real git, local repos only."""
import argparse
import os
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_v57 import set_project

PROJECT = ("Backlog-Approved: yes\nAutonomy: yes\nAuto-Merge: yes\nReview-Mode: claims\nEvents-Per-Session: 100\n"
           "Checkpoint-Percent: 60\nUI-Paths: src/\n")


def write(wt, rel, text):
    (wt / rel).parent.mkdir(parents=True, exist_ok=True)
    (wt / rel).write_text(text, encoding="utf-8")


def commit(r, wt, rel, text, msg):
    write(wt, rel, text)
    r.g(wt, "add", "-A", "--", rel)
    r.g(wt, "commit", "-q", "-m", msg)


def merged_task(r, name):
    """A task with a critique at A, then a merge of a base that added a UI file."""
    f = r.fixture(name, count=1)
    set_project(f, PROJECT)
    f.claim(0, "HACK-001")
    wt = f.worktrees[0]
    commit(r, wt, "src/one.txt", "ui\n", "ui")
    sha = r.g(wt, "rev-parse", "--short=7", "HEAD").stdout.strip()
    shots = wt / ".uak-shots/HACK-001"
    shots.mkdir(parents=True)
    (shots / "critic.txt").write_text("VERDICT: SHIP %s\n" % sha, encoding="utf-8")
    for png in ("1280.png", "390.png"):
        (shots / png).write_bytes(b"\x89PNG fake")
    commit(r, f.seed, "src/landed.txt", "another task's screen\n", "another task lands")
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(wt, "fetch", "-q", "origin", "main")
    r.g(wt, "merge", "-q", "--no-edit", "origin/main")
    r.g(wt, "push", "-q", "origin", f.branches[0])
    return f


def done(f):
    return f.hack(0, "done", "HACK-001", "--pr", "https://example.test/pull/1", "--evidence", "ok", now=1000010, allowed=None)


def a_base_merge_keeps_the_critique(r):
    f = merged_task(r, "bm-keep")
    out = done(f)
    text = out.stdout + out.stderr
    expect(out.returncode == 0 and "REVIEW" in out.stdout, "the critique holds across a base merge: rc %d %s" % (out.returncode, text[-500:]))
    return "kept"


def an_own_ui_change_still_invalidates_it(r):
    f = merged_task(r, "bm-own")
    commit(r, f.worktrees[0], "src/one.txt", "ui, changed after the critique\n", "own UI change")
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    out = done(f)
    text = out.stdout + out.stderr
    expect(out.returncode == 3 and "about another commit" in text, "an own UI change keeps the refusal: rc %d %s" % (out.returncode, text[-500:]))
    return "refused"


# The function alone: main holds two screens and a note; the task changed src/own.txt and was criticised there (A).
LINES = "top\n2\n3\n4\n5\n6\n7\n8\nbottom\n"
SCRIPT = r'''
. "$1/backlog.sh"; . "$1/done.sh"
BASE=main TXROOT=$2
# The filter of the base's files fails (a broken awk): the answer must not be "still valid".
if [ -n "${5:-}" ]; then awk() { case "$*" in *'f == 1'*) return 2;; esac; command awk "$@"; }; fi
normalize_paths src/ > "$TXROOT/ui-paths"
if critic_covers_tip "$(git -C "$3" rev-parse HEAD)" "$3" "$4"; then echo VALID; else echo STALE; fi
'''


class Repo:
    def __init__(self, r, name):
        self.r, self.dir = r, r.scratch / name
        self.dir.mkdir()
        self.wt, self.tx = self.dir / "repo", self.dir / "tx"
        self.wt.mkdir()
        self.tx.mkdir()
        self.g("init", "-q")
        for key, value in (("user.name", "t"), ("user.email", "t@example.test"), ("core.autocrlf", "false"),
                           ("core.hooksPath", str(self.dir / "no-hooks"))):
            self.g("config", key, value)
        self.g("symbolic-ref", "HEAD", "refs/heads/main")
        for rel, text in (("src/own.txt", LINES), ("src/other.txt", LINES), ("src/botón.txt", "b\n"), ("notes.txt", "n\n")):
            write(self.wt, rel, text)
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "base")
        self.g("update-ref", "refs/remotes/origin/main", "HEAD")
        self.g("checkout", "-q", "-b", "task")
        self.commit("src/own.txt", LINES.replace("top", "task top"), "task UI")
        self.critic = self.dir / "critic.txt"
        self.critic.write_text("VERDICT: SHIP %s\n" % self.g("rev-parse", "--short=7", "HEAD").strip(), encoding="utf-8")

    def g(self, *args, allowed=(0,)):
        return self.r.g(self.wt, *args, allowed=allowed).stdout

    def commit(self, rel, text, msg):
        commit(self.r, self.wt, rel, text, msg)

    def land(self, changes, branch="main"):
        """Commits on the base (another task landing), then back on the task branch."""
        self.g("checkout", "-q", branch)
        for rel, text in changes:
            if text is None:
                self.g("rm", "-q", rel)
                self.g("commit", "-q", "-m", "delete " + rel)
            else:
                self.commit(rel, text, "land " + rel)
        if branch == "main":
            self.g("update-ref", "refs/remotes/origin/main", "HEAD")
        self.g("checkout", "-q", "task")

    def merge(self, edits=(), ref="origin/main"):
        """Merge ref into the task; `edits` are hand changes written into the merge commit itself."""
        self.g("merge", "-q", "--no-ff", "--no-commit", ref, allowed=(0, 1))
        for rel, text in edits:
            write(self.wt, rel, text)
            self.g("add", "--", rel)
        self.g("commit", "-q", "--no-edit")

    def verdict(self, broken=""):
        lib = (self.r.package / ".uak/bin/lib").as_posix()
        return self.r.run([self.r.bash, "-c", SCRIPT, "x", lib, self.tx.as_posix(), self.wt.as_posix(),
                           self.critic.as_posix(), broken], cwd=self.wt).stdout.strip()


LANDED = LINES.replace("top", "landed top")


def plain_merge(x):
    x.land([("src/other.txt", LANDED), ("src/new.txt", "new\n")])
    x.merge()


def base_moves_on_after_the_merge(x):
    plain_merge(x)
    x.land([("src/other.txt", LINES.replace("top", "landed again"))])


def base_deletes_a_screen(x):
    x.land([("src/other.txt", None)])
    x.merge()


def only_notes_after(x):
    plain_merge(x)
    x.commit("notes.txt", "more\n", "a note")


def own_change(x):
    x.commit("src/own.txt", "again\n", "own UI change")


def own_change_then_merge(x):
    own_change(x)
    plain_merge(x)


def merge_then_own_change(x):
    plain_merge(x)
    own_change(x)


def merge_that_edits_the_task_screen(x):
    x.land([("src/other.txt", LANDED)])
    x.merge([("src/own.txt", "slipped into the merge\n")])


def merge_that_edits_a_landed_screen(x):
    x.land([("src/other.txt", LANDED)])
    x.merge([("src/other.txt", "slipped into the merge\n")])


def merge_that_keeps_the_screen_the_critic_saw(x):
    # The tip holds the file byte for byte as at A: the critique still describes it (dropping what landed is review's).
    x.land([("src/other.txt", LANDED)])
    x.merge([("src/other.txt", LINES)])


def merge_resolved_by_dropping_the_task_change(x):
    landed = LINES.replace("top", "landed top")
    x.land([("src/own.txt", landed)])
    x.merge([("src/own.txt", landed)])


def revert_to_the_base_after_the_critique(x):
    plain_merge(x)
    x.commit("src/own.txt", LINES, "drop the task's change")


def base_changes_the_task_screen_too(x):
    x.land([("src/own.txt", LINES.replace("bottom", "landed bottom"))])
    x.merge()


def rebase_onto_the_base(x):
    x.land([("src/other.txt", LANDED)])
    x.g("rebase", "-q", "origin/main")


def merge_of_another_branch(x):
    x.g("branch", "side", "main")
    x.land([("src/other.txt", LANDED)], branch="side")
    x.merge(ref="side")


def own_change_of_a_screen_with_an_accent(x):
    x.commit("src/botón.txt", "changed\n", "own UI change")


def a_note_with_an_accent_after(x):
    x.commit("notas/año.txt", "nota\n", "a note outside the UI paths")


def own_screen_moved_out_of_the_ui_paths(x):
    x.g("mv", "src/own.txt", "own.txt")
    x.g("commit", "-q", "-m", "move")


def no_remote_base(x):
    plain_merge(x)
    x.g("update-ref", "-d", "refs/remotes/origin/main")


def a_base_file_taken_without_a_merge(x):
    x.land([("src/other.txt", LANDED)])
    x.commit("src/other.txt", LANDED, "the same content as the base's")


def own_change_of_a_screen_git_quotes(x):
    # Git prints this name between quotes even with core.quotePath=false. Windows cannot hold a tab in a name.
    x.commit("src/a\tb.txt", "changed\n", "own UI change")


ROWS = [(plain_merge, "VALID"), (a_base_file_taken_without_a_merge, "VALID"), (base_moves_on_after_the_merge, "VALID"), (base_deletes_a_screen, "VALID"),
        (only_notes_after, "VALID"), (a_note_with_an_accent_after, "VALID"), (own_change, "STALE"), (own_change_then_merge, "STALE"),
        (merge_then_own_change, "STALE"), (merge_that_edits_the_task_screen, "STALE"),
        (merge_that_edits_a_landed_screen, "STALE"), (merge_that_keeps_the_screen_the_critic_saw, "VALID"),
        (merge_resolved_by_dropping_the_task_change, "STALE"), (revert_to_the_base_after_the_critique, "STALE"),
        (base_changes_the_task_screen_too, "STALE"), (rebase_onto_the_base, "STALE"),
        (merge_of_another_branch, "STALE"), (own_change_of_a_screen_with_an_accent, "STALE"),
        (own_screen_moved_out_of_the_ui_paths, "STALE"), (no_remote_base, "STALE")]


def only_the_branch_changes_count(r):
    rows = ROWS + ([] if os.name == "nt" else [(own_change_of_a_screen_git_quotes, "STALE")])
    wrong = []
    for row, want in rows:
        x = Repo(r, "row-" + row.__name__)
        row(x)
        got = x.verdict()
        if got != want:
            wrong.append("%s: %s, want %s" % (row.__name__, got or "(nothing)", want))
    x = Repo(r, "row-broken-filter")
    plain_merge(x)
    got = x.verdict(broken="1")
    if got != "STALE":
        wrong.append("a failing filter: %s, want STALE" % (got or "(nothing)"))
    expect(not wrong, "; ".join(wrong))
    return "%d rows" % (len(rows) + 1)


TESTS = [a_base_merge_keeps_the_critique, an_own_ui_change_still_invalidates_it, only_the_branch_changes_count]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-critic-merge-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("CRITIC_MERGE_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
