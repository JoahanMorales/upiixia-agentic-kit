#!/usr/bin/env python3
"""UAK-495: every command that writes works in a fresh clone of the branch `claims`. That clone is made from plain files and
plain folders only (modes 100644, 100755, 040000). A symbolic link or a submodule on the branch stops a writer before its
checkout, with one line that names the entry and a command, for a person, that takes it off the branch (the test runs it).
A command that only reads still answers, and what it reads is never behind a link. The clone fetches no tags; only when
--integrated names a commit, which may be a tag, does the later fetch of the base follow git's own rule.
One fixture, a local bare remote, real Git. The branch is changed by writing its tree entries, so no link is made on this
machine; what a link names is a marker file or folder in this test's own temp folder. macOS and Linux would follow it;
Git for Windows writes a link as a text file, so there only the refusals and the untouched branch say something."""
import argparse
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

T0 = 1000000
MARK = "MARKER-OUTSIDE-THE-CLONE"
SAYS = re.compile(r"^CONFLICT: the claims branch holds (a symbolic link|a submodule) at (.+?)(?: \(and (\d+) more\))?: uak writes only through plain "
                  r"files and folders, so nothing was written there\. A person, not an agent, looks at the branch and then takes "
                  r"every such entry off it, in one commit, with this line in a checkout: (git fetch .*)$")
RECEIVE = r'''#!/bin/sh
# pre-receive of the remote: with `next-tip` here, claims moves to that commit under the push, once (another writer won).
cat > /dev/null
[ -f "$GIT_DIR/next-tip" ] || exit 0
unset GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
git update-ref refs/heads/claims "$(cat "$GIT_DIR/next-tip")" || exit 1
rm -f "$GIT_DIR/next-tip"
exit 0
'''
REFS = r'''#!/bin/sh
# reference-transaction, set by the person's own git config: every ref any repository of the command makes.
[ "$1" = committed ] || exit 0
while read -r _old _new ref; do printf '%s %s\n' "$ref" "$PWD" >> "$UAK_T_REFS"; done
exit 0
'''


