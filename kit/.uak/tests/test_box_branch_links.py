#!/usr/bin/env python3
"""What `bb` and `tokens --publish` write goes to the branch claims-box and nowhere else, whatever the branch holds
(follow-up of UAK-443). Seen on 2026-12-24 (main too, on claims): both checked the branch out and wrote into it, so a link
that somebody with write access had put in the place of `blackbox`, `metrics`, `tokens` or of one file made the kit
write over a person's own file; with `tokens` linked it also said "published" and nothing was.

The entries are made in the remote with git's plumbing, so no case needs a file system with links. Real Git, a local bare
remote, two clones that are two machines whose clock stands still. What is printed, committed and kept is compared whole:
two reviews found changes of the code that lost a row or altered a message and that a comparison by parts let pass."""
import argparse
import os
import re
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_box_branch_writers import BOX, World, both
from test_tokens_coverage import remove_tree

DAY, MINUTE = "2026-12-24", "2026-12-24T10:00Z"
HEAD = ("# Black box \u00b7 %s\n\nOne line per event: time | kit | harness | mode | source | kind | command | what | fix\n\n")
OFFLINE = "could not push to claims-box (offline, or a remote with no branch yet?)"
# The one clock of both programs; any other question goes to the system's date.
CLOCK = '''#!/bin/sh
case "$*" in "-u +%%Y-%%m-%%d") echo %s;; "-u +%%Y-%%m-%%dT%%H:%%MZ") echo %s;; *) PATH=/usr/bin:/bin; exec date "$@";; esac
''' % (DAY, MINUTE)
# git, but for what the case asks in the programs' own temporary repository: the calls of STANDIN_FAILS (NAME:N, the Nth of
# that command) fail; `init` first makes the folder STANDIN_PLANT, so a file of that name cannot be written; the first push
# finds the branch removed from the remote STANDIN_GONE and is refused; just before the Nth push (or the Nth call of
# STANDIN_LANDS) the commit named in the file land-N of STANDIN_SEEN, if there is one, gets to the branch in the remote
# STANDIN_REMOTE, and that call goes on for real.
GIT = '''#!/bin/sh
case "$1:$2" in -C:*/uak-bb.*|-C:*/uak-tokens.*)
  n=$(cat "$STANDIN_SEEN/$3" 2>/dev/null); n=$((${n:-0} + 1)); echo "$n" > "$STANDIN_SEEN/$3"
  [ "$3" != init ] || [ -z "${STANDIN_PLANT:-}" ] || mkdir "$2/$STANDIN_PLANT"
  case "$3:$n:${STANDIN_GONE:-}" in push:1:?*) "REAL" -C "$STANDIN_GONE" update-ref -d refs/heads/claims-box; exit 1;; esac
  [ "$3" != "${STANDIN_LANDS:-push}" ] || [ ! -f "$STANDIN_SEEN/land-$n" ] ||
    "REAL" -C "$STANDIN_REMOTE" update-ref refs/heads/claims-box "$(cat "$STANDIN_SEEN/land-$n")" || exit 99
  case " ${STANDIN_FAILS:-} " in *" $3:$n "*) printf 'fatal: %s fails here\\nand a second line\\n' "$3" >&2; exit 128;; esac;;
esac
exec "REAL" "$@"
'''


def row(command):
    """One line of the ledger, as `uak` leaves it to be published."""
    return ("1000000\t%s\t-\t0\t-\t5\tagent-1\ttest\n" % command).encode()


LEDGER = row("status")
WAITED = b"- a line that waited\n"


def meanwhile(n):
    """The black box line and the ledger row that another agent of this machine records during the Nth wait between two tries."""
    return b"- the minute | recorded by another agent in wait %s\n" % str(n).encode(), row("in-wait-%s" % n)


def outside(n):
    """A file that is no business of these programs, in a folder of its own or in none."""
    return "docs/of-others-%d.md" % n if n % 2 else "elsewhere-%d.txt" % n


