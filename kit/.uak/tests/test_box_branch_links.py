#!/usr/bin/env python3
"""What `bb` and `tokens --publish` write goes to the branch claims-box and nowhere else, whatever the branch holds
(follow-up of UAK-443). Seen on 2026-12-24 (main too, on claims): both checked the branch out and wrote into it, so a link
that somebody with write access had put in the place of `blackbox`, `metrics`, `tokens` or of one file made the kit
write over a person's own file; with `tokens` linked it also said "published" and nothing was.

The entries are made in the remote with git's plumbing, so no case needs a file system with links. Real Git, a local bare
remote, two clones that are two machines."""
import argparse
import os
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_box_branch_writers import BOX, World, both
from test_tokens_coverage import remove_tree

LEDGER = b"1000000\tstatus\t-\t0\t-\t5\tagent-1\ttest\n"


class Box:
    """A world whose branch claims-box has something of machine 0 in each folder, and a person's own folder."""

    def __init__(self, r, name):
        self.r, self.w = r, World(r, name)
        base = self.w.f.base
        self.own, self.temp, self.index = base / "a person's folder", base / "temp", base / "index"
        self.own.mkdir()
        self.temp.mkdir()
        self.common = Path(self.w.f.clones[1]) / ".git"
        self.publish(0)
        day, me = time.strftime("%Y-%m-%d", time.gmtime()), self.w.ids[1]
        self.names = {"blackbox": "%s-%s.md" % (day, me), "metrics": "%s-%s.tsv" % (day, me), "tokens": me + ".md"}
        for n in self.names.values():
            (self.own / n).write_bytes(b"MINE\n")

    def git(self, *args):
        env = {"GIT_INDEX_FILE": str(self.index)}
        for role in ("AUTHOR", "COMMITTER"):
            env["GIT_%s_NAME" % role], env["GIT_%s_EMAIL" % role] = "x", "x@example.invalid"
        return self.r.run([self.r.git, *map(str, args)], cwd=self.w.f.remote, env=env).stdout.strip()

    def blob(self, data):
        path = self.w.f.base / "blob"
        path.write_bytes(data)
        return self.git("hash-object", "-w", "--no-filters", path)

    def entry(self, mode, oid, name):
        """One more commit on claims-box, with this entry (none without a mode) in the place of what has its name."""
        tip = self.git("rev-parse", BOX)
        self.git("read-tree", tip)
        self.git("rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", name)
        if mode:
            self.git("update-index", "--add", "--cacheinfo", "%s,%s,%s" % (mode, oid, name))
        self.git("update-ref", "refs/heads/" + BOX, self.git("commit-tree", self.git("write-tree"), "-p", tip, "-m", "an entry"))
        return tip

    def publish(self, i, *which):
        """bb add, bb flush (with a ledger row) and tokens --publish of machine i; their results by the folder they write."""
        out, env = {}, {"TMPDIR": str(self.temp)}
        if not which or "blackbox" in which:
            out["blackbox"] = self.w.bb(i, "add", "friction", "a line of machine %d" % i, **env)
        if not which or "metrics" in which:
            (Path(self.w.f.clones[i]) / ".git/uak-ledger.pending").write_bytes(LEDGER)
            out["metrics"] = self.w.bb(i, "flush", **env)
        if not which or "tokens" in which:
            out["tokens"] = self.w.tokens(i, 700000 + i, **env)
        return out

    def untouched(self, what):
        got = {p.name: p.read_bytes() for p in self.own.iterdir()}
        expect(got == {n: b"MINE\n" for n in self.names.values()}, what + "the person's folder changed: %s" % got)
        expect(list(self.temp.iterdir()) == [], what + "left in the temporary folder: %s" % list(self.temp.iterdir()))


