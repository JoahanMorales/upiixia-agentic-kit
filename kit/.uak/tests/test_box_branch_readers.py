#!/usr/bin/env python3
"""UAK-444: the dashboard's reader (dash.snapshot), the digest's token line and the harvest read the black box, the
ledger rows and the token rows from the branch `claims-box` and from `claims`.
ONE fixture, a local bare remote made by hand (it does not wait for UAK-443's writers): claims holds day 1, claims-box
holds day 2, files are on both (a black box or ledger file is read whole: the longer copy when one begins with the
other, else the older copy's lines and then the newer one's; a token file: the newer one, by its own `updated` stamp,
else by the commit, looked for in at most 50 commits), and claims-box also carries what no
reader may take from it (a task record, a symlink, odd names) and hostile lines (ESC, 100,000 characters, bytes that
are not UTF-8, a row of another record type). The three readers must count the same lines.
Real Git, no network; `gh` is a stand-in that answers from the bare remote; git calls are counted through a recorder
(dash) and a shim on PATH (digest). The dashboard watcher and the setup page are never started.
Round 2 (the review's security reject): the last step of the fixture makes claims hold links (a file, a dangling one, a
folder) that point at files in this test's own temp dir, outside the fixture, a folder where the box branch holds a
file, a file where it holds a folder, and names of 300 characters: no reader writes or reads through any of them."""
import argparse
import base64
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

REPO = Path(__file__).resolve().parents[3]
ESC = "\x1b"
COLS = "task | harness | model | scope | sessions | input | cache_write | cache_read | output | step"


def bb(day, n, what):
    return "- %sT10:%02dZ | v7.0 | claude | sprint | auto | error | uak claim | %s | fix: -" % (day, n, what)


def tokens(machine, rows, updated="2026-12-02T10:00Z"):
    return ("# Tokens · machine %s · updated %s · last 7 days\n\nRoot: /x\n%s\n\n" % (machine, updated, COLS)
            + "".join("- %s | claude | opus | task | 1 | %d | 0 | 0 | 0 | -\n" % r for r in rows))


D1 = [bb("2026-12-01", 1, "day one a"), bb("2026-12-01", 2, "day one b")]
D2 = [bb("2026-12-02", 1, "day two a"), bb("2026-12-02", 2, "day two b")]
NEW2 = [bb("2026-12-02", 3, "fresh a"), bb("2026-12-02", 4, "fresh b"), bb("2026-12-02", 5, "fresh c")]
STALE2 = [bb("2026-12-02", 9, "stale on claims")]
NEW3 = [bb("2026-12-03", 1, "newer on claims")]
STALE3 = [bb("2026-12-03", 9, "stale on the box")]
HOSTILE = [bb("2026-12-02", 6, "red %s[31malert%s]0;title\x07" % (ESC, ESC)),
           "- " + "A" * 100000,
           "- HACK-001 | claude | opus | task | 1 | 999000000 | 0 | 0 | 0 | -",
           "State: INTEGRATED"]
# One machine and day on both branches (round 2). MORNING stayed on claims the day the machine moved to claims-box and
# AFTERNOON went to the box: all 7 are read. GROWN: the box copy begins with every line of the claims copy: the longer one.
MORNING = [bb("2026-12-05", n, "morning %d" % n) for n in range(1, 6)]
AFTERNOON = [bb("2026-12-05", n, "afternoon %d" % n) for n in range(6, 8)]
GROWN = [bb("2026-12-06", n, "grown %d" % n) for n in range(1, 6)]
# What every reader must end with: day 1 (claims), day 2 (claims-box), and every line of each file on both, once.
WANT = D1 + D2 + NEW2 + NEW3 + STALE2 + STALE3 + MORNING + AFTERNOON + GROWN + [HOSTILE[0]]
LONG = "n" * 297  # with its ending: a name of 300 characters or more
MID = "m" * 217  # with its ending: 220 characters or more, a name most systems can hold and the readers do not take
CLAIMS_1 = {"blackbox/2026-12-01-11111.md": "\n".join(D1) + "\n", "blackbox/2026-12-02-11111.md": "\n".join(STALE2) + "\n",
            "metrics/2026-12-01-11111.tsv": "1000000\tdayonecmd\t-\t0\t-\t5\tagent-1\ttest\n",
            "tokens/mac-a.md": tokens("mac-a", [("HACK-001", 1000000)]), "tokens/mac-c.md": tokens("mac-c", [("main", 64000000)]),
            "blackbox/2026-12-05-44444.md": "\n".join(MORNING) + "\n", "blackbox/2026-12-06-44444.md": "\n".join(GROWN[:3]) + "\n",
            "metrics/2026-12-05-44444.tsv": "1300000\tmorningcmd\t-\t0\t-\t5\tagent-1\ttest\n",
            # Committed first, and its own stamp is the later one: the file's word wins over the commit's date.
            "tokens/mac-f.md": tokens("mac-f", [("HACK-011", 300000)], "2026-12-02T12:00Z")}