class Box:
    """A world whose branch claims-box has something of machine 0 in each folder, and a person's own folder. The cases share
    it (its two clones are a third of the time of the file): of() gives it as it was made."""

    @classmethod
    def of(cls, r):
        if not hasattr(r, "box"):
            r.box = cls(r)
        r.box.as_made()
        return r.box

    def __init__(self, r):
        self.r, self.w = r, World(r, "box", claim=False)
        base = self.w.f.base
        self.own, self.temp, self.index, self.seen = base / "a person's folder", base / "temp", base / "index", base / "seen"
        self.temp.mkdir()
        self.common = Path(self.w.f.clones[1]) / ".git"
        self.lines, self.rows = self.common / "uak-blackbox.pending", self.common / "uak-ledger.pending"
        for i in (0, 1):
            self.program(i, "date", CLOCK)
        self.first = self.publish(0)
        me = self.w.ids[1]
        self.names = {"blackbox": "%s-%s.md" % (DAY, me), "metrics": "%s-%s.tsv" % (DAY, me), "tokens": me + ".md"}
        self.made = self.tip()
        if self.made:  # as_made says it when not
            oid = self.blob(b"not of the kit\n")
            self.entry("100755", oid, outside(9), ("100644", oid, outside(0)))
            self.shared = self.tip()

    def as_made(self):
        expect(self.made, "machine 0 published nothing on a remote without the branch: %s" % {k: both(o) for k, o in self.first.items()})
        for folder in (self.own, self.temp, self.w.cfgs[1]):
            remove_tree(folder)
            folder.mkdir()
        for n in self.names.values():
            (self.own / n).write_bytes(b"MINE\n")
        for path in [self.lines, self.rows, Path(self.w.f.remote) / "hooks/pre-receive", *(self.w.shims[1] / n for n in ("git", "sleep", "cat", "awk"))]:
            if path.exists():
                path.unlink()
        for key, value in (("user.name", "FixtureAgent"), ("user.email", "agent@example.invalid")):
            self.r.g(self.w.f.clones[1], "config", key, value)
        self.git("update-ref", "refs/heads/" + BOX, self.made)

    def program(self, i, name, text):
        """A program of machine i alone, before the system's one of that name (as its hostname is)."""
        path = self.w.shims[i] / name
        path.write_bytes(text.encode())
        path.chmod(0o755)
        return path

    def stand_in(self):
        """GIT is the git of machine 1 from here on, and its programs do not wait between two tries; fresh() counts the calls
        from one again."""
        self.program(1, "sleep", "#!/bin/sh\nexit 0\n")
        self.program(1, "git", GIT.replace("REAL", Path(self.r.git).as_posix()))

    def others_record(self):
        """The wait between two tries: it is written down, and another agent of this machine records a line and a row in it."""
        line, a_row = (x.decode() for x in meanwhile("$1"))
        self.program(1, "sleep", '#!/bin/sh\necho "$1" >> "%s/waits"\nprintf %%s "%s" >> "%s"\nprintf %%s "%s" >> "%s"\n' % (
            self.seen.as_posix(), line, self.lines.as_posix(), a_row, self.rows.as_posix()))

    def recorded(self):
        """What others_record() left in the waits so far: the lines and the rows."""
        waits = self.seen / "waits"
        got = [meanwhile(n) for n in (waits.read_text().split() if waits.exists() else [])]
        return [line for line, _ in got], [a_row for _, a_row in got]

    def fresh(self):
        remove_tree(self.seen)
        self.seen.mkdir()

    def git(self, *args):
        env = {"GIT_INDEX_FILE": str(self.index)}
        for role in ("AUTHOR", "COMMITTER"):
            env["GIT_%s_NAME" % role], env["GIT_%s_EMAIL" % role] = "x", "x@example.invalid"
        return self.r.run([self.r.git, *map(str, args)], cwd=self.w.f.remote, env=env).stdout.strip()

    def tip(self):
        return self.git("for-each-ref", "--format=%(objectname)", "refs/heads/" + BOX)

    def blob(self, data):
        path = self.w.f.base / "blob"
        path.write_bytes(data)
        return self.git("hash-object", "-w", "--no-filters", path)

    def entry(self, mode, oid, name, *more):
        """One more commit on claims-box, with this entry (none without a mode) in the place of what has its name, and with
        more entries that are new or files already."""
        tip = self.git("rev-parse", BOX)
        self.git("read-tree", tip)
        self.git("rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", name)
        if mode:
            self.git("update-index", "--add", *(a for e in ((mode, oid, name), *more) for a in ("--cacheinfo", "%s,%s,%s" % e)))
        self.git("update-ref", "refs/heads/" + BOX, self.git("commit-tree", self.git("write-tree"), "-p", tip, "-m", "an entry"))
        return tip

    def publish(self, i, *which, **env):
        """bb add, bb flush (with a ledger row) and tokens --publish of machine i; their results by the folder they write."""
        out, env = {}, dict({"TMPDIR": str(self.temp)}, **env)
        if not which or "blackbox" in which:
            out["blackbox"] = self.w.bb(i, "add", "friction", "a line of machine %d" % i, **env)
        if not which or "metrics" in which:
            (Path(self.w.f.clones[i]) / ".git/uak-ledger.pending").write_bytes(LEDGER)
            out["metrics"] = self.w.bb(i, "flush", **env)
        if not which or "tokens" in which:
            out["tokens"] = self.w.tokens(i, 700000 + i, **env)
        return out

    def waiting(self):
        return [p.read_bytes() if p.is_file() else b"" for p in (self.lines, self.rows)]

    def untouched(self, what):
        got = {p.name: p.read_bytes() for p in self.own.iterdir()}
        expect(got == {n: b"MINE\n" for n in self.names.values()}, what + "the person's folder changed: %s" % got)
        expect(list(self.temp.iterdir()) == [], what + "left in the temporary folder: %s" % list(self.temp.iterdir()))

    def commits(self, since=None):
        """The commits of the branch, oldest first: how many parents, author, committer (no time), the rest of the head, message."""
        got = []
        for oid in self.git("rev-list", "--reverse", "%s..%s" % (since, BOX) if since else BOX).split():
            head, text = self.r.g(self.w.f.remote, "cat-file", "commit", oid).stdout.split("\n\n", 1)
            keys = [l.split(" ", 1) for l in head.split("\n")]
            who = {k: v.rsplit(" ", 2)[0] for k, v in keys if k in ("author", "committer")}
            got.append((sum(k == "parent" for k, _ in keys), who["author"], who["committer"],
                        [k for k, _ in keys if k not in ("tree", "parent", "author", "committer")], text))
        return got


def said(out, stdout, stderr, what):
    """All that was printed, but for the report that `tokens` ends with."""
    got = (out.stdout.split("TOKENS total ")[0], out.stderr)
    expect(got == (stdout, stderr), "%ssaid %r instead of %r" % (what, got, (stdout, stderr)))


