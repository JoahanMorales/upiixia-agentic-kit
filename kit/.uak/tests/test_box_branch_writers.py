#!/usr/bin/env python3
"""UAK-443: the black box, the ledger rows and the token rows are published to the branch `claims-box`, so they never move
the `claims` branch that every claim, hand-in and verdict has to win. In the largest project 159 of 1,309 claims commits
were these (2026-12-16).

  the_black_box_goes_to_claims_box    lines and ledger rows of two machines, one file each; a second flush of the day keeps the
                                      first one's lines; with the box off nothing is pushed to any branch
  token_rows_go_to_claims_box         one file per machine, replaced by the next publish; a refused push names the branch
  claims_gains_no_commit              not one commit on claims, and what an older kit left there stays byte for byte
  a_missing_box_branch_is_created     an orphan with only these files; a push that fails while the branch is still missing is
                                      tried again with no line lost or doubled; two machines at once lose no row

Real Git, a local bare remote, two clones that are two machines (a stand-in for `hostname`). Standard library only.
Run: python3 kit/.uak/tests/test_box_branch_writers.py [--case NAME]."""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Runner, expect, resolve_binary  # noqa: E402
from test_tokens_coverage import enc, remove_tree, transcript  # noqa: E402

BOX = "claims-box"
# The stand-in `hostname` goes first on PATH inside bash: Git for Windows' bash.exe puts its own folders (and its
# hostname.exe) ahead of the PATH it is given (as test_identity_one_machine does).
AS_MACHINE = 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; shift; exec "$@"'


class World:
    """Clone 0 is machine one and clone 1 is machine two; claims exists (one task claimed)."""

    def __init__(self, r, name, claim=True):
        self.r, self.f = r, r.fixture(name, count=2)
        self.shims, self.cfgs = [], []
        for i in (0, 1):
            shim = self.f.base / ("host-%d" % i)
            shim.mkdir()
            (shim / "hostname").write_bytes(("#!/bin/sh\necho machine-%d-%s\n" % (i, name)).encode())
            (shim / "hostname").chmod(0o755)
            self.shims.append(shim)
            self.cfgs.append(self.f.base / ("claude-%d" % i))
        if claim:
            self.f.claim(0, "HACK-001")
        self.ids = [r.run(self.on(i, "-c", "hostname | cksum | awk '{print $1 % 100000}'"), env=self.env(i)).stdout.strip() for i in (0, 1)]
        expect(self.ids[0] != self.ids[1], "two machines: %s" % self.ids)

    def on(self, i, *args):
        """The command line of `bash ARGS` on machine i."""
        return [self.r.bash, "-c", AS_MACHINE, "_", self.shims[i].as_posix(), "bash", *args]

    def env(self, i, **extra):
        e = {"UAK_AGENT": "agent-%d" % (i + 1), "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_BLACKBOX": "", "UAK_NOW": "1000000",
             "CLAUDE_CONFIG_DIR": str(self.cfgs[i]), "CODEX_HOME": str(self.f.base / "nocodex")}
        e.update(extra)
        return e

    def bb(self, i, *args, **extra):
        return self.r.run(self.on(i, ".uak/bin/bb", *args), cwd=self.f.clones[i], env=self.env(i, **extra), allowed=None)

    def tokens(self, i, reads, *args, **extra):
        transcript(self.cfgs[i], enc(Path(self.f.clones[i]).resolve()), "m%d" % reads, reads)
        return self.r.run(self.on(i, ".uak/bin/tokens", "--publish", *args), cwd=self.f.clones[i], env=self.env(i, **extra), allowed=None)

    def refs(self):
        return self.r.g(self.f.remote, "for-each-ref", "--format=%(refname) %(objectname)").stdout

    def files(self, branch=BOX):
        out = self.r.g(self.f.remote, "ls-tree", "-r", "--name-only", branch, allowed=None)
        return {n: self.r.g(self.f.remote, "show", "%s:%s" % (branch, n)).stdout for n in (out.stdout.split() if out.returncode == 0 else [])}

    def one(self, folder, i):
        """The text of the one file of machine i under folder on claims-box."""
        got = [(n, t) for n, t in self.files().items() if n.startswith(folder + "/") and n.rsplit(".", 1)[0].endswith(self.ids[i])]
        expect(len(got) == 1, "one %s file of machine %d on %s: %s" % (folder, i, BOX, sorted(self.files())))
        return got[0][1]

    def hook(self, text):
        path = Path(self.f.remote) / "hooks" / "pre-receive"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(("#!/bin/sh\n" + text).encode())
        path.chmod(0o755)