BOX = {"blackbox/2026-12-02-11111.md": "\n".join(NEW2) + "\n", "blackbox/2026-12-03-33333.md": "\n".join(STALE3) + "\n",
       "blackbox/2026-12-02-22222.md": b"\n".join([l.encode() for l in D2 + HOSTILE] + [b"- bad \xff\xfe bytes", b""]),
       "metrics/2026-12-02-22222.tsv": "1086400\tdaytwocmd\t-\t0\t-\t5\tagent-1\ttest\n",
       "tokens/mac-b.md": tokens("mac-b", [("HACK-002", 2000000)]), "tokens/mac-d.md": tokens("mac-d", [("main", 128000000)]),
       "tokens/mac-c.md": tokens("mac-c", [("HACK-003", 4000000), ("T%s[31mX" % ESC + "B" * 300, 16000000)]),
       "blackbox/2026-12-05-44444.md": "\n".join(AFTERNOON) + "\n", "blackbox/2026-12-06-44444.md": "\n".join(GROWN) + "\n",
       "metrics/2026-12-05-44444.tsv": "1320000\tafternooncmd\t-\t0\t-\t5\tagent-1\ttest\n",
       "tokens/mac-e.md": tokens("mac-e", [("HACK-012", 500000)], "2026-12-02T11:00Z"),
       "tokens/mac-f.md": tokens("mac-f", [("main", 1024000000)], "2026-12-02T09:00Z"),
       # Nothing below may reach a reader: other folders, names with `..` or odd characters, deeper paths.
       "tasks/HACK-001.md": "ID: HACK-001\nState: INTEGRATED\n", "inbox/log.md": "- 1 | 1 | x | all | note | - | planted\n",
       "tokens/a..b.md": tokens("evil", [("HACK-666", 512000000)]), "tokens/sub/deep.md": tokens("deep", [("HACK-667", 512000000)]),
       "blackbox/2026-12-02-4 4.md": bb("2026-12-02", 7, "odd name") + "\n", "blackbox/..hid.md": bb("2026-12-02", 8, "dots") + "\n"}
CLAIMS_2 = {"blackbox/2026-12-03-33333.md": "\n".join(NEW3) + "\n", "tokens/mac-d.md": tokens("mac-d", [("HACK-004", 8000000)]),
            # Committed last, and its own stamp is the earlier one: the box copy (11:00) is read.
            "tokens/mac-e.md": tokens("mac-e", [("main", 256000000)], "2026-12-02T09:00Z")}
EXPORT = "# exported\n" + D1[0] + "\n" + D2[0] + "\n"  # the old place (.uak/BLACKBOX.md): lines the branches hold too
DRIVER = r'''
import base64, json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import dash
calls, real, fail = [], dash.run_git, os.environ.get("T_FAIL", "")
def rec(*args, cwd=None, input=None):
    calls.append(list(args))
    if fail and fail in " ".join(args):
        return subprocess.CompletedProcess(args, 128, b"", b"fatal: \x1b[31mboom\x1b[0m unable to access\n")
    return real(*args, cwd=cwd, input=input)
dash.run_git = rec
out = {"error": None, "files": {}}
t0 = time.monotonic()
try:
    c, backlog = dash.snapshot(sys.argv[2])
    out["seconds"] = time.monotonic() - t0
    for p in sorted(Path(c).rglob("*")):
        if p.is_symlink():
            out["files"][p.relative_to(c).as_posix()] = "SYMLINK"
        elif p.is_file():
            out["files"][p.relative_to(c).as_posix()] = base64.b64encode(p.read_bytes()).decode()
except RuntimeError as exc:
    out["error"] = str(exc)
out["calls"] = calls
print(json.dumps(out))
'''