def refused(b, folder, mode, oid, name, word):
    """The program that writes into folder publishes nothing, says why in one line, and keeps what it had to publish."""
    tip, what = b.entry(mode, oid, name), "%s %s: " % (mode, name)
    held = b.git("ls-tree", BOX, folder)
    out = b.publish(1, folder)[folder]
    b.untouched(what)
    # tokens may add its black box line about the failure: only its own folder has to stay.
    expect(b.git("ls-tree", BOX, folder) == held, what + "the folder changed on the branch: " + both(out))
    why = "%s on the branch claims-box is a %s, not a plain %s: nothing was published; remove it from that branch" % (
        name, word, "file" if "/" in name else "folder")
    if folder == "tokens":
        said(out, "", "TOKENS: could not publish: %s\n" % why, what)
    else:
        said(out, "BB: recorded (friction)\n" if folder == "blackbox" else "", "BB: %s; lines stay pending\n" % why, what)
        at = ("blackbox", "metrics").index(folder)
        waits = b.waiting()[at]
        expect(waits == LEDGER if folder == "metrics" else waits.count(b"a line of machine 1") == waits.count(b"\n") == 1, what + "what waits: %r" % waits)
        # The hooks' flush meets the same entry and has nobody to tell: silent, and nothing is lost or written.
        quiet = b.w.bb(1, "flush", "--quiet", TMPDIR=str(b.temp))
        expect(quiet.stdout + quiet.stderr == "" and b.waiting()[at] == waits, what + "flush --quiet is silent and keeps it: " + both(quiet))
        b.untouched(what + "flush --quiet: ")
        b.rows.write_bytes(b"")
    b.lines.write_bytes(b"")
    b.git("update-ref", "refs/heads/" + BOX, tip)


def nothing_is_written_through_a_link(r):
    b = Box.of(r)
    for folder, name in b.names.items():
        refused(b, folder, "120000", b.blob(os.fsencode(b.own)), folder, "link")
        refused(b, folder, "120000", b.blob(os.fsencode(b.own / name)), "%s/%s" % (folder, name), "link")
    return "three folders and one file of each"


def no_other_entry_is_taken_for_a_folder_or_a_file(r):
    b = Box.of(r)
    tip = b.git("rev-parse", BOX)
    refused(b, "tokens", "100644", b.blob(b"a file\n"), "tokens", "file")
    refused(b, "blackbox", "160000", tip, "blackbox", "submodule")
    refused(b, "metrics", "160000", tip, "metrics/" + b.names["metrics"], "submodule")
    # A folder with the name of the file.
    name = "tokens/" + b.names["tokens"]
    b.entry("100644", b.blob(b"x\n"), name + "/x.md")
    held = b.git("ls-tree", BOX, "tokens")
    out = b.publish(1, "tokens")["tokens"]
    said(out, "", "TOKENS: could not publish: %s on the branch claims-box is a folder, not a plain file: nothing was published; "
         "remove it from that branch\n" % name, "a folder: ")
    expect(b.git("ls-tree", BOX, "tokens") == held, both(out))
    # An entry that git itself refuses to read into an index: the rest of the branch is not published without it.
    script = '{ git ls-tree "$1"; printf "100644 blob %s\\t.git\\n" "$2"; } | git mktree'
    tree = r.run([r.bash, "-c", script, "_", tip, b.blob(b"x\n")], cwd=b.w.f.remote).stdout.strip()
    b.git("update-ref", "refs/heads/" + BOX, b.git("commit-tree", tree, "-p", tip, "-m", "a tree with .git"))
    b.lines.write_bytes(b"")
    unread(b, "", "git cannot read the files of the branch claims-box", "git cannot read the files of the branch claims-box", ".git in the tree: ")
    return "a file, two submodules, a folder, a tree git refuses"


def first_line(out):
    return out.stderr.split("\n", 1)[0] + "\n"


def unread(b, noise, bb, tokens, what, **env):
    """Both programs publish nothing, each says its one line, the branch stays where it is and the lines wait. noise is what
    git wrote before it (None: one line of bash, in words of its own); a text of None leaves that program out."""
    tip, line, env = b.tip(), b"- a line that waits\n", dict({"TMPDIR": str(b.temp), "STANDIN_SEEN": b.seen.as_posix(), "UAK_BLACKBOX": "", "BOX_WHY": "from outside"}, **env)
    if bb:
        b.fresh()
        b.lines.write_bytes(line)
        b.rows.write_bytes(LEDGER)
        out = b.w.bb(1, "flush", **env)
        said(out, "", "%sBB: %s; lines stay pending\n" % (first_line(out) if noise is None else noise, bb), what + "bb: ")
        kept = b.waiting()
        expect(b.tip() == tip and kept == [line, LEDGER], what + "bb: the branch moved or what waits changed: %s %s" % (kept, both(out)))
        b.lines.write_bytes(b"")
        b.rows.write_bytes(b"")
        b.untouched(what + "bb: ")
    if tokens:
        b.fresh()
        env["UAK_BLACKBOX"] = "off"  # its note about the failure would be one more commit
        out = b.w.tokens(1, 700100, **env)
        said(out, "", "%sTOKENS: could not publish: %s\n" % (first_line(out) if noise is None else noise, tokens), what + "tokens: ")
        expect(b.tip() == tip, what + "tokens: the branch moved: " + both(out))
        b.untouched(what + "tokens: ")