def both(out):
    return "rc %d: %s%s" % (out.returncode, out.stdout[-1200:], out.stderr[-1200:])


def the_black_box_goes_to_claims_box(r):
    w = World(r, "bw-box")
    for i in (0, 1):
        out = w.bb(i, "add", "friction", "first line of machine %d" % i)
        expect(out.returncode == 0 and "BB: recorded" in out.stdout, both(out))
        expect("first line of machine %d" % i in w.one("blackbox", i), "machine %d is on %s" % (i, BOX))
    w.bb(0, "add", "idea", "second line of machine 0")
    text = w.one("blackbox", 0)
    expect(text.count("first line of machine 0") == 1 and text.count("second line of machine 0") == 1, "the day's file keeps every line once: " + text)
    common = Path(w.f.clones[0]) / ".git"
    (common / "uak-ledger.pending").write_bytes(b"1000000\tstatus\t-\t0\t-\t5\tagent-1\ttest\n")
    expect(w.bb(0, "flush").returncode == 0, "flush")
    expect("1000000\tstatus\t" in w.one("metrics", 0), "the ledger rows are there too")
    # Off: nothing goes anywhere, on any branch, and the lines wait.
    (common / "uak-blackbox.pending").write_bytes(b"- a line that waits\n")
    held = w.refs()
    w.bb(0, "flush", UAK_BLACKBOX="off")
    w.bb(0, "add", "idea", "never written", UAK_BLACKBOX="off")
    project = Path(w.f.clones[0]) / ".uak/PROJECT.md"
    kept = project.read_bytes()
    project.write_bytes(kept + b"Blackbox: off\n")
    w.bb(0, "flush")
    project.write_bytes(kept)
    expect(w.refs() == held, "the box is off and a branch moved: %s -> %s" % (held, w.refs()))
    expect((common / "uak-blackbox.pending").read_bytes() == b"- a line that waits\n", "the pending lines are as they were")
    return "two machines, off says nothing"


def token_rows_go_to_claims_box(r):
    w = World(r, "bw-tok")
    for i in (0, 1):
        out = w.tokens(i, 700000 + i)
        expect(out.returncode == 0, both(out))
        expect("| %d |" % (700000 + i) in w.one("tokens", i), "machine %d: %s" % (i, w.one("tokens", i)))
    expect(w.tokens(0, 50000).returncode == 0, "the second publish")
    text = w.one("tokens", 0)
    expect("| 750000 |" in text and "| 700000 |" not in text and text.count("# Tokens") == 1, "the file is replaced: " + text)
    expect("| 700001 |" in w.one("tokens", 1), "the other machine's file is as it was")
    held = w.refs()
    w.hook('while read a b ref; do case "$ref" in refs/heads/claims-box) echo "denied by the test remote" >&2; exit 1;; esac; done\n')
    out = w.tokens(0, 60000)
    expect("TOKENS: could not publish: push to claims-box failed: " in out.stderr and "denied by the test remote" in out.stderr,
           "a refused push is said, naming the branch: " + both(out))
    expect(w.refs() == held, "and nothing went to another branch instead")
    return "replaced, refused by name"