def refused(b, folder, mode, oid, name, word):
    """The program that writes into folder publishes nothing, says why in one line, and keeps what it had to publish."""
    tip, what = b.entry(mode, oid, name), "%s %s: " % (mode, name)
    held = b.git("ls-tree", BOX, folder)
    out = b.publish(1, folder)[folder]
    b.untouched(what)
    # tokens may add its black box line about the failure: only its own folder has to stay.
    expect(b.git("ls-tree", BOX, folder) == held, what + "the folder changed on the branch: " + both(out))
    rows = [l for l in out.stderr.splitlines() if "%s on the branch %s is a %s, not a plain " % (name, BOX, word) in l]
    expect(len(rows) == 1 and "published to" not in out.stdout, what + "one line says what is wrong and where: " + both(out))
    if folder != "tokens":
        pending = b.common / ("uak-blackbox.pending" if folder == "blackbox" else "uak-ledger.pending")
        expect(pending.is_file() and pending.stat().st_size > 0, what + "what waits is kept")
        # The hooks' flush meets the same entry and has nobody to tell: silent, and nothing is lost or written.
        waits = pending.read_bytes()
        quiet = b.w.bb(1, "flush", "--quiet", TMPDIR=str(b.temp))
        expect(quiet.stdout + quiet.stderr == "" and pending.read_bytes() == waits, what + "flush --quiet is silent and keeps it: " + both(quiet))
        b.untouched(what + "flush --quiet: ")
        pending.write_bytes(b"")
    (b.common / "uak-blackbox.pending").write_bytes(b"")
    b.git("update-ref", "refs/heads/" + BOX, tip)


def nothing_is_written_through_a_link(r):
    b = Box(r, "bl-link")
    for folder, name in b.names.items():
        refused(b, folder, "120000", b.blob(os.fsencode(b.own)), folder, "link")
        refused(b, folder, "120000", b.blob(os.fsencode(b.own / name)), "%s/%s" % (folder, name), "link")
    return "three folders and one file of each"


def no_other_entry_is_taken_for_a_folder_or_a_file(r):
    b = Box(r, "bl-kind")
    tip = b.git("rev-parse", BOX)
    refused(b, "tokens", "100644", b.blob(b"a file\n"), "tokens", "file")
    refused(b, "blackbox", "160000", tip, "blackbox", "submodule")
    refused(b, "metrics", "160000", tip, "metrics/" + b.names["metrics"], "submodule")
    # A folder with the name of the file.
    name = "tokens/" + b.names["tokens"]
    b.entry("100644", b.blob(b"x\n"), name + "/x.md")
    held = b.git("ls-tree", BOX, "tokens")
    out = b.publish(1, "tokens")["tokens"]
    expect("%s on the branch %s is a folder, not a plain file" % (name, BOX) in out.stderr and b.git("ls-tree", BOX, "tokens") == held, both(out))
    return "a file, two submodules, a folder"


def an_honest_branch_gets_what_it_got(r):
    """The rest of the branch stays as it is, a link in another place too; a file keeps its mode and its lines; the commit is
    the person's, one parent, not signed though git is set to sign."""
    b = Box(r, "bl-honest")
    w, clone = b.w, b.w.f.clones[1]
    b.entry("120000", b.blob(os.fsencode(b.own)), "elsewhere")
    b.entry("100755", b.blob(b"- an old line\n"), "blackbox/" + b.names["blackbox"])
    expect(w.one("blackbox", 0).startswith("# Black box \u00b7 blackbox/"), "a new file has its head: " + w.one("blackbox", 0))
    before, tip = b.git("ls-tree", "-r", BOX).splitlines(), b.git("rev-parse", BOX)
    for key, value in (("user.name", "Ana P\u00e9rez"), ("user.email", "ana@example.com")):
        r.g(clone, "config", key, value)
    conf = w.f.base / "signs.gitconfig"
    conf.write_bytes(b"[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = false\n")
    # A row that waits goes with the black box line, in one flush: the file with the rows does not get the other one's mode.
    rows = Path(clone) / ".git/uak-ledger.pending"
    rows.write_bytes(LEDGER.replace(b"status", b"first"))
    whole, r.env = r.env, dict(r.env, GIT_CONFIG_GLOBAL=str(conf))
    try:
        out = b.publish(1)
    finally:
        r.env = whole
    b.untouched("honest: ")
    expect("TOKENS: published to claims-box:tokens/%s.md" % w.ids[1] in out["tokens"].stdout and "BB: published" in out["metrics"].stdout,
           "said: " + both(out["tokens"]) + both(out["metrics"]))
    after = b.git("ls-tree", "-r", BOX).splitlines()
    mine = ["%s/%s" % i for i in b.names.items()]
    rest = lambda rows: [l for l in rows if l.split("\t")[1] not in mine]  # noqa: E731
    expect(rest(after) == rest(before), "the rest is as it was:\n%s\n%s" % (before, after))
    expect(sorted((l.split("\t")[1], l[:6]) for l in after if l.split("\t")[1] in mine)
           == sorted((n, "100755" if n.startswith("blackbox") else "100644") for n in mine), "the three files: %s" % after)
    text = w.one("blackbox", 1)
    expect(text.startswith("- an old line\n- 20") and "a line of machine 1" in text and "# Black box" not in text, "the day's file goes on: " + text)
    ledger = w.one("metrics", 1)
    expect(ledger.startswith("# ledger: ") and commands(ledger) == ["first", "status"], "the second flush keeps the rows of the first: " + ledger)
    log = b.git("log", "--format=%an|%ae|%cn|%ce|%G?|%s", tip + ".." + BOX).splitlines()
    expect(log and all(l.startswith("Ana P\u00e9rez|ana@example.com|Ana P\u00e9rez|ana@example.com|N|uak: ") for l in log), "whose: %s" % log)
    return "%d commits" % len(log)