def an_honest_branch_gets_what_it_got(r):
    """The rest of the branch stays as it is, a link in another place too; a file keeps its mode and its lines; the commit is
    the person's, one parent, not signed though git is set to sign. Every value here is what the kit of before published
    (this case passes with its package: --package of commit ca191f1bc)."""
    b = Box.of(r)
    w, clone, (one, two) = b.w, b.w.f.clones[1], b.w.ids
    me = "FixtureAgent <agent@example.invalid>"
    first = b.commits()
    expect(first == [(0, me, me, [], "uak: blackbox +1, metrics +0\n"), (1, me, me, [], "uak: blackbox +0, metrics +1\n"),
                     (1, me, me, [], "uak: tokens %s\n" % one)], "a new branch: %s" % first)
    expect(b.git("ls-tree", "-r", "--name-only", BOX).split() == ["blackbox/%s-%s.md" % (DAY, one), "metrics/%s-%s.tsv" % (DAY, one),
                                                                "tokens/%s.md" % one], "only its files")
    head = HEAD % ("blackbox/%s-%s.md" % (DAY, one))
    expect(re.fullmatch(re.escape(head) + "- [^\n]* a line of machine 0 [^\n]*\n", w.one("blackbox", 0)), "a new file has its head: " + w.one("blackbox", 0))
    b.entry("120000", b.blob(os.fsencode(b.own)), "elsewhere")
    b.entry("100755", b.blob(b"- an old line\n"), "blackbox/" + b.names["blackbox"])
    before, tip = b.git("ls-tree", "-r", BOX).splitlines(), b.git("rev-parse", BOX)
    for key, value in (("user.name", "Ana P\u00e9rez"), ("user.email", "ana@example.com")):
        r.g(clone, "config", key, value)
    conf = w.f.base / "signs.gitconfig"
    conf.write_bytes(b"[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = false\n")
    # Rows that wait go with the black box lines, in one flush: the file with the rows does not get the other one's mode.
    b.rows.write_bytes(row("first") + row("second"))
    b.lines.write_bytes(b"- one that waited | x\n- and another | y\n")
    whole, r.env = r.env, dict(r.env, GIT_CONFIG_GLOBAL=str(conf))
    try:
        out = b.publish(1)
    finally:
        r.env = whole
    b.untouched("honest: ")
    said(out["blackbox"], "BB: recorded (friction)\n", "", "add: ")
    said(out["metrics"], "BB: published 0 line(s) to claims-box:blackbox/\n", "", "flush: ")
    said(out["tokens"], "TOKENS: published to claims-box:tokens/%s.md\n" % two, "", "tokens: ")
    after = b.git("ls-tree", "-r", BOX).splitlines()
    mine = ["%s/%s" % i for i in b.names.items()]
    rest = lambda rows: [l for l in rows if l.split("\t")[1] not in mine]  # noqa: E731
    expect(rest(after) == rest(before), "the rest is as it was:\n%s\n%s" % (before, after))
    expect(sorted((l.split("\t")[1], l[:6]) for l in after if l.split("\t")[1] in mine)
           == sorted((n, "100755" if n.startswith("blackbox") else "100644") for n in mine), "the three files: %s" % after)
    text = w.one("blackbox", 1)
    expect(re.fullmatch("- an old line\n- one that waited \\| x\n- and another \\| y\n- %s [^\n]* a line of machine 1 [^\n]*\n" % MINUTE, text),
           "the day's file goes on: " + text)
    ledger = w.one("metrics", 1)
    data = "".join(l + "\n" for l in ledger.splitlines() if not l.startswith("# ledger: "))
    expect(ledger.startswith("# ledger: ") and data.encode() == row("first") + row("second") + LEDGER, "the second flush keeps the rows of the first: " + ledger)
    text = w.one("tokens", 1)
    expect(re.fullmatch("# Tokens \u00b7 machine %s \u00b7 updated %s \u00b7 last \\d+ days\n\nRoot: [^\n]+ #[0-9a-f]{8}\nRoot: [^\n]+-wt #[0-9a-f]{8}\n"
                        "task \\| harness \\| model \\| scope \\| sessions \\| input \\| cache_write \\| cache_read \\| output \\| step\n\n"
                        "- [^\n]* \\| 700001 \\| [^\n]*\n" % (two, MINUTE), text), "the token file: " + text)
    ana = "Ana P\u00e9rez <ana@example.com>"
    want = [(1, ana, ana, [], "uak: %s\n" % m) for m in ("blackbox +3, metrics +2", "blackbox +0, metrics +1", "tokens " + two)]
    expect(b.commits(tip) == want, "the commits: %s" % b.commits(tip))
    return "%d commits" % len(want)


def commands(ledger):
    """The command of each row of a metrics file, in its order."""
    return [l.split("\t")[1] for l in ledger.splitlines() if not l.startswith("#")]