class World:
    """The one fixture: HACK-001 is claimed; `good` is the claims tip every case starts from."""

    def __init__(self, r):
        self.r, self.f = r, r.fixture("plain-tree", count=1, paths={"HACK-001": "src/one.txt", "HACK-002": "src/two.txt"})
        self.f.claim(0, "HACK-001")
        self.good = self.tip()
        self.cases = 0
        self.start()
        hook = self.f.remote / "hooks" / "pre-receive"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text(RECEIVE, encoding="utf-8", newline="\n")
        hook.chmod(0o755)

    def start(self):
        """A new marker folder and the good branch, for each case."""
        self.cases += 1
        self.out = self.r.scratch / ("outside-%d" % self.cases)
        (self.out / "folder").mkdir(parents=True)
        (self.out / "notes.txt").write_text("State: %s\nNext: %s\n" % (MARK, MARK), encoding="utf-8")
        (self.out / "folder" / "kept.md").write_text(MARK + "\n", encoding="utf-8")
        self.before = self.outside()
        self.claims(self.good)

    def tip(self):
        return self.r.g(self.f.remote, "rev-parse", "refs/heads/claims").stdout.strip()

    def outside(self):
        return {p.relative_to(self.out).as_posix(): p.read_bytes() if p.is_file() else None for p in self.out.rglob("*")}

    def git(self, *args, data=None):
        env = dict(self.r.env, GIT_INDEX_FILE=str(self.f.base / "fixture-index"), GIT_AUTHOR_NAME="x", GIT_AUTHOR_EMAIL="x@example.invalid",
                   GIT_COMMITTER_NAME="x", GIT_COMMITTER_EMAIL="x@example.invalid")
        p = subprocess.run([self.r.git, "-C", str(self.f.remote), *args], input=data, capture_output=True, env=env, timeout=120)
        expect(p.returncode == 0, "fixture: git %s: %s" % (args[0], p.stderr.decode("utf-8", "replace")[-400:]))
        return p.stdout.decode().strip()

    def commit(self, entries):
        """A commit on `good` with these (mode, name, text) entries in place of whatever has that name, or is below it."""
        self.git("read-tree", self.good)
        rows = []
        have = self.git("ls-files", "-z").split("\0")
        for mode, name, text in entries:
            rows += ["0 %s\t%s" % ("0" * 40, h) for h in have if h == name or h.startswith(name + "/")]
            sha = self.good if mode == "160000" else self.git("hash-object", "-w", "--stdin", data=str(text).encode("utf-8"))
            rows.append("%s %s\t%s" % (mode, sha, name))
        self.git("update-index", "-z", "--index-info", data=("\0".join(rows) + "\0").encode("utf-8"))
        return self.git("commit-tree", "-p", self.good, "-m", "fixture", self.git("write-tree"))

    def raw(self, entries):
        """As commit(), for names no index takes: (mode, name, text) at the top of the tree, written by git mktree."""
        rows = [x for x in self.git("ls-tree", "-z", self.good).split("\0") if x]
        for mode, name, text in entries:
            rows.append("%s blob %s\t%s" % (mode, self.git("hash-object", "-w", "--stdin", data=str(text).encode("utf-8")), name))
        tree = self.git("mktree", "-z", data=("\0".join(rows) + "\0").encode("utf-8"))
        return self.git("commit-tree", "-p", self.good, "-m", "fixture", tree)

    def listing(self, sha):
        return [x for x in self.git("ls-tree", "-r", "-z", sha).split("\0") if x]

    def claims(self, sha):
        self.git("update-ref", "refs/heads/claims", sha)
        return sha

    def uak(self, *args, now=T0 + 60, **env):
        full = {"UAK_AGENT": "agent-1", "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_BLACKBOX": "off"}
        full.update(env)
        return self.r.run([self.r.bash, ".uak/bin/uak", *args], cwd=self.f.worktrees[0], env=full, allowed=None)

    def refused(self, tip, what, name, *args, **env):
        """The command stops on the entry: one line, exit 3, the branch and the marker folder as they were. Its command."""
        who = "uak " + " ".join(args)
        out = self.uak(*args, **env)
        expect(self.outside() == self.before, "%s wrote outside the clone: %s" % (who, sorted(self.outside())))
        expect(self.tip() == tip, "%s pushed to claims: %s" % (who, out.stdout[-300:]))
        lines = [l for l in out.stderr.splitlines() if l.startswith(("CONFLICT", "GIT_ERROR", "ERROR"))]
        m = SAYS.match(lines[0]) if len(lines) == 1 else None
        expect(out.returncode == 3 and m, "%s: exit %d, expected the refusal in one line: %r\n%s" % (who, out.returncode, lines, out.stdout[-300:]))
        expect((m.group(1), m.group(2)) == (what, name), "%s names the entry: %r" % (who, m.groups()[:2]))
        return m

    def remove(self, m, cwd, shell=None):
        """The printed command, run from a file as a person would paste it: one commit on the branch, without the entries
        that are not plain files, every other entry with its mode; no commit at all when there is no such entry."""
        tip = self.tip()
        want = [x for x in self.listing(tip) if x.startswith(("100644 ", "100755 "))]
        script = self.f.base / "remove.sh"
        script.write_bytes((m.group(4) + "\n").encode("utf-8"))
        out = self.r.run([shell or self.r.bash, script.as_posix()], cwd=cwd, allowed=None)
        expect(out.returncode == 0, "the printed command failed: %s\n%s" % (m.group(4), out.stderr[-800:]))
        expect(self.listing(self.tip()) == want, "every plain entry stays as it was, and nothing else: %r" % out.stderr[-300:])
        commits = self.git("rev-list", "--parents", "%s..%s" % (tip, self.tip())).split()
        expect(commits == ([] if want == self.listing(tip) else [self.tip(), tip]), "one commit on top of the branch: %r" % commits)

    def works_again(self, now):
        out = self.uak("heartbeat", "HACK-001", now=now)
        expect(out.returncode == 0 and "OK heartbeat HACK-001" in out.stdout, "a heartbeat after the removal: %s" % out.stderr[-600:])
        expect(self.outside() == self.before, "a heartbeat after the removal wrote outside the clone")