def commands(ledger):
    """The command of each row of a metrics file, in its order."""
    return [l.split("\t")[1] for l in ledger.splitlines() if not l.startswith("#")]


def a_second_try_and_a_failed_read_lose_nothing(r):
    """A push refused once is made again from the branch: a new black box file has its head though the metrics file was
    there, and each row is there once. When git cannot list the branch, its file is not taken for a missing one."""
    b = Box(r, "bl-again")
    w, rows = b.w, b.common / "uak-ledger.pending"
    b.publish(1, "metrics")
    b.entry(None, None, "blackbox")
    w.hook('[ -e refused-once ] || { : > refused-once; exit 1; }\n')
    rows.write_bytes(LEDGER.replace(b"status", b"again"))
    out = w.bb(1, "add", "friction", "a line of the second try", TMPDIR=str(b.temp))
    expect((Path(w.f.remote) / "refused-once").is_file(), "the first push was refused: " + both(out))
    text, ledger = w.one("blackbox", 1), w.one("metrics", 1)
    expect(text.startswith("# Black box \u00b7 blackbox/") and text.count("a line of the second try") == 1, "a new file has its head: " + text)
    expect(commands(ledger) == ["status", "again"], "each row once: " + ledger)
    # A stand-in for git, first on the machine's PATH as its hostname is, that fails at ls-tree and is git for the rest.
    fake, held = w.shims[1] / "git", b.git("rev-parse", BOX)
    fake.write_bytes(('#!/bin/sh\nfor a in "$@"; do [ "$a" != ls-tree ] || exit 128; done\nexec "%s" "$@"\n' % Path(r.git).as_posix()).encode())
    fake.chmod(0o755)
    out = b.publish(1, "metrics")["metrics"]
    expect("metrics on the branch %s could not be read; lines stay pending" % BOX in out.stderr and b.git("rev-parse", BOX) == held
           and rows.read_bytes() == LEDGER, "nothing is published, the row waits: " + both(out))
    b.untouched("again: ")
    return "one push refused, one read failed"


def published_is_said_of_a_push_only(r):
    """The file holds the minute it was made: published again in that minute it is the same file, nothing is pushed, and the
    line says so."""
    b = Box(r, "bl-same")
    b.publish(1, "tokens")
    for _ in range(4):
        tip = b.git("rev-parse", BOX)
        # The transcript adds rows by its number of tokens: the same number is the same message again.
        out = b.publish(1, "tokens")["tokens"]
        moved = b.git("rev-parse", BOX) != tip
        expect("published to" in out.stdout and ("nothing was pushed now" in out.stdout) != moved, "moved %s: %s" % (moved, both(out)))
        if not moved:
            return "the same file is not pushed"
    raise AssertionError("four publishes and none was the same file")


TESTS = [nothing_is_written_through_a_link, no_other_entry_is_taken_for_a_folder_or_a_file, an_honest_branch_gets_what_it_got,
         a_second_try_and_a_failed_read_lose_nothing, published_is_said_of_a_push_only]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails, tmp = 0, tempfile.mkdtemp(prefix="uak-box-links-")
    runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        started = time.monotonic()
        try:
            note = test(runner)
            print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
        except Exception as exc:  # noqa: BLE001
            fails += 1
            print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    remove_tree(tmp)
    print("BOX_BRANCH_LINKS_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