def a_second_try_loses_nothing(r):
    """A push refused once is made again from the branch: a new black box file has its head though the metrics file was
    there, and each row is there once. """
    b = Box.of(r)
    w = b.w
    b.publish(1, "metrics")
    expect("blackbox/" + b.names["blackbox"] not in w.files(), "no black box file is made for a flush with no line of it: %s" % sorted(w.files()))
    b.entry(None, None, "blackbox")
    w.hook('[ -e refused-once ] || { : > refused-once; exit 1; }\n')
    b.rows.write_bytes(row("again"))
    out = w.bb(1, "add", "friction", "a line of the second try", TMPDIR=str(b.temp))
    expect((Path(w.f.remote) / "refused-once").is_file(), "the first push was refused: " + both(out))
    said(out, "BB: recorded (friction)\n", "", "a second try: ")
    text, ledger = w.one("blackbox", 1), w.one("metrics", 1)
    expect(text.startswith(HEAD % ("blackbox/" + b.names["blackbox"])) and text.count("a line of the second try") == 1, "a new file has its head: " + text)
    expect(commands(ledger) == ["status", "again"], "each row once: " + ledger)
    b.untouched("again: ")
    return "one push refused"


def race(b, folder, landings, new=False, at="push"):
    """One publish (bb for "blackbox", else tokens) while other writers push. landings are entries (mode, bytes, name): the Nth
    is one more commit on the branch, which gets there just before the Nth call of `at`, so after this machine read the
    branch and before it pushes. Each also brings a file outside the kit's three folders, and two such are on the branch
    from the start (new: there is no branch at the start). What came out, the files of the others by name, and their last
    commit."""
    b.fresh()
    b.git("update-ref", "refs/heads/" + BOX, b.shared)
    for n, (mode, data, name) in enumerate(landings, 1):
        oid = b.blob(data)
        b.entry(mode, oid, name, ("100755" if n % 2 else "100644", oid, outside(n)))
        (b.seen / ("land-%d" % n)).write_bytes(b.tip().encode())
    last, theirs = b.tip(), b.w.files()
    b.git("update-ref", *(["-d", "refs/heads/" + BOX] if new else ["refs/heads/" + BOX, b.shared]))
    env = {"TMPDIR": str(b.temp), "STANDIN_SEEN": b.seen.as_posix(), "STANDIN_REMOTE": Path(b.w.f.remote).as_posix(), "STANDIN_LANDS": at}
    b.lines.write_bytes(WAITED if folder == "blackbox" else b"")
    b.rows.write_bytes(LEDGER if folder == "blackbox" else b"")
    if folder == "blackbox":
        return b.w.bb(1, "flush", **env), theirs, last
    # its note about a failure would be one more commit
    return b.w.tokens(1, 700300, UAK_BLACKBOX="off", **env), theirs, last


def tried(b, pushes, what):
    """So many pushes, with a longer wait before each."""
    tries = tuple((b.seen / n).read_text().split() if (b.seen / n).exists() else [] for n in ("push", "waits"))
    expect(tries[0] == [str(pushes)] and tries[1][:pushes - 1] == [str(n) for n in range(1, pushes)],
           what + "%d pushes, with a longer wait before each: %s %s" % (pushes, *tries))


def what_waits(b, lines, rows, what):
    """Exactly these lines and rows wait, each once and whole, in any order, and no other file of what waits is left."""
    got = {p.name: sorted(p.read_bytes().splitlines(True)) for p in b.common.glob("uak-*.pending*") if p.read_bytes()}
    want = {p.name: sorted(x) for p, x in ((b.lines, lines), (b.rows, rows)) if x}
    expect(got == want, "%swhat waits: %s instead of %s" % (what, got, want))


def the_next_flush_sends_it_once(b, what):
    """What another agent recorded in the waits, and what was refused, is on the branch once after the next flush."""
    lines, rows = b.recorded()
    b.fresh()
    out = b.w.bb(1, "flush", TMPDIR=str(b.temp), STANDIN_SEEN=b.seen.as_posix())
    text, ledger = b.w.one("blackbox", 1), b.w.one("metrics", 1)
    counts = [text.count(l.decode()) for l in [WAITED, *lines]] + [ledger.count(l.decode()) for l in [LEDGER, *rows]]
    expect(set(counts) == {1}, "%sthe next flush: each line and row once: %s; %s\n%s\n%s" % (what, counts, both(out), text, ledger))
    what_waits(b, [], [], what + "the next flush: ")


def nothing_got_there(b, folder, out, theirs, last, why, what):
    """The branch is what the others made of it, byte for byte, the one line says why, and what bb had to publish waits, with
    what another agent recorded while it tried."""
    files = b.w.files()
    lost = [n for n in theirs if n not in files]
    expect(not lost, "%sfiles of other machines are gone: %s; %s" % (what, lost, both(out)))
    expect(files == theirs and b.tip() == last, what + "the branch is not as the others left it: %s; %s" % (sorted(files), both(out)))
    if folder == "blackbox":
        said(out, "", "BB: %s; lines stay pending\n" % why, what)
    else:
        said(out, "", "TOKENS: could not publish: %s\n" % why, what)
    expect(out.returncode == 0, what + both(out))
    lines, rows = b.recorded()
    what_waits(b, lines + [WAITED] * (folder == "blackbox"), rows + [LEDGER] * (folder == "blackbox"), what)
    b.untouched(what)