def a_linked_state_file_is_not_written_through(w):
    link = ("120000", "STATE.md", (w.out / "notes.txt").as_posix())
    tip = w.claims(w.commit([link]))
    for cache in ({}, {"UAK_CACHE": "off"}):
        m = w.refused(tip, "a symbolic link", "STATE.md", "heartbeat", "HACK-001", **cache)
    w.refused(tip, "a symbolic link", "STATE.md", "msg", "all", "hello")
    w.refused(tip, "a symbolic link", "STATE.md", "merge", "HACK-001")
    expect(m.group(3) is None, "one entry, and no count of others: %r" % m.group(0))
    # The branch gets the link while a writer works: the push loses, and the next attempt looks again.
    w.claims(w.good)
    (w.f.remote / "next-tip").write_text(tip + "\n", encoding="utf-8")
    w.refused(tip, "a symbolic link", "STATE.md", "heartbeat", "HACK-001", now=T0 + 61)
    expect(not (w.f.remote / "next-tip").exists(), "the stand-in writer never ran")
    # A look that git could not finish is no yes: nothing is written, and the line says so.
    w.claims(w.good)
    shim = w.f.base / "shim"
    shim.mkdir()
    (shim / "git").write_text('#!/usr/bin/env bash\ncase " $* " in *" ls-tree -r refs/uak/claims "*) exit 1;; esac\nexec "%s" "$@"\n'
                              % Path(w.r.git).as_posix(), encoding="utf-8", newline="\n")
    (shim / "git").chmod(0o755)
    launch = 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; exec bash .uak/bin/uak heartbeat HACK-001'
    out = w.r.run([w.r.bash, "-c", launch, "_", shim.as_posix()], cwd=w.f.worktrees[0], allowed=None,
                  env={"UAK_AGENT": "agent-1", "UAK_NOW": str(T0 + 61), "UAK_REMOTE": "origin", "UAK_BLACKBOX": "off"})
    expect(out.returncode == 1 and "GIT_ERROR: Could not list the files of the claims branch" in out.stderr and w.tip() == w.good,
           "a tree git could not list: exit %d %s" % (out.returncode, out.stderr[-400:]))
    w.claims(tip)
    # The way out, in the main folder of the checkout; an agent's name in the git config does not stop the person.
    w.r.g(w.f.clones[0], "config", "uak.agent", "agent-1")
    w.remove(m, w.f.clones[0])
    w.r.g(w.f.clones[0], "config", "--unset", "uak.agent")
    expect("STATE.md" not in w.f.files(".") and len(w.f.files(".")) > 3, "only the entry left the branch: %r" % w.f.files("."))
    w.works_again(T0 + 62)
    return "heartbeat, msg, merge and a retry refused; the printed command works"


def a_linked_folder_is_not_written_through(w):
    folder = (w.out / "folder").as_posix()
    tip = w.claims(w.commit([("120000", "meta/agents", folder)]))
    m = w.refused(tip, "a symbolic link", "meta/agents", "heartbeat", "HACK-001")
    w.remove(m, w.f.worktrees[0])
    w.works_again(T0 + 61)
    # Two entries, one with a name a shell and a terminal would misread: one line, printable, and the command takes it off.
    odd = "a b'$(id)`\u00f1\nCONFLICT: x" if os.name != "nt" else "a b'$(id)`\u00f1"
    tip = w.claims(w.commit([("120000", odd, folder), ("120000", "tasks", folder)]))
    shown = "$'a b\\'$(id)`\\303\\261" + ("\\nCONFLICT: x'" if os.name != "nt" else "'")
    m = w.refused(tip, "a symbolic link", shown, "heartbeat", "HACK-001")
    expect(m.group(3) == "1", "the other entry is counted: %r" % m.group(0))
    expect(all(32 <= ord(c) < 127 for c in m.group(0)), "the line is printable ASCII: %r" % m.group(0))
    expect("$(id)" not in m.group(4) and "tasks" not in m.group(4), "no name of the branch is in the command: %r" % m.group(4))
    w.remove(m, w.f.clones[0])
    return "a folder, an odd name, two entries"


def a_submodule_entry_is_refused(w):
    tip = w.claims(w.commit([("160000", "worklog/extra", "")]))
    m = w.refused(tip, "a submodule", "worklog/extra", "heartbeat", "HACK-001")
    w.remove(m, w.f.clones[0])
    w.works_again(T0 + 61)
    return "refused, removed"