class World:
    """The one fixture, grown in steps: claims only → claims and claims-box."""

    def __init__(self, r):
        self.r, self.f = r, r.fixture("box-readers", count=1)
        self.f.claim(0, "HACK-001")
        self.work = r.scratch / "box-work"
        r.g(r.scratch, "clone", "-q", self.f.remote, self.work)
        for k, v in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"), ("core.symlinks", "true")):
            r.g(self.work, "config", k, v)
        (r.scratch / "driver.py").write_text(DRIVER, encoding="utf-8")
        (self.f.seed / ".uak/BLACKBOX.md").write_text(EXPORT, encoding="utf-8")
        r.g(self.f.seed, "add", "-f", ".uak/BLACKBOX.md")
        r.g(self.f.seed, "commit", "-q", "-m", "export")
        r.g(self.f.seed, "push", "-q", "origin", "main")
        r.g(self.f.clones[0], "fetch", "-q", "origin")
        self.commit("claims", CLAIMS_1, 1000)
        self.has_box = False
        shim = r.scratch / "gitshim"
        shim.mkdir()
        (shim / "git").write_text('#!/usr/bin/env bash\nprintf "%%s\\n" "$*" >> "$UAK_T_GITLOG"\n'
                                    # The folder the digest is printed from, as it is when git writes into it: its mode and its place.
                                    'case "$*" in *checkout-index*) ls -ld "$2/../digest-view" 2>/dev/null | sed "s/^/LS /" >> "$UAK_T_GITLOG";; esac\n'
                                    'case "${UAK_T_GITFAIL:-}:$*" in ?*:*" fetch "*claims-box*) printf "fatal: \\033[31munable to access\\033[0m the remote\\n" >&2; exit 128;; esac\n'
                                    'exec "%s" "$@"\n' % Path(r.git).as_posix(), encoding="utf-8")
        (shim / "git").chmod(0o755)
        self.shim = shim

    def commit(self, branch, files, when, link=False, raw=(), drop=()):
        r, w = self.r, self.work
        if r.g(w, "ls-remote", "--heads", "origin", branch).stdout.strip():
            r.g(w, "fetch", "-q", "origin", branch)
            r.g(w, "checkout", "-q", "-f", "-B", branch, "FETCH_HEAD")
        else:
            r.g(w, "checkout", "-q", "--orphan", branch)
            r.g(w, "rm", "-rfq", "--ignore-unmatch", ".")
        for rel, text in files.items():
            (w / rel).parent.mkdir(parents=True, exist_ok=True)
            (w / rel).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        r.g(w, "add", "-A", ".")
        if link:  # a symlink on the branch, written as a tree entry (no symlink is made on this machine: Windows)
            r.g(w, "update-index", "--add", "--cacheinfo", "120000,%s,blackbox/2026-12-02-55555.md" % self.blob("../tasks/HACK-001.md"))
        for rel in drop:
            r.g(w, "rm", "-rfq", "--ignore-unmatch", rel)
        for mode, rel, text in raw:  # tree entries no checkout of this machine could hold: a link, a name of 300 characters
            r.g(w, "update-index", "--add", "--cacheinfo", "%s,%s,%s" % (mode, self.blob(text), rel))
        date = "%d +0000" % (1700000000 + when)
        r.run([r.git, "commit", "-q", "-m", "fixture " + branch], cwd=w, env={"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date})
        r.g(w, "push", "-q", "origin", "HEAD:refs/heads/" + branch)

    def blob(self, text):
        p = subprocess.run([self.r.git, "hash-object", "-w", "--stdin"], cwd=str(self.work), input=text.encode(), capture_output=True, env=self.r.env)
        return p.stdout.decode().strip()

    def add_box(self):
        if not self.has_box:
            self.commit("claims-box", BOX, 2000, link=True)
            self.commit("claims", CLAIMS_2, 3000)
            self.has_box = True

    def add_filler(self):
        """49 more commits on claims (one git process makes them): the commit that last wrote tokens/mac-d.md on claims
        is now the 50th from the tip, the edge of a history of 50 commits: it dates nothing (at the edge of a shallow
        history every file looks written by that commit)."""
        self.add_box()
        if getattr(self, "has_filler", False):
            return
        r, w = self.r, self.work
        r.g(w, "fetch", "-q", "origin", "claims")
        parent = r.g(w, "rev-parse", "FETCH_HEAD").stdout.strip()
        stream = []
        for i in range(1, 50):
            body = "filler %d\n" % i
            stream.append("commit refs/heads/filler\nmark :%d\ncommitter Fixture <fixture@example.invalid> %d +0000\ndata 7\nfiller\n\nfrom %s\n"
                          "M 100644 inline filler/f.md\ndata %d\n%s\n" % (i, 1700003100 + i, parent, len(body), body))
            parent = ":%d" % i
        p = subprocess.run([r.git, "fast-import", "--quiet", "--force"], cwd=str(w), input="".join(stream).encode(), capture_output=True, env=r.env)
        expect(p.returncode == 0, "fast-import of the filler commits failed: %s" % p.stderr.decode("utf-8", "replace")[-300:])
        r.g(w, "push", "-q", "origin", "refs/heads/filler:refs/heads/claims")
        self.has_filler = True

    def add_hostile(self):
        """The last step (no commit follows it): claims holds links and clashing names, claims-box the same names as plain files."""
        self.add_filler()
        if getattr(self, "outside", None):
            return self.outside
        out = self.r.scratch / "outside"  # in this test's temp dir, outside every checkout of the fixture
        (out / "plant").mkdir(parents=True)
        (out / "secret.md").write_text(tokens("leak", [("LEAK-001", 4096000000)], "2026-12-30T00:00Z"), encoding="utf-8")
        (out / "lonely.md").write_text(tokens("leak2", [("LEAK-002", 8192000000)], "2026-12-30T00:00Z"), encoding="utf-8")
        (out / "plant" / "2026-12-09-99999.md").write_text(bb("2026-12-09", 1, "LEAK through a folder") + "\n", encoding="utf-8")
        self.before = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
        self.commit("claims-box", {"tokens/evil.md": tokens("evil", [("EVILBOX", 2048000000)]), "tokens/dangling.md": tokens("dangling", [("HACK-015", 300000)]),
                                   "tokens/d.md": tokens("d", [("DFILE", 8192000000)]), "blackbox/2026-12-08-88888.md": bb("2026-12-08", 1, "box day eight") + "\n"}, 5000,
                    raw=[("100644", "tokens/%s.md" % LONG, tokens("long", [("LONGNAME", 16384000000)])),
                         ("100644", "blackbox/%s.md" % LONG, bb("2026-12-08", 2, "LONGNAME line") + "\n"),
                         ("100644", "metrics/%s.tsv" % LONG, "1400000\tlongnamecmd\t-\t0\t-\t5\tagent-1\ttest\n"),
                         ("100644", "tokens/%s.md" % MID, tokens("mid", [("MIDNAME", 16384000000)])),
                         ("100644", "blackbox/%s.md" % MID, bb("2026-12-08", 3, "MIDNAME line") + "\n"),
                         ("100644", "metrics/%s.tsv" % MID, "1400000\tmidnamecmd\t-\t0\t-\t5\tagent-1\ttest\n")])
        self.commit("claims", {"tokens/d.md/inner.md": "a folder where claims-box holds a file\n"}, 5001, drop=["blackbox", "metrics"],
                    raw=[("120000", "tokens/evil.md", (out / "secret.md").as_posix()), ("120000", "tokens/lonely.md", (out / "lonely.md").as_posix()),
                         ("120000", "tokens/dangling.md", (out / "created.md").as_posix()), ("120000", "blackbox", (out / "plant").as_posix()),
                         ("100644", "metrics", "a file where claims-box holds a folder\n")])
        self.outside = out
        return out

    def outside_untouched(self, who):
        out = self.outside
        now = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
        expect(now == self.before, "%s wrote outside the fixture, through a link that claims holds: %s" % (
            who, sorted(k for k in set(now) | set(self.before) if now.get(k) != self.before.get(k))))

    def snap(self, fail="", root=None):
        out = self.r.run(["python3" if not hasattr(self.r, "python") else self.r.python, str(self.r.scratch / "driver.py"),
                          str(self.r.package / ".uak/bin/lib"), str(root or self.f.clones[0])],
                         env={"T_FAIL": fail, "UAK_REMOTE": "origin"}, allowed=None)
        expect(out.returncode == 0 and "Traceback" not in out.stderr, "the snapshot driver failed: " + out.stderr[-600:])
        data = json.loads(out.stdout)
        data["files"] = {k: (v if v == "SYMLINK" else base64.b64decode(v)) for k, v in data["files"].items()}
        return data

    def digest(self, allowed=(0,), fail=""):
        log = self.r.scratch / "gitlog"
        log.write_text("", encoding="utf-8")
        script = ('d=$1; shift; ! command -v cygpath >/dev/null 2>&1 || d=$(cygpath -u "$d"); PATH="$d:$PATH"; export PATH; exec "$@"')
        out = self.r.run([self.r.bash, "-c", script, "_", self.shim.as_posix(), "bash", ".uak/bin/uak", "digest", "--full"],
                         cwd=self.f.worktrees[0], allowed=allowed,
                         env={"UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_NOW": "1000060",
                              "UAK_DEDUPE": "off", "UAK_T_GITLOG": log.as_posix(), "UAK_T_GITFAIL": fail, "UAK_BLACKBOX": "off"})
        lines = [l for l in log.read_text(encoding="utf-8", errors="replace").splitlines() if l]
        self.ls = [l for l in lines if l.startswith("LS ")]
        return out, [l for l in lines if not l.startswith("LS ")]

    def gh(self, mod):
        """A stand-in for the module's gh(): the GitHub API's answers, read from the bare remote."""
        calls, remote, git = [], str(self.f.remote), self.r.git

        def g(*a):
            return subprocess.run([git, "-C", remote, *a], capture_output=True, env=self.r.env)

        def fake(*args):
            calls.append(args)
            url, _, query = args[1].partition("?")
            q = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
            m = re.match(r"repos/o/r/(contents|commits)/?(.*)$", url)
            if args[0] != "api" or not m:
                return ""
            if m.group(1) == "commits":
                p = g("log", "-1", "--format=%ct", q["sha"], "--", q["path"])
                t = p.stdout.decode().strip()
                return json.dumps([{"commit": {"committer": {"date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(t)))}}}] if t else [])
            ref, path = q.get("ref", "main"), m.group(2)
            kind = g("cat-file", "-t", "%s:%s" % (ref, path)).stdout.decode().strip()
            if kind == "blob" and g("ls-tree", ref, "--", path).stdout.startswith(b"120000"):
                return json.dumps({"type": "symlink", "name": path.rsplit("/", 1)[-1], "path": path, "target": "elsewhere"})
            if kind == "blob":
                return json.dumps({"content": base64.b64encode(g("cat-file", "blob", "%s:%s" % (ref, path)).stdout).decode()})
            if kind == "tree":
                rows = g("ls-tree", "-z", "%s:%s" % (ref, path)).stdout.decode("utf-8", "replace").split("\0")
                items = []
                for row in rows:
                    if "\t" in row:
                        meta, name = row.split("\t", 1)
                        mode, typ = meta.split()[:2]
                        items.append({"type": "symlink" if mode == "120000" else "dir" if typ == "tree" else "file", "name": name, "path": path + "/" + name})
                return json.dumps(items + [{"type": "file", "name": "../../x.md", "path": "blackbox/../../x.md"}])
            mod.GH_ERROR = "gh: Not Found (HTTP 404)"
            return ""
        mod.gh = fake
        return calls


def harvest():
    p = REPO / "scripts" / "blackbox_harvest.py"
    if not p.is_file():
        return None
    spec = importlib.util.spec_from_file_location("blackbox_harvest_box", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def clean(line):
    """A line as the harvest keeps it: no control character goes into a report."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", "?", line)


def box_lines(files):
    """The black box lines of a snapshot, as text (bytes that are not UTF-8 replaced, as every reader does)."""
    out = []
    for rel, data in sorted(files.items()):
        if rel.startswith("blackbox/") and data != "SYMLINK":
            out += [l for l in data.decode("utf-8", "replace").split("\n") if l.startswith("- ")]
    return out


def token_sum(files):
    total, hosts = 0, set()
    for rel, data in files.items():
        if rel.startswith("tokens/") and data != "SYMLINK":
            hosts.add(rel[7:-3])
            for l in data.decode("utf-8", "replace").split("\n"):
                p = l[2:].split(" | ") if l.startswith("- ") else []
                total += sum(int(x) for x in p[5:9] if x.isdigit()) if len(p) >= 9 else 0
    return total, hosts


def tokens_line(out):
    lines = [l for l in out.stdout.splitlines() if l.startswith("Tokens: ")]
    return lines[0] if lines else ""


def no_box_branch_is_no_error(w):
    """Before claims-box exists: every reader answers from claims alone, with no error and no word about the branch."""
    expect(not w.has_box, "this case runs first, before the fixture gains claims-box")
    s = w.snap()
    expect(s["error"] is None, "snapshot failed without claims-box: %s" % s["error"])
    expect(sorted(k for k in s["files"] if k.startswith("blackbox/")) == sorted(k for k in CLAIMS_1 if k.startswith("blackbox/")),
           "snapshot without claims-box must hold the claims files: %s" % sorted(s["files"])[:12])
    expect(not any("dash-box" in " ".join(c) for c in s["calls"]), "no fetch of a branch that does not exist: %s" % s["calls"])
    out, log = w.digest()
    expect("Tokens: 65.3M" in tokens_line(out), "the digest's token line from claims alone: %r" % tokens_line(out))
    expect("claims-box" not in out.stdout + out.stderr, "a missing claims-box is no error, and is not mentioned: " + (out.stdout + out.stderr)[-400:])
    mod = harvest()
    w.gh(mod)
    import contextlib, io
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        best = mod.kit_lines("o/r")
    expect(sorted(best) == sorted(D1 + STALE2 + [D2[0]] + MORNING + GROWN[:3]) and err.getvalue() == "",
           "harvest without claims-box: %s · stderr %r" % (sorted(best), err.getvalue()))
    return "claims alone: snapshot, digest and harvest answer, none names claims-box"


def dash_snapshot_joins_both_branches(w):
    w.add_box()
    s = w.snap()
    expect(s["error"] is None, "snapshot failed: %s" % s["error"])
    files = s["files"]
    lines = box_lines(files)
    for l in WANT:
        expect(lines.count(l) == 1, "the snapshot must hold this line once, it holds it %d times: %s" % (lines.count(l), l[:80]))
    # A file on both whose copies share no beginning: the older commit's lines first, then the newer one's (round 2).
    whole = files["blackbox/2026-12-05-44444.md"].decode().split("\n")
    expect([l for l in whole if l] == MORNING + AFTERNOON, "5 morning lines on claims and 2 afternoon lines on claims-box are 7 lines, the older copy first: %s" % [l[-12:] for l in whole])
    expect([l for l in files["blackbox/2026-12-02-11111.md"].decode().split("\n") if l] == STALE2 + NEW2, "the claims copy is the older commit here: its line comes first")
    expect([l for l in files["blackbox/2026-12-03-33333.md"].decode().split("\n") if l] == STALE3 + NEW3, "the box copy is the older commit here: its line comes first")
    expect([l for l in files["blackbox/2026-12-06-44444.md"].decode().split("\n") if l] == GROWN, "a copy that begins with the other one is read alone, no line twice")
    rows = files["metrics/2026-12-05-44444.tsv"].decode()
    expect(rows.index("morningcmd") < rows.index("afternooncmd") and rows.count("\n") == 2, "a ledger file on both branches is read whole too: %r" % rows)
    expect("daytwocmd" in files.get("metrics/2026-12-02-22222.tsv", b"").decode() and "dayonecmd" in files.get("metrics/2026-12-01-11111.tsv", b"").decode(),
           "the ledger rows of both days: %s" % sorted(k for k in files if k.startswith("metrics/")))
    expect(sorted(k for k in files if k.startswith("tokens/")) == ["tokens/mac-%s.md" % x for x in "abcdef"],
           "token files of both branches, and no file with an odd name: %s" % sorted(k for k in files if k.startswith("tokens/")))
    expect(b"HACK-003" in files["tokens/mac-c.md"] and b"- main |" not in files["tokens/mac-c.md"], "tokens/mac-c.md: the newer file (claims-box) wins")
    expect(b"HACK-004" in files["tokens/mac-d.md"] and b"- main |" not in files["tokens/mac-d.md"], "tokens/mac-d.md: the newer file (claims) wins")
    # The file's own `updated` stamp is asked first: it wins over the commit's date, each way.
    expect(b"HACK-012" in files["tokens/mac-e.md"] and b"- main |" not in files["tokens/mac-e.md"], "tokens/mac-e.md: the box copy says 11:00, the claims copy 09:00 (committed last)")
    expect(b"HACK-011" in files["tokens/mac-f.md"] and b"- main |" not in files["tokens/mac-f.md"], "tokens/mac-f.md: the claims copy says 12:00, the box copy 09:00")
    # claims-box holds only the black box, the ledger and the tokens: nothing else of it reaches the snapshot.
    expect(b"State: CLAIMED" in files.get("tasks/HACK-001.md", b""), "a task record on claims-box must not replace the one on claims: %r" % files.get("tasks/HACK-001.md"))
    expect(b"planted" not in files.get("inbox/log.md", b""), "inbox/ of claims-box must not be laid")
    odd = [k for k in files if files[k] == "SYMLINK" or ".." in k or " " in k or k.startswith("tokens/sub") or k.endswith("55555.md")]
    expect(not odd, "a symlink, a name with `..`, a space or a deeper path of claims-box was laid: %s" % odd)
    # `uak metrics --json` reads through dash.snapshot: both days' ledger rows, and JSON that parses with the hostile lines in.
    out = w.r.run([w.r.bash, ".uak/bin/uak", "metrics", "--json"], cwd=w.f.worktrees[0], allowed=None,
                  env={"UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_NOW": "1100000", "UAK_BLACKBOX": "off"})
    expect(out.returncode == 0 and "Traceback" not in out.stderr, "uak metrics --json failed: " + (out.stdout + out.stderr)[-500:])
    data = json.loads(out.stdout)
    text = json.dumps(data)
    expect("dayonecmd" in text and "daytwocmd" in text, "metrics --json must count the ledger rows of both days: " + text[:600])
    expect("morningcmd" in text and "afternooncmd" in text, "metrics --json must count both copies of a ledger file on both branches: " + text[:600])
    expect(ESC not in out.stdout, "metrics --json printed a raw ESC")
    return "snapshot holds %d black box lines of both branches; metrics --json has both days" % len(lines)


def digest_tokens_read_both(w):
    w.add_box()
    out, log = w.digest()
    line = tokens_line(out)
    # mac-a 1M (claims) + mac-b 2M (box) + mac-c 20M (box, newer than the 64M on claims) + mac-d 8M (claims, newer
    # than the 128M on the box) + mac-e 0.5M (box: its stamp is later, though claims was committed last) + mac-f 0.3M
    # (claims: its stamp is later) = 31.8M; never both copies of a file, never the older one.
    expect("Tokens: 31.8M" in line, "the token line must join both branches, the newer file of mac-c winning: %r" % line)
    # The top task's name was written by another machine: it is shown without its control characters.
    expect("top task T[31mXBBB" in line and "B 16.0M" in line, "the top task, a hostile name of claims-box, cleaned: %r" % line[:120])
    # Machines: mac-a … mac-f published; 11111, 22222, 33333 and 44444 have a black box file only (one of them on claims-box only).
    expect("from 6 of 10 machines" in line, "machines are counted over both branches: %r" % line)
    fetches = [l for l in log if l.split()[:1] == ["fetch"] or " fetch " in " " + l]
    box = [l for l in fetches if "claims-box" in l]
    expect(len(box) == 2 and len(fetches) == 3, "the digest fetches claims-box once (once more to date a file on both whose stamps do not tell): %s" % fetches)
    depths = [int(x) for l in fetches for x in re.findall(r"--depth[ =](\d+)", l)]
    expect(len(depths) == 3 and max(depths) <= 50, "every fetch of the digest is bounded, the deepening at 50 commits: %s" % fetches)
    # What the digest takes from claims-box is laid in a folder of its own beside the checkout of claims, open to this user only.
    expect(len(w.ls) == 1 and (os.name == "nt" or w.ls[0].startswith("LS drwx------")), "the digest's own folder, mode 700, beside the checkout: %s" % w.ls)
    expect(not any("ls-remote" in l for l in log), "the digest asks the remote nothing else: %s" % [l for l in log if "ls-remote" in l])
    expect(ESC not in out.stdout and "\x07" not in out.stdout, "the digest printed a raw control character")
    return line[:70]


def harvest_reads_both(w):
    w.add_box()
    mod = harvest()
    calls = w.gh(mod)
    best = mod.kit_lines("o/r")
    for l in map(clean, WANT):
        expect(best.get(l) == 1, "harvest must count this line once, it counts %s: %s" % (best.get(l), l[:80]))
    extra = sorted(set(best) - set(map(clean, WANT)))
    expect(not extra, "harvest counts lines no other reader has: %s" % [e[:80] for e in extra])
    expect(not any(re.search(r"[\x00-\x1f\x7f-\x9f]", l) for l in best), "harvest kept a raw control character of a line")
    asked = [c[1] for c in calls if c[0] == "api"]
    expect(any("ref=claims-box" in u for u in asked) and any("ref=claims" in u and "claims-box" not in u for u in asked), "both branches are asked: %s" % asked[:6])
    expect(not any(".." in u for u in asked), "a name with `..` from the API was followed: %s" % [u for u in asked if ".." in u])
    return "%d lines, each once, over claims, claims-box and the exported file" % sum(best.values())


def three_readers_agree(w):
    """The same fixture, three readers: the same black box lines, the same token total, the same machines."""
    w.add_box()
    s = w.snap()
    mod = harvest()
    w.gh(mod)
    best = mod.kit_lines("o/r")
    snap_lines = [clean(l.strip()) for l in box_lines(s["files"]) if len(l) <= 4000 and mod.LINE.match(l.strip())]
    expect(sorted(snap_lines) == sorted(best.elements()), "snapshot and harvest differ: only snapshot %s · only harvest %s" % (
        sorted(set(snap_lines) - set(best))[:3], sorted(set(best) - set(snap_lines))[:3]))
    total, hosts = token_sum(s["files"])
    out, _ = w.digest()
    line = tokens_line(out)
    expect("Tokens: %.1fM" % (total / 1e6) in line, "digest says %r, the snapshot's token files add up to %d" % (line, total))
    machines = hosts | {k[:-3].rsplit("-", 1)[1] for k in s["files"] if k.startswith("blackbox/")}
    expect("from %d of %d machines" % (len(hosts), len(machines)) in line, "digest machines %r, snapshot %d of %d" % (line, len(hosts), len(machines)))
    return "%d lines · %d tokens · %d machines in all three" % (len(snap_lines), total, len(machines))


def unreadable_branch_is_said(w):
    """A branch that cannot be read is an error of one line (no traceback, no hang, no zero shown as if nothing had happened)."""
    w.add_box()
    for what in ("ls-remote", "refs/uak/dash-box", "archive refs/uak/dash-box"):
        s = w.snap(fail=what)
        expect(s["error"] and "\n" not in s["error"].strip() and ESC not in s["error"] and len(s["error"]) < 500,
               "a failed `%s` must be one clean line of error, got %r with %d files" % (what, s["error"], len(s["files"])))
    expect("claims-box" in w.snap(fail="archive refs/uak/dash-box")["error"], "the error names the branch")
    out, _ = w.digest(allowed=None, fail="yes")
    expect(out.returncode == 0 and "Traceback" not in out.stderr, "the digest must still answer: " + (out.stdout + out.stderr)[-400:])
    said = [l for l in out.stdout.splitlines() if "claims-box" in l]
    expect(len(said) == 1 and "could not be read" in said[0] and "unable to access" in said[0] and ESC not in said[0] and len(said[0]) < 500,
           "the digest must say in one clean line that claims-box could not be read: %s" % (said or out.stdout[-300:]))
    expect("Tokens: 329.3M" in tokens_line(out), "…and still count claims: %r" % tokens_line(out))
    mod = harvest()
    w.gh(mod)
    inner = mod.gh

    def offline(*args):
        if "ref=claims-box" in args[1]:
            mod.GH_ERROR = "gh: %s[31mconnection refused" % ESC
            return ""
        return inner(*args)
    mod.gh = offline
    import contextlib, io
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        best = mod.kit_lines("o/r")
    e = err.getvalue()
    expect("claims-box" in e and "connection refused" in e and ESC not in e and e.count("\n") == 1, "harvest must say once, cleanly, that claims-box could not be read: %r" % e)
    expect(D1[0] in best, "…and still count claims")
    return "snapshot: one line of RuntimeError · digest and harvest: one line, claims still counted"


def snapshot_cost_does_not_grow_per_line(w):
    """git processes of one snapshot with 0, 30 and 3,000 more black box lines on claims-box: the same number."""
    w.add_box()
    counts, secs = [], []
    for i, n in enumerate((0, 30, 3000)):
        if n:
            w.commit("claims-box", {"blackbox/2026-12-0%d-77777.md" % (4 + i): "".join(bb("2026-12-04", k % 60, "bulk %d %d" % (n, k)) + "\n" for k in range(n))}, 4000 + i)
        s = w.snap()
        expect(s["error"] is None, "snapshot failed: %s" % s["error"])
        counts.append(len(s["calls"]))
        secs.append(s["seconds"])
        nets = [c for c in s["calls"] if c[0] in ("fetch", "ls-remote")]
        expect(len(nets) == 3, "one fetch of the base, one ls-remote, one fetch of both branches: %s" % nets)
    expect(len(set(counts)) == 1 and counts[0] <= 8, "git processes of a snapshot must not grow with the lines: %s" % counts)
    expect(secs[2] < max(2.0, secs[0] * 20), "3,000 lines made the snapshot far slower: %s" % ["%.2f" % x for x in secs])
    WANT_BULK = 3030
    got = sum(1 for l in box_lines(s["files"]) if " | bulk " in l)
    expect(got == WANT_BULK, "the 3,030 added lines must all be in the snapshot, found %d" % got)
    return "%d git processes each · %s s" % (counts[0], "/".join("%.2f" % x for x in secs))


def digest_cost_does_not_grow_per_file(w):
    """Processes of one digest (git ones, counted by the shim) with 0, 200 and 2,000 more files on claims-box: the same number."""
    w.add_box()
    counts, nets = [], []
    for i, n in enumerate((0, 200, 2000)):
        if n:
            # Token files (the harvest's stand-in for gh pays three git processes a black box file: ten of those are enough).
            files = {"tokens/bulk%d-%d.md" % (n, k): tokens("bulk", [("HACK-020", 1000)]) for k in range(n - 10)}
            files.update({"blackbox/2026-11-%02d-%d.md" % (1 + i, 50000 + k): bb("2026-11-01", 1, "bulk file") + "\n" for k in range(10)})
            w.commit("claims-box", files, 4100 + i)
        out, log = w.digest()
        expect("Tokens: " in tokens_line(out), "the digest lost its token line: " + out.stdout[-300:])
        counts.append(len(log))
        nets.append(len([l for l in log if " fetch " in " " + l or "ls-remote" in l]))
    expect(len(set(counts)) == 1 and counts[0] <= 40, "git processes of a digest must not grow with the files of claims-box: %s" % counts)
    expect(len(set(nets)) == 1, "network calls of a digest must not grow with the files: %s" % nets)
    expect("from 2186 of 22" in tokens_line(out), "the 2,180 token files and 10 black box machines added must all be counted: %r" % tokens_line(out))
    return "%d git processes each, %d of them on the network" % (counts[0], nets[0])


def deepening_is_bounded(w):
    """A token file on both whose stamps do not tell, and whose commit on claims is the 50th from the tip or further: the box
    copy is read, by the digest and by the snapshot alike, and no fetch asks for more than 50 commits."""
    w.add_filler()
    out, log = w.digest()
    line = tokens_line(out)
    fetches = [l for l in log if " fetch " in " " + l]
    depths = [int(x) for l in fetches for x in re.findall(r"--depth[ =](\d+)", l)]
    expect(len(depths) == len(fetches) and max(depths) <= 50, "a fetch of the digest is not bounded at 50 commits: %s" % fetches)
    s = w.snap()
    expect(s["error"] is None, "snapshot failed: %s" % s["error"])
    total, _ = token_sum(s["files"])
    # mac-d: the 128M of claims-box instead of the 8M of claims (committed later, but the 50th commit from the tip): 31.8 - 8 + 128, and
    # the bulk files of the case before when it ran.
    bulk = sum(1000 for k in s["files"] if k.startswith("tokens/bulk"))
    expect(b"- main |" in s["files"]["tokens/mac-d.md"] and b"HACK-004" in s["files"]["tokens/mac-d.md"] and total == 159800000 + bulk, "past the bound the snapshot reads the box copy of tokens/mac-d.md: total %d" % total)
    expect("Tokens: %.1fM" % ((total - 8000000) / 1e6) in line, "past the bound the digest reads the box copy, as the snapshot does: %r against %d" % (line, total))
    return line[:40]


def claims_links_are_never_followed(w):
    """The security reject of round 1. claims holds tokens/evil.md and tokens/dangling.md as links to files outside, and
    `blackbox` as a link to a folder outside; claims-box holds the same names as plain files. No reader writes outside,
    and no reader shows a byte of a file outside."""
    out_dir = w.add_hostile()
    out, log = w.digest(allowed=None)
    w.outside_untouched("uak digest")
    expect(out.returncode == 0 and "Traceback" not in out.stderr, "the digest must still answer: " + (out.stdout + out.stderr)[-400:])
    expect(not (out_dir / "created.md").exists() and sorted(p.name for p in (out_dir / "plant").iterdir()) == ["2026-12-09-99999.md"],
           "the digest made a file outside through a dangling link or a linked folder")
    line = tokens_line(out)
    expect("LEAK" not in out.stdout and "99999" not in out.stdout, "the digest read a file outside through a link of claims: %r" % line[:200])
    expect("top task EVILBOX" in line, "the plain file of claims-box with a link's name on claims is the one read: %r" % line[:200])
    s = w.snap()
    w.outside_untouched("dash.snapshot")
    expect(s["error"] is None, "snapshot failed: %s" % s["error"])
    files = s["files"]
    expect(not [k for k in files if files[k] == "SYMLINK"], "the snapshot holds a link: %s" % [k for k in files if files[k] == "SYMLINK"])
    blob = b"\n".join(v for v in files.values() if v != "SYMLINK")
    expect(b"LEAK" not in blob, "the snapshot read a file outside through a link of claims")
    expect(b"EVILBOX" in files.get("tokens/evil.md", b"") and b"HACK-015" in files.get("tokens/dangling.md", b""), "the plain files of claims-box are laid: %s" % sorted(k for k in files if k.startswith("tokens/"))[:8])
    expect("tokens/lonely.md" not in files, "a link of claims with no file on claims-box is not laid")
    mod = harvest()
    w.gh(mod)
    best = mod.kit_lines("o/r")
    w.outside_untouched("the harvest")
    expect(not any("LEAK" in l for l in best) and any("box day eight" in l for l in best), "the harvest: no line of a file outside, and the box's own line: %s" % sorted(best)[:3])
    return "digest, snapshot and harvest: nothing written outside, nothing read from outside"


def name_clash_is_no_traceback(w):
    """claims holds a folder tokens/d.md/ where claims-box holds a file, and a FILE named metrics (and a link named
    blackbox) where claims-box holds a folder; claims-box holds names of 300 characters. Each is a skipped entry or one
    line of error, in each reader."""
    w.add_hostile()
    s = w.snap()  # snap() itself fails on a traceback of the driver
    expect(s["error"] is None or "\n" not in s["error"].strip(), "the snapshot's error is more than one line: %r" % s["error"])
    files = s["files"]
    expect("tokens/d.md/inner.md" in files and "tokens/d.md" not in files, "the folder of claims stays, the file of claims-box with its name is skipped")
    expect(files.get("metrics", b"").startswith(b"a file where") and not any(k.startswith("metrics/") for k in files), "the file named metrics stays a file")
    expect(not any(len(k.rsplit("/", 1)[-1]) > 200 for k in files), "a name over 200 characters was laid: %s" % [k[:40] for k in files if len(k) > 220])
    out = w.r.run([w.r.bash, ".uak/bin/uak", "metrics", "--json"], cwd=w.f.worktrees[0], allowed=None,
                  env={"UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_NOW": "1500000", "UAK_BLACKBOX": "off"})
    expect("Traceback" not in out.stderr + out.stdout and out.returncode == 0, "uak metrics --json with clashing names: exit %d · %s" % (out.returncode, (out.stdout + out.stderr)[-400:]))
    expect("longnamecmd" not in out.stdout and "midnamecmd" not in out.stdout, "a ledger file with a name over 200 characters was read")
    out, _ = w.digest(allowed=None)
    expect(out.returncode == 0 and "Traceback" not in out.stderr and "LONGNAME" not in out.stdout and "MIDNAME" not in out.stdout, "the digest with clashing names or names over 200 characters: exit %d · %s" % (out.returncode, (out.stdout + out.stderr)[-400:]))
    said = [l for l in out.stdout.splitlines() if "claims-box" in l]
    # tokens/d.md, and the two black box files under the link named blackbox (the bulk ones of an earlier case too).
    expect(len(said) == 1 and "skipped" in said[0] and re.search(r"\b[0-9]+ file", said[0]) and len(said[0]) < 500, "the digest says the skipped files of claims-box in one line: %s" % (said or out.stdout[-300:]))
    expect("is a directory" not in (out.stdout + out.stderr).lower() and "not a directory" not in (out.stdout + out.stderr).lower(), "the digest shows a raw error of the system: " + out.stderr[-300:])
    mod = harvest()
    calls = w.gh(mod)
    best = mod.kit_lines("o/r")
    expect(not any("LONGNAME" in l or "MIDNAME" in l for l in best), "the harvest read a file with a name over 200 characters")
    expect(not any(LONG in c[1] for c in calls if len(c) > 1), "the harvest asked for a name of 300 characters")
    return said[0][:90]


TESTS = [no_box_branch_is_no_error, dash_snapshot_joins_both_branches, digest_tokens_read_both, harvest_reads_both,
         three_readers_agree, unreadable_branch_is_said, snapshot_cost_does_not_grow_per_line, digest_cost_does_not_grow_per_file,
         deepening_is_bounded, claims_links_are_never_followed, name_clash_is_no_traceback]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--case", action="append")
    args = ap.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-box-readers-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git"))
        world = None
        try:
            world = World(runner)
        except Exception as exc:  # noqa: BLE001
            results.append(("fixture", False, str(exc)[:2500]))
        for test in ([] if world is None else TESTS):  # in order: the fixture grows (the first case runs before claims-box exists)
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(world)
                results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:2500]))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("BOX_BRANCH_READERS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) and results else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) and results else 1


if __name__ == "__main__":
    raise SystemExit(main())