def others_push_between_the_fetch_and_the_push(r):
    """Another writer's commit gets to the branch after this machine read it and before it pushes. Git refuses that push and
    the next try starts from the branch as it is then. Three times in one publish: the fourth push lands on top. Before
    each of the four: nothing is published, the program says so and what waits is kept. Once, on a remote that had no such
    branch yet: the second push lands. Nobody's file is lost in any of them (a forced push, in whichever try, erases them and
    says "published"), inside the kit's folders or outside them, and the file that another clone of this very machine wrote
    meanwhile goes on. What another agent of this machine records in the waits is not lost either, nor sent twice."""
    b = Box.of(r)
    b.stand_in()
    b.others_record()
    mine = {k: "%s/%s" % (k, n) for k, n in b.names.items()}
    clone, me = b"- a line of another clone\n", "FixtureAgent <agent@example.invalid>"
    url = r.g(b.w.f.clones[1], "config", "--get", "remote.origin.url").stdout.strip()
    plain = lambda *entries: [("100644", data, name) for name, data in entries]  # noqa: E731
    programs = (
        ("blackbox", "BB: published 1 line(s) to claims-box:blackbox/\n", OFFLINE, "uak: blackbox +1, metrics +1\n",
         plain(("blackbox/%s-90001.md" % DAY, b"- a line of machine 90001\n"), (mine["blackbox"], clone),
               ("metrics/%s-90003.tsv" % DAY, row("other")), ("blackbox/%s-90004.md" % DAY, b"- a line of machine 90004\n"))),
        ("tokens", "TOKENS: published to claims-box:%s\n" % mine["tokens"], "push to claims-box failed: To %s" % url, "uak: tokens %s\n" % b.w.ids[1],
         plain(("tokens/90001.md", b"- rows of machine 90001\n"), ("tokens/90002.md", b"- rows of machine 90002\n"),
               ("blackbox/%s-90003.md" % DAY, b"- its line\n"), ("tokens/90004.md", b"- rows of machine 90004\n"))))
    # Windows: the first schedule, for the time it takes there; the programs run the same lines on every system.
    schedules = [(3, False)] if os.name == "nt" else [(3, False), (1, True)]
    for folder, words, failure, message, others in programs:
        for count, new in schedules:
            what = "%s, %d commit(s) of others%s: " % ("bb" if folder == "blackbox" else folder, count, ", a new branch" if new else "")
            out, theirs, last = race(b, folder, others[:count], new)
            files = b.w.files()
            said(out, words, "", what)
            expect(out.returncode == 0, what + both(out))
            lost = [n for n in theirs if n not in files]
            expect(not lost, "%sit says published, and the files of other machines are gone: %s; %s" % (what, lost, both(out)))
            written = [mine["blackbox"], mine["metrics"]] if folder == "blackbox" else [mine["tokens"]]
            expect(sorted(files) == sorted({*theirs, *written}), what + "the files of both: %s" % sorted(files))
            changed = [n for n in theirs if n not in written and files[n] != theirs[n]]
            expect(not changed, what + "changed: %s" % changed)
            rest = [[l for l in b.git("ls-tree", "-r", at).splitlines() if l.split("\t")[1] not in written] for at in (last, BOX)]
            expect(rest[0] == rest[1], what + "the entries of the others: %s instead of %s" % (rest[1], rest[0]))
            if folder == "blackbox":
                old = clone.decode() if count > 1 else HEAD % mine["blackbox"]
                expect(files[mine["blackbox"]] == old + WAITED.decode(), what + "the day's file goes on: " + files[mine["blackbox"]])
                expect(commands(files[mine["metrics"]]) == ["status"], what + "each row once: " + files[mine["metrics"]])
            else:
                expect(files[mine["tokens"]].count("# Tokens") == 1 and "| 700300 |" in files[mine["tokens"]], what + files[mine["tokens"]])
            made = b.commits(last)
            expect(b.git("rev-parse", BOX + "^") == last and made == [(1, me, me, [], message)], what + "one commit on top of theirs: %s" % made)
            lines, rows = b.recorded()
            expect(len(lines) == count, what + "another agent recorded in %d waits" % len(lines))
            what_waits(b, lines, rows, what)
            tried(b, count + 1, what)
            b.untouched(what)
            if folder == "blackbox" and new:
                the_next_flush_sends_it_once(b, what)
        if os.name != "nt":
            # No try is left without another writer. They get there as soon as the commit is made, so a push that first asks
            # where the branch is (a lease of that) is caught as well.
            what = "%s, a commit of others before each push: " % ("bb" if folder == "blackbox" else folder)
            nothing_got_there(b, folder, *race(b, folder, others, at="commit-tree"), failure, what)
            tried(b, 4, what)
            if folder == "blackbox":
                the_next_flush_sends_it_once(b, what)
    if os.name == "nt":
        return "three commits of others under one publish, bb and tokens (Windows: four, and a new branch, run on Linux and macOS)"
    return "three, four and one commits of others under one publish, bb and tokens"


def a_link_put_between_two_tries_is_refused(r):
    """Each try looks again at what is in the place of its file and of its folder: a link that got there after the first, the
    second or the third is refused as one that was there at the start, not replaced by a file."""
    if os.name == "nt":
        return "not run on Windows, for the time it takes there: the programs run the same lines on Linux and macOS"
    b = Box.of(r)
    b.stand_in()
    b.others_record()
    files = [(tries, folder, "%s/%s" % (folder, name), b.own / name, "file") for tries in (1, 2, 3) for folder, name in b.names.items()]
    folders = [(tries, folder, folder, b.own, "folder") for tries, folder in enumerate(b.names, 1)]
    for tries, folder, path, target, word in files + folders:
        what = "a link in the place of %s after try %d: " % (path, tries)
        landings = [("100644", b"- other\n", "blackbox/other-%d.md" % n) for n in range(1, tries)] + [("120000", os.fsencode(target), path)]
        program = "tokens" if folder == "tokens" else "blackbox"
        out, theirs, last = race(b, program, landings)
        nothing_got_there(b, program, out, theirs, last, "%s on the branch claims-box is a link, not a plain %s: nothing was published; "
                          "remove it from that branch" % (path, word), what)
        expect((b.seen / "push").read_text().split() == [str(tries)], what + "no push after it")
    return "three files after one, two and three tries, three folders after one of them each"