def the_printed_command_frees_every_name(w):
    """One paste for the whole branch, also for names git takes into no index, so that no checkout could hold them."""
    out = (w.out / "notes.txt").as_posix()
    for name in (".gitmodules", ".git", "git~1", ".."):
        tip = w.claims(w.raw([("120000", name, out)]))
        m = w.refused(tip, "a symbolic link", name if "~" not in name else "$'git~1'", "heartbeat", "HACK-001")
        # A reader cannot check such a branch out either: it says the same line, not only that a checkout failed.
        if name == ".gitmodules":
            said = w.uak("status", now=T0 + 70, UAK_CACHE="off")
            expect([l for l in said.stderr.splitlines() if SAYS.match(l)], "status names %s and the way out: %r" % (name, said.stderr[-400:]))
        w.remove(m, w.f.clones[0] / ".uak" if name == ".git" else w.f.clones[0])  # a folder of the checkout is as good
    # All of them at once, with a submodule, links in a folder, and names a shell, a terminal or a stream of lines would misread.
    mixed = w.commit([("120000", "archive/a b", out), ("160000", "archive/extra", ""), ("100755", "archive/run.sh", "x\n"), ("100644", "archive/plain \u00f1", "x\n")])
    keep, w.good = w.good, mixed
    odd = ["it's \"$(id)\" `id`\nD tasks\nfrom x", "\"quoted\"", " lead and trail ", "back\\slash", "tab\there", "-n", "\u00f1", "*", "%s"]
    tip = w.claims(w.raw([("120000", n, out) for n in odd + [".gitmodules", ".git", "git~1", ".."]]))
    w.good = keep
    for shell in [None] + [x for x in [shutil.which("zsh")] if x and os.name != "nt"]:
        w.claims(tip)
        m = w.refused(tip, "a symbolic link", "$' lead and trail '", "heartbeat", "HACK-001")
        expect(m.group(3) == str(len(odd) + 5), "all the others are counted: %r" % m.group(3))
        w.remove(m, w.f.clones[0], shell)
        w.works_again(T0 + 61)
    # On a branch of plain files the same line changes nothing.
    before = w.tip()
    w.remove(m, w.f.clones[0])
    expect(w.tip() == before, "the command made a commit on an ordinary branch")
    return "four names no index takes, %d entries in one paste, nothing on an ordinary branch" % (len(odd) + 6)


def the_cache_does_not_bring_a_link_back(w):
    # A read answers while the branch holds a link, says why the reconcile did not run, and shows nothing from behind it.
    link = ("120000", "tasks/HACK-001.md", (w.out / "notes.txt").as_posix())
    bad = w.commit([link])
    w.claims(w.good)
    kept = w.f.clones[0] / ".git" / "uak-read-cache"
    out = w.uak("status", "--task", "HACK-001", now=T0 + 100, UAK_READ_CACHE="on")
    expect(out.returncode == 0 and (kept / "current").is_file(), "a read of a plain branch keeps its clone: %s" % out.stderr[-400:])
    out = w.uak("status", "--task", "HACK-001", now=T0 + 101, UAK_READ_CACHE="on")
    expect("claims as of 1 s ago" in out.stdout, "the kept clone serves the next read: %r" % out.stdout[-300:])
    # The entry an older kit left: the same stamp, a clone whose checkout made the link.
    tx = kept / (kept / "current").read_text(encoding="utf-8").strip() / "tx"
    w.claims(bad)
    w.r.g(tx, "fetch", "-q", "origin", "claims")
    w.r.g(tx, "checkout", "-q", "-f", "--detach", "FETCH_HEAD")
    expect(os.name == "nt" or (tx / "tasks/HACK-001.md").is_symlink(), "fixture: the kept clone holds the link")
    out = w.uak("status", "--task", "HACK-001", now=T0 + 102, UAK_READ_CACHE="on")
    expect("claims as of" not in out.stdout, "a kept clone with a link was served: %r" % out.stdout[-300:])
    expect(MARK not in out.stdout + out.stderr, "status showed what is behind the link: %r" % out.stdout[-300:])
    expect("NOTE: deadline reconcile skipped (CONFLICT: the claims branch holds a symbolic link at tasks/HACK-001.md" in out.stderr,
           "status says why: %r" % out.stderr[-400:])
    for args in (("status",), ("next",), ("digest",), ("status", "--task", "HACK-001")):
        out = w.uak(*args, now=T0 + 103, UAK_CACHE="off")
        expect(MARK not in out.stdout + out.stderr, "uak %s showed what is behind the link: %r" % (args, out.stdout[-300:]))
        expect(args[0] == "next" or len(args) == 3 or out.returncode == 0, "uak %s still answers: %d %s" % (args, out.returncode, out.stderr[-300:]))
    w.refused(bad, "a symbolic link", "tasks/HACK-001.md", "heartbeat", "HACK-001", now=T0 + 104, UAK_READ_CACHE="on")
    return "an older clone is not used; reads answer and show nothing from behind the link"