def claims_gains_no_commit(r):
    w = World(r, "bw-none")
    # What an older kit published stays on claims, and one that still writes there is not in the way.
    old = w.f.base / "older-kit"
    r.g(w.f.base, "clone", "-q", "-b", "claims", w.f.remote, old)
    for rel in ("blackbox/2026-12-01-11111.md", "metrics/2026-12-01-11111.tsv", "tokens/11111.md"):
        (old / rel).parent.mkdir(exist_ok=True)
        (old / rel).write_bytes(b"- what an older kit wrote\n")
    r.g(old, "add", "-A")
    r.g(old, "-c", "user.name=o", "-c", "user.email=o@example.invalid", "commit", "-qm", "uak: blackbox +1, metrics +1")
    r.g(old, "push", "-q", "origin", "claims")
    before, files = r.g(w.f.remote, "rev-parse", "claims").stdout, w.files("claims")
    for i in (0, 1):
        w.bb(i, "add", "friction", "a line")
        w.tokens(i, 700000)
    expect(sorted(n.split("/")[0] for n in w.files() if not n.startswith("metrics/")) == ["blackbox", "blackbox", "tokens", "tokens"],
           "both machines are on %s: %s" % (BOX, sorted(w.files())))
    expect(r.g(w.f.remote, "rev-parse", "claims").stdout == before, "claims gained a commit: " + r.g(w.f.remote, "log", "--format=%s", "claims").stdout)
    expect(w.files("claims") == files, "what was published before is still there")
    return "no commit"