# (the calls of git that fail, what bb says, what tokens says). bb writes two files, so its second call of a command is for the
# second one; {blackbox} is the path of its file.
STORE = "git could not store {tokens}"
FAILED = "fatal: %s fails here\nand a second line\n"
UNREAD = " on the branch claims-box could not be read"
FAILS = [
    ("ls-tree:1", "blackbox" + UNREAD, "tokens" + UNREAD),
    ("ls-tree:2", "{blackbox}" + UNREAD, "{tokens}" + UNREAD),
    ("ls-tree:3", "metrics" + UNREAD, None),
    ("ls-tree:4", "{metrics}" + UNREAD, None),
    ("fetch:1", OFFLINE, "fetch of claims-box failed: fatal: fetch fails here"),
    ("rev-parse:1", OFFLINE, "fetch of claims-box failed: "),
    ("read-tree:1", "git cannot read the files of the branch claims-box", "git cannot read the files of the branch claims-box"),
    ("cat-file:1", OFFLINE, "{tokens}" + UNREAD),
    ("cat-file:2", OFFLINE, None),
    ("hash-object:1", OFFLINE, STORE),
    ("hash-object:2", OFFLINE, None),
    ("update-index:1", OFFLINE, STORE),
    ("update-index:2", OFFLINE, None),
    ("write-tree:1", OFFLINE, "git commit failed"),
    ("rev-parse:2", OFFLINE, "git commit failed"),
    ("commit-tree:1", OFFLINE, "git commit failed"),
    ("push:1 push:2 push:3 push:4", OFFLINE, "push to claims-box failed: fatal: push fails here"),
    # The second try cannot read the branch: it does not go on from what the first one read.
    ("push:1 fetch:2", OFFLINE, "fetch of claims-box failed: fatal: fetch fails here"),
    # A later try that cannot read what is there does not take it for empty: the second of bb, the third of tokens where the
    # row refuses two pushes (tokens reads one file where bb reads two).
    ("push:1 push:2 ls-tree:5", "blackbox" + UNREAD, "tokens" + UNREAD),
    ("push:1 push:2 cat-file:3", OFFLINE, "{tokens}" + UNREAD),
    ("push:1 cat-file:4", OFFLINE, None),
    ("push:1 read-tree:2", "git cannot read the files of the branch claims-box", "git cannot read the files of the branch claims-box"),
]