def no_tag_is_fetched(w):
    w.claims(w.good)
    w.git("tag", "on-claims", w.good)
    w.git("tag", "on-main", "refs/heads/main")
    w.git("tag", "elsewhere", w.commit([("100644", "x", "x")]))
    hooks = w.f.base / "person-hooks"
    hooks.mkdir()
    (hooks / "reference-transaction").write_text(REFS, encoding="utf-8", newline="\n")
    (hooks / "reference-transaction").chmod(0o755)
    config = w.f.base / "person.gitconfig"
    config.write_text(Path(w.r.env["GIT_CONFIG_GLOBAL"]).read_text(encoding="utf-8") +
                      '\n[remote "origin"]\n\ttagOpt = --tags\n[fetch]\n\tprune = true\n\tpruneTags = true\n[core]\n\thooksPath = %s\n' % hooks.as_posix(),
                      encoding="utf-8")
    log = w.f.base / "refs-made"
    # tagOpt also from the environment, which wins over the config of the clone.
    env = {"GIT_CONFIG_COUNT": "3", "GIT_CONFIG_KEY_2": "remote.origin.tagOpt", "GIT_CONFIG_VALUE_2": "--tags"}

    def made(*args, tags=(), **more):
        log.write_text("", encoding="utf-8")
        w.uak(*args, GIT_CONFIG_GLOBAL=str(config), UAK_T_REFS=log.as_posix(), **more)
        rows = [l.split(" ", 1)[0] for l in log.read_text(encoding="utf-8").splitlines() if "/hack." in l]
        got = sorted({x for x in rows if x.startswith("refs/tags/")})
        expect(got == sorted(tags), "uak %s fetched tags into its clone: %s, expected %s" % (" ".join(args), got, list(tags)))
        return rows

    rows = made("heartbeat", "HACK-001", now=T0 + 61, **env)
    expect("refs/uak/claims" in rows and "refs/uak/config" in rows, "the hook saw the clone's fetch: %r" % rows)
    # integrate fetches the base later, by itself (coord_init): the clone's own config answers for that fetch.
    rows = made("integrate", "HACK-001", now=T0 + 62)
    expect("refs/uak/claims" in rows and "refs/uak/config" in rows, "the hook saw both fetches of integrate: %r" % rows)
    # --integrated may name a tag of the base: git's own rule then, the tags of the commits the clone holds.
    config.write_text(config.read_text(encoding="utf-8").replace("tagOpt = --tags", "").replace("pruneTags = true", ""), encoding="utf-8")
    made("integrate", "HACK-001", "--integrated", "on-main", now=T0 + 62, tags=["refs/tags/on-claims", "refs/tags/on-main"])
    # A remote with no claims branch yet: the base alone is fetched.
    w.git("update-ref", "-d", "refs/heads/claims")
    rows = made("heartbeat", "HACK-001", now=T0 + 63, **env)
    expect("refs/uak/claims" not in rows and "refs/uak/config" in rows, "the hook saw the fetch of the base: %r" % rows)
    w.claims(w.good)
    return "claims and base, base alone, base later: no tag; --integrated TAG: the tags of its commits"


def an_ordinary_branch_is_as_before(w):
    names = ["archive/f%04d.md" % i for i in range(3000)] + ["archive/with space.md", "archive/\u00f1.md"]
    if os.name != "nt":
        names.append("archive/two\nlines.md")
    blob = w.git("hash-object", "-w", "--stdin", data=b"plain\n")
    w.git("read-tree", w.good)
    rows = ["100644 %s\t%s" % (blob, n) for n in names] + ["100755 %s\tarchive/run.sh" % blob]
    w.git("update-index", "-z", "--index-info", data=("\0".join(rows) + "\0").encode("utf-8"))
    tip = w.claims(w.git("commit-tree", "-p", w.good, "-m", "fixture", w.git("write-tree")))
    trace = w.f.base / "trace"
    started = time.monotonic()
    out = w.uak("heartbeat", "HACK-001", now=T0 + 61, GIT_TRACE=trace.as_posix())
    took = time.monotonic() - started
    expect(out.returncode == 0 and out.stdout.startswith("OK heartbeat HACK-001") and out.stderr == "", "as before: %r %r" % (out.stdout, out.stderr[-500:]))
    changed = w.git("diff-tree", "-r", "-z", "--name-only", tip, "refs/heads/claims").split("\0")
    expect(w.git("rev-parse", "refs/heads/claims^") == tip and not [c for c in changed if c.startswith("archive/")],
           "one commit, and none of the other files changed, mode or text: %r" % changed[:5])
    looks = [l for l in trace.read_text(encoding="utf-8", errors="replace").splitlines() if "built-in: git ls-tree -r" in l]
    expect(len(looks) <= 1, "one look at the tree, one git process: %r" % looks)
    return "%d files, heartbeat in %.1f s" % (len(names) + 1, took)


TESTS = [a_linked_state_file_is_not_written_through, a_linked_folder_is_not_written_through, a_submodule_entry_is_refused,
         the_printed_command_frees_every_name, the_cache_does_not_bring_a_link_back, no_tag_is_fetched, an_ordinary_branch_is_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-plain-tree-") as tmp:
        world = World(Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git")))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            world.start()
            try:
                print("PASS %s (%s)" % (test.__name__, test(world)), flush=True)
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]), flush=True)
    print("TX_PLAIN_TREE_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