def a_missing_box_branch_is_created(r):
    w = World(r, "bw-new")
    expect(BOX not in w.refs(), "it does not exist yet")
    # The first push of each program fails while the branch is still missing (a remote that hiccups), the second lands.
    flaky = ('while read a b ref; do case "$ref" in refs/heads/claims-box) [ -f "$GIT_DIR/%s" ] || { : > "$GIT_DIR/%s"; exit 1; };; esac; done\n')
    w.hook(flaky % ("once-bb", "once-bb"))
    w.bb(0, "add", "friction", "the first line ever")
    expect(w.one("blackbox", 0).count("the first line ever") == 1, "one line, once: " + w.one("blackbox", 0))
    expect(len(r.g(w.f.remote, "rev-list", BOX).stdout.split()) == 1, "an orphan: one commit, no history of another branch")
    expect(all(n.startswith(("blackbox/", "metrics/")) for n in w.files()), "and only its files: %s" % sorted(w.files()))
    r.g(w.f.remote, "update-ref", "-d", "refs/heads/" + BOX)
    w.hook(flaky % ("once-tok", "once-tok"))
    out = w.tokens(0, 700000)
    expect(BOX in w.refs() and "| 700000 |" in w.one("tokens", 0) and "could not publish" not in out.stderr, "the token rows too: " + both(out))
    # Two machines at once, with no branch: both land (one of the two orphans is refused, and goes again on top).
    r.g(w.f.remote, "update-ref", "-d", "refs/heads/" + BOX)
    w.hook("exit 0\n")
    started = [subprocess.Popen(w.on(i, ".uak/bin/bb", "add", "friction", "together %d" % i), cwd=str(w.f.clones[i]),
                                env={**os.environ, **w.env(i)}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for i in (0, 1)]
    for p in started:
        p.communicate(timeout=120)
    for i in (0, 1):
        expect(w.one("blackbox", i).count("together %d" % i) == 1, "machine %d lost or doubled its row" % i)
    return "an orphan, tried again, both at once"


def only_plain_files_are_taken(w):
    """A link on either branch, to a folder or to a file, in the place of a folder or of one entry: `tokens --team` reads no
    row through it, and the folder of the person it points at keeps every file. The review of 6f71761b saw that folder's
    .md files moved into the program's temporary folder and deleted with it."""
    r, remote = w.r, w.f.remote
    own, temp, index = w.f.base / "a person's folder", w.f.base / "temp", w.f.base / "index"
    own.mkdir()
    temp.mkdir()
    row = b"# Tokens\n\n- HACK-001 | claude | m | main | 1 | 900000000 | 0 | 0 | 0 | -\n"
    for name in ("9.md", "2026-01-01-9.md", "notes.md", "keep.txt"):
        (own / name).write_bytes(row)
    env = {"GIT_INDEX_FILE": str(index), "GIT_AUTHOR_NAME": "x", "GIT_AUTHOR_EMAIL": "x@example.invalid",
           "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x@example.invalid"}

    def git(*args):
        return r.run([r.git, *map(str, args)], cwd=remote, env=env).stdout.strip()

    def blob(data):
        path = w.f.base / "blob"
        path.write_bytes(data)
        return git("hash-object", "-w", "--no-filters", path)

    def team():
        return r.run([r.bash, ".uak/bin/tokens", "--team"], cwd=w.f.clones[1], env=w.env(1, TMPDIR=str(temp)), allowed=None)

    def with_entry(branch, mode, oid, name):
        """tokens --team with one more entry on the branch, in the place of what has its name; the branch goes back after."""
        tip = git("rev-parse", branch)
        git("read-tree", tip)
        git("rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", name)
        git("update-index", "--add", "--cacheinfo", "%s,%s,%s" % (mode, oid, name))
        git("update-ref", "refs/heads/" + branch, git("commit-tree", git("write-tree"), "-p", tip, "-m", "an entry"))
        got = team()
        git("update-ref", "refs/heads/" + branch, tip)
        what = "%s %s on %s: " % (mode, name, branch)
        expect({p.name: p.read_bytes() for p in own.iterdir()} == kept, what + "the person's folder lost or changed a file: %s" % sorted(p.name for p in own.iterdir()))
        expect(list(temp.iterdir()) == [], what + "something is left in the temporary folder: %s" % list(temp.iterdir()))
        expect(got.returncode == 0, what + both(got))
        return got, what
    kept = {p.name: p.read_bytes() for p in own.iterdir()}
    plain = team()
    expect("TOKENS total 8.7M" in plain.stdout, both(plain))
    to_folder, to_file = blob(os.fsencode(own)), blob(os.fsencode(own / "9.md"))
    # Without the tokens of claims-box: what an older kit left (111M, 3M, 5M). Without those of claims: 0.7M twice.
    rest = {BOX: "TOKENS total 119.0M", "claims": "TOKENS total 1.4M"}
    for branch in (BOX, "claims"):
        for oid in (to_folder, to_file):
            got, what = with_entry(branch, "120000", oid, "tokens")
            expect(rest[branch] in got.stdout, what + both(got))
            for name in ("blackbox", "tokens/9.md", "blackbox/2026-01-01-9.md"):
                got, what = with_entry(branch, "120000", oid, name)
                expect(got.stdout == plain.stdout, what + "it counts for something: " + both(got))
        # A plain file whose name no machine writes, and a folder with the name of a file.
        for name in ("tokens/-9.md", "tokens/a b.md", "tokens/9.txt", "tokens/9.md/9.md", "blackbox/2026-01-01-9 9.md"):
            got, what = with_entry(branch, "100644", blob(row), name)
            expect(got.stdout == plain.stdout, what + "it counts for something: " + both(got))


def show_and_team_read_both_branches(r):
    w = World(r, "bw-read")
    w.bb(0, "add", "friction", "a new line")
    w.tokens(0, 700000)
    w.tokens(1, 700000)
    # What an older kit left on claims: a black box day, an older copy of machine one's tokens, a machine of its own, and
    # machine two's newer copy (it went back to the older kit).
    work = w.f.base / "claims-edit"
    r.g(w.f.base, "clone", "-q", "--branch", "claims", w.f.remote, work)
    row = "- HACK-001 | claude | m | main | 1 | %d | 0 | 0 | 0 | -\n"
    later = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(time.time() + 86400))
    for name, text in (("blackbox/2026-01-01-7.md", "- 2026-01-01T00:00Z | v7 | h | sprint | manual | friction | c | an old line | -\n"),
                       ("tokens/%s.md" % w.ids[0], "# Tokens · machine %s · updated 2020-01-01T00:00Z · last 7 days\n\n" % w.ids[0] + row % 111000000),
                       ("tokens/%s.md" % w.ids[1], "# Tokens · machine %s · updated %s · last 7 days\n\n" % (w.ids[1], later) + row % 3000000),
                       ("tokens/7.md", "# Tokens · machine 7 · updated 2020-01-01T00:00Z · last 7 days\n\n" + row % 5000000)):
        (work / name).parent.mkdir(exist_ok=True)
        (work / name).write_bytes(text.encode())
    r.g(work, "add", "-A")
    r.g(work, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-q", "-m", "an older kit")
    r.g(work, "push", "-q", "origin", "claims")
    shown = w.bb(1, "show")
    expect("a new line" in shown.stdout and "an old line" in shown.stdout, "bb show reads both: " + both(shown))
    team = r.run([r.bash, ".uak/bin/tokens", "--team"], cwd=w.f.clones[1], env=w.env(1), allowed=None)
    expect("TOKENS total 8.7M" in team.stdout, "machine 7 (5M), the newer copy of machine two (3M) and of machine one (0.7M): " + both(team))
    if os.name != "nt":  # Git Bash makes no links, and thirty more runs would not fit this file's time there
        only_plain_files_are_taken(w)
    r.g(w.f.remote, "update-ref", "-d", "refs/heads/" + BOX)
    shown = w.bb(1, "show")
    expect(shown.returncode == 0 and "an old line" in shown.stdout, "no claims-box is no error: " + both(shown))
    return "both branches, the newer copy"


def an_empty_remote_gets_no_branch(r):
    """The first branch pushed to an empty GitHub repository becomes its default."""
    w = World(r, "bw-empty")
    keep = [l.split() for l in w.refs().splitlines()]
    for ref, _ in keep:
        r.g(w.f.remote, "update-ref", "-d", ref)
    w.bb(0, "add", "friction", "too early")
    w.bb(0, "flush")
    out = w.tokens(0, 700000)
    expect(w.refs() == "", "no branch is made: " + w.refs())
    expect("has no branch yet" in out.stdout + out.stderr, "the token publish says why: " + both(out))
    for ref, sha in keep:
        r.g(w.f.remote, "update-ref", ref, sha)
    out = w.bb(0, "flush")
    expect(w.one("blackbox", 0).count("too early") == 1, "the line waited: " + both(out))
    # A branch whose tokens/ holds no machine's file is a project where nobody has published.
    work = w.f.base / "readme-only"
    r.g(w.f.base, "clone", "-q", "--branch", BOX, w.f.remote, work)
    (work / "tokens").mkdir()
    (work / "tokens/readme.txt").write_bytes(b"what lives here\n")
    r.g(work, "add", "-A")
    r.g(work, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-q", "-m", "a readme")
    r.g(work, "push", "-q", "origin", BOX)
    out = r.run([r.bash, ".uak/bin/tokens", "--team"], cwd=w.f.clones[1], env=w.env(1), allowed=None)
    expect(out.returncode == 2 and out.stderr.startswith("tokens: no machine has published yet"),
           "said, with no other error (rc %d)" % out.returncode)
    return "waits for the first branch"


TESTS = [the_black_box_goes_to_claims_box, token_rows_go_to_claims_box, claims_gains_no_commit, a_missing_box_branch_is_created,
         show_and_team_read_both_branches, an_empty_remote_gets_no_branch]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results, tmp = [], tempfile.mkdtemp(prefix="uak-box-writers-")
    runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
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
    print("BOX_BRANCH_WRITERS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