def a_step_that_fails_publishes_nothing(r):
    """Each command of git that the commit needs fails once, in the first or the second file: nothing is published, the
    branch stays, the lines wait and one line says it. A failure that is passed over publishes a file without its old rows,
    says "published" of nothing, or pushes an empty name, which removes the branch."""
    b = Box.of(r)
    paths = {k: "%s/%s" % (k, n) for k, n in b.names.items()}
    b.publish(1)
    full = b.tip()
    b.stand_in()
    # Windows: one row, for the time it takes there; the programs run the same lines on every system.
    rows = FAILS[:1] if os.name == "nt" else FAILS
    for fails, bb, tokens in rows:
        last = fails.split()[-1].split(":")[0]
        # What git itself writes reaches the person, but where the program has it in its own line or a better one.
        noise = "" if last in ("read-tree", "push") else FAILED % last
        quiet = "" if last == "fetch" else noise
        unread(b, noise, bb.format(**paths), None, fails + ": ", STANDIN_FAILS=fails)
        if tokens is not None:
            unread(b, quiet, None, tokens.format(**paths), fails + ": ", STANDIN_FAILS=fails)
    if os.name == "nt":
        return "one step (Windows: the others run on Linux and macOS)"
    # A file of the program that cannot be written: a folder has its name.
    for name in ("box.md", "ledger.old"):
        unread(b, None, OFFLINE, None, "no %s: " % name, STANDIN_PLANT=name)
    unread(b, None, None, paths["tokens"] + UNREAD, "no box-old: ", STANDIN_PLANT="box-old")
    # The two programs that make the files: one that fails leaves no file with less in it.
    seen = b.seen.as_posix()
    cat = b.program(1, "cat", '#!/bin/sh\ncase "$1" in *uak-blackbox.pending.*) [ -e "%s/cat" ] || { : > "%s/cat"; exit 1; };; esac\n'
                    'exec "%s" "$@"\n' % (seen, seen, resolve_binary("cat")))
    unread(b, "", OFFLINE, None, "cat: ")
    cat.unlink()
    awk = b.program(1, "awk", '#!/bin/sh\nfor a in "$@"; do case "$a" in */ledger.old) exit 1;; esac; done\nexec "%s" "$@"\n' % resolve_binary("awk"))
    unread(b, "", OFFLINE, None, "awk: ")
    awk.unlink()
    # What fails is told to who asks: `add` and the hooks' flush are silent of a remote that does not answer, and lose nothing.
    b.rows.write_bytes(LEDGER)
    for args, words in ((("add", "idea", "it waits"), "BB: recorded (idea)\n"), (("flush", "--quiet"), "")):
        b.fresh()
        said(b.w.bb(1, *args, TMPDIR=str(b.temp), STANDIN_SEEN=b.seen.as_posix(), STANDIN_FAILS="ls-remote:1 push:1 push:2 push:3 push:4"), words, "", "%s: " % args[0])
        lines, rows_left = b.waiting()
        expect(lines.count(b" it waits ") == 1 and rows_left == LEDGER, "%s: what waits: %r %r" % (args[0], lines, rows_left))
    # A push refused once is not told to anybody, and the branch gone meanwhile is begun again with this file alone, once.
    for folder, run in (("metrics", lambda **env: b.publish(1, "metrics", **env)["metrics"]), ("tokens", lambda **env: b.w.tokens(1, 700200, **env))):
        b.git("update-ref", "refs/heads/" + BOX, full)
        b.lines.write_bytes(b"")
        b.fresh()
        out = run(STANDIN_SEEN=b.seen.as_posix(), STANDIN_GONE=str(b.w.f.remote))
        said(out, "TOKENS: published to claims-box:%s\n" % paths["tokens"] if folder == "tokens" else "BB: published 0 line(s) to claims-box:blackbox/\n", "", "gone: ")
        files = b.w.files()
        expect([c[0] for c in b.commits()] == [0] and list(files) == [paths[folder]], "a branch begun again: %s" % sorted(files))
        text = files[paths[folder]]
        expect(text.count("# Tokens") == 1 if folder == "tokens" else commands(text) == ["status"], "begun again, once: " + text)
    # A machine with no file on the branch yet: no push gets through, and that is not said to be done.
    b.git("update-ref", "refs/heads/" + BOX, b.made)
    unread(b, "", OFFLINE, None, "a machine's first file: ", STANDIN_FAILS="push:1 push:2 push:3 push:4")
    # A new branch whose index cannot be made: there is no branch after it either.
    b.git("update-ref", "-d", "refs/heads/" + BOX)
    unread(b, FAILED % "read-tree", OFFLINE, "git read-tree failed", "a new branch: ", STANDIN_FAILS="read-tree:1")
    unread(b, FAILED % "commit-tree", OFFLINE, "git commit failed", "a new branch: ", STANDIN_FAILS="commit-tree:1")
    unread(b, "", OFFLINE, "push to claims-box failed: fatal: push fails here", "a new branch: ", STANDIN_FAILS="push:1 push:2 push:3 push:4")
    # An installation without the library.
    lib = Path(b.w.f.clones[1]) / ".uak/bin/lib/box.sh"
    lib.rename(lib.with_name("gone"))
    try:
        unread(b, None, OFFLINE, "lib/box.sh is missing: run the kit's installer again with --update", "no box.sh: ", BOX_WHY="")
    finally:
        lib.with_name("gone").rename(lib)
    return "%d failures of git, 10 others" % len(rows)


def published_is_said_of_a_push_only(r):
    """The file holds the minute it was made: published again in that minute it is the same file, nothing is pushed, and the
    line says so. The hooks' publish says nothing in both."""
    b = Box.of(r)
    name = "claims-box:tokens/%s.md" % b.w.ids[1]
    # The transcript adds rows by its number of tokens: the same number is the same message again.
    said(b.publish(1, "tokens")["tokens"], "TOKENS: published to %s\n" % name, "", "the first: ")
    tip = b.tip()
    said(b.publish(1, "tokens")["tokens"], "TOKENS: published to %s before, by an earlier push: the file is the same, so nothing was pushed now\n" % name,
         "", "the same: ")
    expect(b.tip() == tip, "the same file was pushed")
    for reads, moves in ((700001, False), (800000, True)):
        out = b.w.tokens(1, reads, "--quiet", TMPDIR=str(b.temp))
        expect(out.stdout + out.stderr == "" and (b.tip() != tip) == moves, "--quiet, a new file %s: %s" % (moves, both(out)))
    b.untouched("same: ")
    return "the same file is not pushed, --quiet is silent"


TESTS = [an_honest_branch_gets_what_it_got, published_is_said_of_a_push_only, a_second_try_loses_nothing,
         others_push_between_the_fetch_and_the_push, a_link_put_between_two_tries_is_refused, no_other_entry_is_taken_for_a_folder_or_a_file,
         nothing_is_written_through_a_link, a_step_that_fails_publishes_nothing]


SCRATCH = []  # the folder of this run


def ended(signum, frame):
    """TERM or INT (a limit of time, Ctrl-C): what runs is ended with its children and the folder is removed here, also when
    the signal comes while main removes it. Why: a run cut by `timeout` left 458 MB. A second signal (timeout sends one to
    the group too) cuts nothing."""
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, signal.SIG_IGN)
    while frame:
        proc = frame.f_locals.get("proc")  # run_tree of test_hack, whose child has a session of its own
        if isinstance(proc, subprocess.Popen) and proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
                proc.wait()
            else:  # not proc.wait(): the wait this signal cut may hold the lock of Popen, and it never ended (1 run in 33)
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                    os.waitpid(proc.pid, 0)
                except (ProcessLookupError, ChildProcessError):
                    pass  # it had ended, or it was waited for already
        frame = frame.f_back
    for folder in SCRATCH:
        remove_tree(folder)
    raise SystemExit(128 + signum)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, ended)
    fails, tmp = 0, tempfile.mkdtemp(prefix="uak-box-links-")
    SCRATCH.append(tmp)
    try:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    finally:
        remove_tree(tmp)
    print("BOX_BRANCH_LINKS_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
