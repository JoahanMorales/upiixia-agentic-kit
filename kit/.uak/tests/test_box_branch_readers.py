#!/usr/bin/env python3
"""UAK-444: the dashboard's reader (dash.snapshot), the digest's token line and the harvest read the black box, the
ledger rows and the token rows from the branch `claims-box` and from `claims`.
ONE fixture, a local bare remote made by hand (it does not wait for UAK-443's writers): claims holds day 1, claims-box
holds day 2, two files are on both (the newer commit wins, once for each side), and claims-box also carries what no
reader may take from it (a task record, a symlink, odd names) and hostile lines (ESC, 100,000 characters, bytes that
are not UTF-8, a row of another record type). The three readers must count the same lines.
Real Git, no network; `gh` is a stand-in that answers from the bare remote; git calls are counted through a recorder
(dash) and a shim on PATH (digest). The dashboard watcher and the setup page are never started."""
import argparse
import base64
import importlib.util
import json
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


def tokens(machine, rows):
    return ("# Tokens · machine %s · updated 2026-12-02T10:00Z · last 7 days\n\nRoot: /x\n%s\n\n" % (machine, COLS)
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
# What every reader must end with: day 1 (claims), day 2 (claims-box), and of each file on both the newer one.
WANT = D1 + D2 + NEW2 + NEW3 + [HOSTILE[0]]
GONE = STALE2 + STALE3
CLAIMS_1 = {"blackbox/2026-12-01-11111.md": "\n".join(D1) + "\n", "blackbox/2026-12-02-11111.md": "\n".join(STALE2) + "\n",
            "metrics/2026-12-01-11111.tsv": "1000000\tdayonecmd\t-\t0\t-\t5\tagent-1\ttest\n",
            "tokens/mac-a.md": tokens("mac-a", [("HACK-001", 1000000)]), "tokens/mac-c.md": tokens("mac-c", [("HACK-009", 64000000)])}
BOX = {"blackbox/2026-12-02-11111.md": "\n".join(NEW2) + "\n", "blackbox/2026-12-03-33333.md": "\n".join(STALE3) + "\n",
       "blackbox/2026-12-02-22222.md": b"\n".join([l.encode() for l in D2 + HOSTILE] + [b"- bad \xff\xfe bytes", b""]),
       "metrics/2026-12-02-22222.tsv": "1086400\tdaytwocmd\t-\t0\t-\t5\tagent-1\ttest\n",
       "tokens/mac-b.md": tokens("mac-b", [("HACK-002", 2000000)]),
       "tokens/mac-c.md": tokens("mac-c", [("HACK-003", 4000000), ("T%s[31mX" % ESC + "B" * 3000, 1000)]),
       # Nothing below may reach a reader: other folders, names with `..` or odd characters, deeper paths.
       "tasks/HACK-001.md": "ID: HACK-001\nState: INTEGRATED\n", "inbox/log.md": "- 1 | 1 | x | all | note | - | planted\n",
       "tokens/a..b.md": tokens("evil", [("HACK-666", 512000000)]), "tokens/sub/deep.md": tokens("deep", [("HACK-667", 512000000)]),
       "blackbox/2026-12-02-4 4.md": bb("2026-12-02", 7, "odd name") + "\n", "blackbox/..hid.md": bb("2026-12-02", 8, "dots") + "\n"}
CLAIMS_2 = {"blackbox/2026-12-03-33333.md": "\n".join(NEW3) + "\n"}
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
        (shim / "git").write_text('#!/usr/bin/env bash\nprintf "%%s\\n" "$*" >> "$UAK_T_GITLOG"\nexec "%s" "$@"\n' % Path(r.git).as_posix(), encoding="utf-8")
        (shim / "git").chmod(0o755)
        self.shim = shim

    def commit(self, branch, files, when, link=False):
        r, w = self.r, self.work
        if r.g(w, "ls-remote", "--heads", "origin", branch).stdout.strip():
            r.g(w, "fetch", "-q", "origin", branch)
            r.g(w, "checkout", "-q", "-B", branch, "FETCH_HEAD")
        else:
            r.g(w, "checkout", "-q", "--orphan", branch)
            r.g(w, "rm", "-rfq", "--ignore-unmatch", ".")
        for rel, text in files.items():
            (w / rel).parent.mkdir(parents=True, exist_ok=True)
            (w / rel).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        r.g(w, "add", "-A", ".")
        if link:  # a symlink on the branch, written as a tree entry (no symlink is made on this machine: Windows)
            r.g(w, "update-index", "--add", "--cacheinfo", "120000,%s,blackbox/2026-12-02-55555.md" % self.blob("../tasks/HACK-001.md"))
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

    def snap(self, fail="", root=None):
        out = self.r.run(["python3" if not hasattr(self.r, "python") else self.r.python, str(self.r.scratch / "driver.py"),
                          str(self.r.package / ".uak/bin/lib"), str(root or self.f.clones[0])],
                         env={"T_FAIL": fail, "UAK_REMOTE": "origin"}, allowed=None)
        expect(out.returncode == 0 and "Traceback" not in out.stderr, "the snapshot driver failed: " + out.stderr[-600:])
        data = json.loads(out.stdout)
        data["files"] = {k: (v if v == "SYMLINK" else base64.b64decode(v)) for k, v in data["files"].items()}
        return data

    def digest(self, allowed=(0,)):
        log = self.r.scratch / "gitlog"
        log.write_text("", encoding="utf-8")
        script = ('d=$1; shift; ! command -v cygpath >/dev/null 2>&1 || d=$(cygpath -u "$d"); PATH="$d:$PATH"; export PATH; exec "$@"')
        out = self.r.run([self.r.bash, "-c", script, "_", self.shim.as_posix(), "bash", ".uak/bin/uak", "digest", "--full"],
                         cwd=self.f.worktrees[0], allowed=allowed,
                         env={"UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_NOW": "1000060",
                              "UAK_DEDUPE": "off", "UAK_T_GITLOG": log.as_posix(), "UAK_BLACKBOX": "off"})
        return out, [l for l in log.read_text(encoding="utf-8", errors="replace").splitlines() if l]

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
    expect(sorted(k for k in s["files"] if k.startswith("blackbox/")) == ["blackbox/2026-12-01-11111.md", "blackbox/2026-12-02-11111.md"],
           "snapshot without claims-box must hold the claims files: %s" % sorted(s["files"])[:12])
    expect(not any("dash-box" in " ".join(c) for c in s["calls"]), "no fetch of a branch that does not exist: %s" % s["calls"])
    out, log = w.digest()
    expect("Tokens: 65.0M" in tokens_line(out), "the digest's token line from claims alone: %r" % tokens_line(out))
    expect("claims-box" not in out.stdout + out.stderr, "a missing claims-box is no error, and is not mentioned: " + (out.stdout + out.stderr)[-400:])
    mod = harvest()
    w.gh(mod)
    import contextlib, io
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        best = mod.kit_lines("o/r")
    expect(sorted(best) == sorted(D1 + STALE2 + [D2[0]]) and err.getvalue() == "",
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
    for l in GONE:
        expect(l not in lines, "the older copy of a file on both branches must lose: %s" % l)
    expect("daytwocmd" in files.get("metrics/2026-12-02-22222.tsv", b"").decode() and "dayonecmd" in files.get("metrics/2026-12-01-11111.tsv", b"").decode(),
           "the ledger rows of both days: %s" % sorted(k for k in files if k.startswith("metrics/")))
    expect(sorted(k for k in files if k.startswith("tokens/")) == ["tokens/mac-a.md", "tokens/mac-b.md", "tokens/mac-c.md"],
           "token files of both branches, and no file with an odd name: %s" % sorted(k for k in files if k.startswith("tokens/")))
    expect(b"HACK-003" in files["tokens/mac-c.md"] and b"HACK-009" not in files["tokens/mac-c.md"], "tokens/mac-c.md: the newer file (claims-box) wins")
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
    expect(ESC not in out.stdout, "metrics --json printed a raw ESC")
    return "snapshot holds %d black box lines of both branches; metrics --json has both days" % len(lines)


def digest_tokens_read_both(w):
    w.add_box()
    out, log = w.digest()
    line = tokens_line(out)
    # mac-a 1M (claims) + mac-b 2M (box) + mac-c 4.001M (box, newer than the 64M on claims) = 7.0M; never 71M (both).
    expect("Tokens: 7.0M" in line, "the token line must join both branches, the newer file of mac-c winning: %r" % line)
    expect("top task HACK-003 4.0M" in line, "the top task comes from claims-box: %r" % line)
    # Machines: mac-a, mac-b, mac-c published; 11111, 22222 and 33333 have a black box file only (one of them on claims-box only).
    expect("from 3 of 6 machines" in line, "machines are counted over both branches: %r" % line)
    fetches = [l for l in log if l.split()[:1] == ["fetch"] or " fetch " in " " + l]
    box = [l for l in fetches if "claims-box" in l]
    expect(1 <= len(box) <= 2 and len(fetches) <= 3, "the digest fetches claims-box once (once more to date a file on both): %s" % fetches)
    expect(not any("ls-remote" in l for l in log), "the digest asks the remote nothing else: %s" % [l for l in log if "ls-remote" in l])
    expect(ESC not in out.stdout and "\x07" not in out.stdout, "the digest printed a raw control character")
    expect(max(len(l) for l in out.stdout.splitlines()) < 1500, "a 3,000-character row of claims-box reached the terminal whole")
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
    # The digest: the remote loses the branch's objects' reachability for this fetch only (a refspec the remote refuses).
    r, f = w.r, w.f
    r.g(f.remote, "config", "uploadpack.hideRefs", "refs/heads/claims-box")
    hidden, _ = w.digest()
    r.g(f.remote, "config", "--unset", "uploadpack.hideRefs")
    expect("claims-box" not in hidden.stdout, "a remote that has no claims-box to give is no error: " + hidden.stdout[-300:])
    broken = r.scratch / "broken-ref"
    broken.write_text("", encoding="utf-8")
    ref = f.remote / "refs/heads/claims-box"
    packed = not ref.is_file()
    sha = r.g(f.remote, "rev-parse", "refs/heads/claims-box").stdout.strip()
    r.g(f.remote, "update-ref", "refs/heads/claims-box", r.g(f.remote, "rev-parse", "refs/heads/claims-box^{tree}").stdout.strip(), allowed=None)
    ok = r.g(f.remote, "rev-parse", "refs/heads/claims-box").stdout.strip() != sha
    out, _ = w.digest(allowed=None)
    r.g(f.remote, "update-ref", "refs/heads/claims-box", sha)
    if ok:  # the branch points at a tree: the fetch fails with something other than "no such ref"
        expect(out.returncode == 0 and "Traceback" not in out.stderr, "the digest must still answer: " + (out.stdout + out.stderr)[-400:])
        said = [l for l in out.stdout.splitlines() if "claims-box" in l]
        expect(len(said) == 1 and "could not" in said[0] and ESC not in said[0] and len(said[0]) < 500,
               "the digest must say in one line that claims-box could not be read: %s" % (said or out.stdout[-300:]))
        expect("Tokens: 65.0M" in tokens_line(out), "…and still count claims: %r" % tokens_line(out))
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


TESTS = [no_box_branch_is_no_error, dash_snapshot_joins_both_branches, digest_tokens_read_both, harvest_reads_both,
         three_readers_agree, unreadable_branch_is_said, snapshot_cost_does_not_grow_per_line]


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
