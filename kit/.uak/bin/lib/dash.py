#!/usr/bin/env python3
"""uak dash: one local page with the whole team state, read-only from the claims branch.

    bash .uak/bin/uak dash [--watch SECONDS] [--open] [--out DIR] [--claims DIR]
    bash .uak/bin/uak dash layout [--save main=A,B side=C,D [hide=E]]

Writes <git common dir>/uak-dash/index.html (once) and data.js (every refresh). The page reloads data.js by
itself, so it works from file:// with no server, no CDN and no framework. --watch keeps refreshing (default 20 s).
--claims DIR reads an extracted claims checkout instead of fetching (autopsies, tests).
Why (the human's view, MLB hackathon): to know where the project stood, the humans asked the agents; 22 messages
asked around for reviewers and 99 digests were printed. One page shows progress, agents, conversations, reviews,
the human queue and the black box without asking anyone.
Python 3.8+ standard library only. Data stays on this machine. It asks two things outside it (UAK-212, .uak/docs/SECURITY.md): the
checks of the tasks' open pull requests, with gh, once a minute at most; and, only under --watch, the base's Live-URL.
"""
import argparse
import http.client
import importlib.util
import json
import math
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tarfile
import io
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path

PRESENCE = 1800
STALL = 5400
BASE_PROJECT = "base-project.md"  # snapshot() leaves the base branch's PROJECT.md here, inside the claims directory


GIT_TIMEOUT = 30  # seconds: an unreachable remote must end in a message, not a hang (audit of v6.5.0, #9)


RUNNER = None  # UAK-156: the wizard sets this to its own runner, so every git of the page is a child it records and ends


def run_git(*args, cwd=None, input=None):
    """subprocess.run of git with the timeout; a timeout becomes a RuntimeError of one line."""
    if RUNNER:
        try:
            return RUNNER(["git", *args], cwd=cwd, timeout=GIT_TIMEOUT, binary=True, input=input)
        except subprocess.TimeoutExpired:
            raise RuntimeError("git %s timed out after %d s: is the remote reachable?" % (args[0] if args else "", GIT_TIMEOUT)) from None
    # No prompt for credentials, and a git hook's own GIT_DIR must not redirect the call (the page may start from a hook).
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        env.pop(key, None)
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, env=env, timeout=GIT_TIMEOUT, input=input)
    except subprocess.TimeoutExpired:
        raise RuntimeError("git %s timed out after %d s: is the remote reachable?" % (args[0] if args else "", GIT_TIMEOUT)) from None


def git(*args, cwd=None, check=True):
    r = run_git(*args, cwd=cwd)
    if check and r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip() or "git " + " ".join(args))
    return r.stdout


def fields(text):
    out = {}
    # A line ends at a newline only, as in the shell readers (core.sh `field`): splitlines() also ends it at a form feed,
    # a vertical tab, 0x1c-0x1e, 0x85, U+2028 and U+2029, and a record could then show one count here and another there
    # (UAK-290). Every caller reads through `read`, which already removes the carriage returns.
    for line in text.split("\n"):
        m = re.match(r"^([A-Za-z][A-Za-z0-9-]*): (.*)$", line)
        if m and m.group(1) not in out:
            out[m.group(1)] = m.group(2).strip(" \t")
    return out


def num(v, default=0):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def read(p):
    try:
        return Path(p).read_text(encoding="utf-8", errors="replace").replace("\r", "")
    except OSError:
        return ""


def rows(text, n=None):
    """'- a | b | c' lines → lists of fields."""
    out = []
    for line in text.splitlines():
        if line.startswith("- "):
            parts = line[2:].split(" | ")
            if n:
                parts = parts[: n - 1] + [" | ".join(parts[n - 1:])] if len(parts) > n else parts
            out.append([p.strip() for p in parts])
    return out


def snapshot(root, claims_dir=None):
    """A directory with the claims files, and the backlog text (main's TASKS.md + claims backlog + amendments)."""
    if claims_dir:
        return Path(claims_dir), read(Path(root) / ".uak/TASKS.md")
    remote = os.environ.get("UAK_REMOTE", "origin")
    base = os.environ.get("UAK_BASE", "main")
    git("fetch", "-q", remote, f"+refs/heads/{base}:refs/uak/dash-base", cwd=root)
    tmp = Path(tempfile.mkdtemp(prefix="uak-dash-"))
    # Before the first claim there is no claims branch: the page shows the backlog, all AVAILABLE.
    # Why: `uak dash` right after /uak-plan failed with "couldn't find remote ref refs/heads/claims".
    # UAK-444: the black box, the ledger rows and the token rows live on the branch claims-box (UAK-443), and the older
    # ones stay on claims. One ls-remote names both branches and one fetch brings both; a missing claims-box is no error.
    def one_line(raw):
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        return re.sub(r"[\x00-\x1f\x7f-\x9f]+", " ", text).strip()[:300]

    heads = run_git("ls-remote", "--heads", remote, "claims", "claims-box", cwd=root)
    if heads.returncode != 0:
        # The remote did not answer: say so, never show an empty project as if nothing had happened.
        raise RuntimeError("cannot read the branches of %s: %s" % (one_line(remote), one_line(heads.stderr) or "git ls-remote failed"))
    found = {line.split("\t", 1)[1].strip() for line in heads.stdout.decode("utf-8", "replace").split("\n") if "\t" in line}
    has_claims, has_box = "refs/heads/claims" in found, "refs/heads/claims-box" in found
    refs = (["+refs/heads/claims:refs/uak/dash-claims"] if has_claims else []) + (["+refs/heads/claims-box:refs/uak/dash-box"] if has_box else [])
    if refs:
        got = run_git("fetch", "-q", remote, *refs, cwd=root)
        if got.returncode != 0:
            raise RuntimeError("cannot fetch %s from %s: %s" % (" and ".join(r.split(":")[0][12:] for r in refs), one_line(remote), one_line(got.stderr) or "git fetch failed"))

    def members(ref, branch):
        got = run_git("archive", ref, cwd=root)
        if got.returncode != 0:
            raise RuntimeError("cannot read the branch %s: %s" % (branch, one_line(got.stderr) or "git archive failed"))
        try:
            t = tarfile.open(fileobj=io.BytesIO(got.stdout))
        except tarfile.TarError as exc:
            raise RuntimeError("cannot read the branch %s: %s" % (branch, one_line(exc))) from None
        # Plain files and directories only: a symlink on claims could point the page at any local file.
        return t, [m for m in t.getmembers() if not m.name.startswith("/") and ".." not in Path(m.name).parts and (m.isfile() or m.isdir())]

    def lay(t, m):
        # filter="data" where tarfile has it (3.12+, backports): no DeprecationWarning on stderr, and the
        # extraction refuses what the check above already skips. Why (QA round C, 2026-11-14, C-11).
        if hasattr(tarfile, "data_filter"):
            t.extract(m, tmp, filter="data")
        else:
            t.extract(m, tmp)

    if has_claims:
        t, ms = members("refs/uak/dash-claims", "claims")
        with t:
            for m in ms:
                lay(t, m)
    if has_box:
        # Of claims-box only what lives there: files right under blackbox/, metrics/ and tokens/ whose name is a plain
        # one of at most 200 characters. A task record, a message or a path with `..` on that branch never reaches the readers.
        # Nothing is written through what a branch holds: the folder holds only what this function laid (plain files and
        # folders, never a link: members() above), and a name of claims-box that is a folder here, or under a file here, is skipped.
        plain = re.compile(r"(?:(?:blackbox|tokens)/[A-Za-z0-9._-]{1,197}\.md|metrics/[A-Za-z0-9._-]{1,196}\.tsv)")
        t, ms = members("refs/uak/dash-box", "claims-box")
        dated = {}

        def stamps(ref):
            # The commit that last wrote each file, looked for in the last 50 commits of the branch (the digest's bound:
            # status.sh digest_run); the 50th dates nothing unless the branch starts there. One git process.
            out, when, n = {}, "", 0
            try:
                got = run_git("log", "-n", "50", "--format=%x00%ct %P", "--name-only", ref, cwd=root)
            except RuntimeError:
                return out
            for line in (got.stdout.decode("utf-8", "replace").split("\n") if got.returncode == 0 else []):
                if line.startswith("\0"):
                    n, parts = n + 1, line[1:].split()
                    when = parts[0] if parts and (n < 50 or len(parts) == 1) else ""
                elif line and when.isdigit():
                    out.setdefault(line, int(when))
            return out

        def claims_last(name):
            # True when the copy on claims was committed after the one on claims-box; dates that cannot be read: claims-box is the newer.
            if not dated:
                dated["old"], dated["new"] = stamps("refs/uak/dash-claims"), stamps("refs/uak/dash-box")
            old, new = dated["old"], dated["new"]
            return name in old and name in new and old[name] > new[name]

        def said(data):
            # `# Tokens · machine M · updated 2026-12-02T10:00Z · …`: what a token file says of its own age.
            got = re.match(rb"# Tokens .*? updated (.{17})", data.split(b"\n", 1)[0])
            return got.group(1) if got and re.fullmatch(rb"\d{4}-\d\d-\d\dT\d\d:\d\dZ", got.group(1)) else None

        def whole(name, old, new):
            # A black box or ledger file of one machine and day on both branches is read whole (the day a machine moves to
            # claims-box its morning lines stay on claims): the longer copy when it begins with every line of the other,
            # else the lines of the copy committed first and then the other's.
            a, b = old.split(b"\n"), new.split(b"\n")
            while a and not a[-1]:
                a.pop()
            while b and not b[-1]:
                b.pop()
            if a == b[:len(a)]:
                return new
            if b == a[:len(b)]:
                return old
            first, then = (new, old) if claims_last(name) else (old, new)
            return first + (b"" if first.endswith(b"\n") else b"\n") + then

        def token_row(line):
            # (key, sum of the four counts) of a published token row, None for a line that is not one: the form that
            # kept_rows of bin/tokens takes. Anyone who can push to the branch can write it.
            p = line[2:].split(b" | ")
            if (len(p) != 10 or line[:2] != b"- " or re.search(rb"[\x00-\x1f\x7f]", line) or any(not x or b"|" in x or x != x.strip(b" ") for x in p)
                    or not all(re.fullmatch(rb"[0-9]{1,15}", x) for x in p[4:9])):
                return None
            return tuple(p[:4] + p[9:]), sum(int(x) for x in p[5:9])

        def kept(newer, older):
            # UAK-505: the newer copy, and of the older one the rows of the tasks it lacks: per key the larger, `main` from
            # the newer alone, as a publish keeps them.
            lines, at, total = newer.split(b"\n"), {}, {}
            while lines and not lines[-1]:
                lines.pop()
            for i, got in enumerate(map(token_row, lines)):
                if got:
                    at[got[0]], total[got[0]] = i, got[1]
            for line in older.split(b"\n"):
                key, n = token_row(line) or (None, 0)
                if key is None or key[0] == b"main" or n <= total.get(key, -1):
                    continue
                if key not in at:
                    at[key] = len(lines)
                    lines.append(b"")
                lines[at[key]], total[key] = line, n
            return b"\n".join(lines) + b"\n"

        with t:
            for m in ms:
                if not (m.isfile() and plain.fullmatch(m.name) and ".." not in m.name):
                    continue
                dst = tmp / m.name
                try:
                    if not dst.exists():
                        lay(t, m)
                        continue
                    new, old = t.extractfile(m).read(), dst.read_bytes()
                    if m.name.startswith("tokens/"):
                        # A token file on both: the newer one leads, by its own stamp; equal or missing stamps: by the commit.
                        a, b = said(old), said(new)
                        older = (a > b) if (a and b and a != b) else claims_last(m.name)
                        dst.write_bytes(kept(old, new) if older else kept(new, old))
                    else:
                        dst.write_bytes(whole(m.name, old, new))
                except (OSError, tarfile.TarError):
                    continue  # a folder where the file would be, a file where its folder would be, a name this system cannot hold: the entry is skipped
    # TASKS.md and PROJECT.md of the base branch in one git process (UAK-147: the leases are read from the base's PROJECT.md, as status and board do).
    names = ["refs/uak/dash-base:.uak/TASKS.md", "refs/uak/dash-base:.uak/PROJECT.md"]
    blob = run_git("cat-file", "--batch", cwd=root, input="\n".join(names).encode() + b"\n").stdout
    texts, pos = [], 0
    for _ in names:
        end = blob.find(b"\n", pos)
        head = blob[pos:end].split() if end >= 0 else []
        if len(head) == 3 and head[1] == b"blob" and head[2].isdigit():
            size = int(head[2])
            texts.append(blob[end + 1:end + 1 + size].decode("utf-8", "replace"))
            pos = end + 2 + size
        else:
            texts.append("")
            pos = end + 1 if end >= 0 else len(blob)
    (tmp / BASE_PROJECT).write_text(texts[1], encoding="utf-8")
    return tmp, texts[0]


# Live-URL in PROJECT.md: where the team's app is deployed. Claims' meta/config.md carries only the engine's keys,
# so the dashboard reads it from the base branch's PROJECT.md (the copy the team agreed on) or the local one.
LIVE_URL_KEY = re.compile(r"(?m)^[-* ]*\**Live-URL\**:\**[ \t]*`?([^`\r\n]*?)`?[ \t\r]*$")


def live_url(value):
    """An absolute https:// link with a host and no credentials, or None: never a guessed or scriptable URL."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value.startswith("https://") or len(value) > 2048:
        return None
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return None
    # The key is optional and hand-edited: a malformed value (an unclosed IPv6 bracket, a bad port) is absent, never
    # an error that stops setup or the dashboard from reading the project.
    try:
        parts = urllib.parse.urlsplit(value)
        if parts.scheme != "https" or not parts.hostname or "@" in parts.netloc:
            return None
        parts.port  # raises ValueError on a non-numeric or out-of-range port
    except ValueError:
        return None
    return value


def project_live_url(text):
    match = LIVE_URL_KEY.search(text or "")
    return live_url(match.group(1)) if match else None


def base_live_url(root):
    text = git("show", "refs/uak/dash-base:.uak/PROJECT.md", cwd=root, check=False).decode("utf-8", "replace")
    return project_live_url(text)


# ---- UAK-212: the outside world, asked by dash.py only (the page itself makes no request). ----
# Checks: the forge's own tool, one call for every open pull request of the tasks, at most once per refresh and once a minute, 5 s.
# Deployment: only under --watch, the Live-URL of the base's PROJECT.md, at most once per refresh and once a minute: https only, one
# GET with no credentials and no cookie, no redirect followed, 3 s, the body not read; the last 24 answers kept beside the page.
# `Live-Check: off` in PROJECT.md turns the request off. What this asks and what it does not: .uak/docs/SECURITY.md.
# Why: the first build of UAK-166 could show only the failures pr-sync had recorded, never a pass (approved mock-up, 2026-11-29).
FORGE_SECONDS = 5
PROBE_SECONDS = 3
ASK_EVERY = 60
DEPLOY_KEEP = 24
CHECKS_FILE = "checks.json"   # in the page's directory (--out), never in the claims
DEPLOY_FILE = "deploy.json"
DEPLOY_RUN = {}   # per Live-URL, for this run: the time of the last request, and its answers when the file could not keep them (UAK-215)
LIVE_CHECK_KEY = re.compile(r"(?m)^[-* ]*\**Live-Check\**:\**[ \t]*`?([A-Za-z]+)`?[ \t\r]*$")
PR_URL = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([1-9][0-9]{0,8})$")
SLUG = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
CHECK_RANK = {"fail": 0, "running": 1, "missing": 2, "pass": 3}
NET_WORDS = re.compile(r"error connecting|could not resolve|no such host|network is unreachable|connection refused|dial tcp|"
                       r"i/o timeout|timed out|tls handshake|connection reset", re.I)


def forge_slug(url):
    """OWNER/REPO of a GitHub remote URL (https, ssh or scp form), or None: any other host or shape is no forge."""
    url = (url or "").strip()
    for pat in (r"^https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", r"^git@github\.com:([^/]+/[^/]+?)(?:\.git)?$",
                r"^ssh://git@github\.com/([^/]+/[^/]+?)(?:\.git)?/?$"):
        m = re.match(pat, url)
        if m and SLUG.match(m.group(1)):
            return m.group(1)
    return None


def remote_slug(root):
    remote = os.environ.get("UAK_REMOTE", "origin")
    return forge_slug(git("config", "--get", "remote.%s.url" % remote, cwd=root, check=False).decode("utf-8", "replace"))


def task_prs(tasks, slug=None, other=False):
    """What the open tasks (not INTEGRATED or CANCELLED) hold in their PR field, the ONE place that decides it (UAK-235). Three answers:
    1. a pull request the kit reads: a GitHub pull request URL exactly `https://github.com/O/R/pull/N` (of SLUG when given), or a number
       (`12`, `#12`; its url is "" with no SLUG). Returned as [(task, number, url)].
    2. an address it cannot read (OTHER=True returns these tasks instead): a field that CONTAINS an address, anywhere and in any case, as the
       page's ckIsPr reads it (`[A-Za-z][A-Za-z0-9+.-]*://` then one character that is not a blank: the characters Python's strip() removes, written out in the code), and is not answer 1: another forge,
       another GitHub host, `http`, uppercase host or scheme, a GitHub pull request URL with `/files`, a query or a fragment, two URLs, a URL
       followed by a note, a URL with a space (not split or stripped: the engine stored what the task handed in, and the forge is asked for
       none of it). Answer 1 stays exact: a field with two readable pull request URLs is answer 2, never two pull requests.
    3. none: no address in it: `-`, `none` in any case, a branch name (git refuses `:` in one), empty or blank text, `0`, `#`, `https://`
       with nothing after it. Not returned.
    A value that is not text: None is none, anything else is read as its text. Checks and the card's empty state both ask here."""
    out = []
    for t in tasks:
        if t.get("state") in ("INTEGRATED", "CANCELLED"):
            continue
        pr = t.get("pr")
        # The blanks are what Python's strip() always took here (so a pull request pasted with a no-break space still counts, as before
        # UAK-235), written out for the page to use the same: JavaScript's trim() and \S take U+FEFF as a blank and not U+0085 or U+001C..1F.
        ws = " \t\n\r\f\v\x1c\x1d\x1e\x1f\x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
        text = ("" if pr is None else pr if isinstance(pr, str) else str(pr)).strip(ws)
        m = PR_URL.fullmatch(text)
        n = None if m else re.fullmatch(r"#?([1-9][0-9]{0,8})", text)
        if other:
            if not m and not n and re.search("[A-Za-z][A-Za-z0-9+.-]*://[^" + re.escape(ws) + "]", text):
                out.append(t)
        elif m and (slug is None or m.group(1).lower() == slug.lower()):
            out.append((t, int(m.group(2)), m.group(0)))
        elif n:
            out.append((t, int(n.group(1)), "https://github.com/%s/pull/%s" % (slug, n.group(1)) if slug else ""))
    return out


def check_result(item):
    """(name, result) of one entry of statusCheckRollup, or None when it cannot be read. A result is never guessed: an unknown word is
    "missing" (not reported), never a pass."""
    if not isinstance(item, dict):
        return None
    if item.get("__typename") == "StatusContext" or ("context" in item and "status" not in item):
        name, state = item.get("context"), str(item.get("state") or "").upper()
        result = {"SUCCESS": "pass", "FAILURE": "fail", "ERROR": "fail", "PENDING": "running", "EXPECTED": "running"}.get(state, "missing")
    else:
        name, status, concl = item.get("name"), str(item.get("status") or "").upper(), str(item.get("conclusion") or "").upper()
        if status in ("QUEUED", "IN_PROGRESS", "PENDING", "WAITING", "REQUESTED"):
            result = "running"
        elif status != "COMPLETED":
            result = "missing"
        elif concl in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            result = "pass"
        elif concl in ("FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE", "STALE"):
            result = "fail"
        else:
            result = "missing"
    if not isinstance(name, str):
        return None
    return name, result


def forge_parse(text):
    """`gh pr list --json number,url,statusCheckRollup` → ("ok", [{"n": NUMBER, "checks": [[name, result], ...], "unread": K}]) or
    ("unparsable", []). JSON, never a delimiter: a check's name is one string and cannot reach another check's result."""
    try:
        raw = json.loads(text)
    except ValueError:
        return "unparsable", []
    if not isinstance(raw, list):
        return "unparsable", []
    prs = []
    for p in raw:
        if not isinstance(p, dict) or not isinstance(p.get("number"), int) or isinstance(p.get("number"), bool) or p["number"] <= 0:
            continue
        roll, checks, unread = p.get("statusCheckRollup"), [], 0
        if not isinstance(roll, list):
            unread = 1
            roll = []
        for item in roll:
            got = check_result(item)
            if got is None:
                unread += 1
            else:
                checks.append(list(got))
        prs.append({"n": p["number"], "checks": checks, "unread": unread})
    return "ok", prs


def stop_child(proc):
    """End the forge's process (and, on POSIX, the group it was started in) after its time is up."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=5)
        else:
            os.killpg(proc.pid, 9)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        pass


def ask_forge(gh, slug):
    """One call of the forge's tool for the open pull requests of SLUG, FORGE_SECONDS at most: {"state", "why", "prs"}. An argument
    list, never a shell; SLUG is checked against OWNER/REPO before it is passed."""
    if not SLUG.match(slug or ""):
        return {"state": "no_forge", "why": "", "prs": []}
    args = [gh, "pr", "list", "-R", slug, "--state", "open", "--limit", "100", "--json", "number,url,statusCheckRollup"]
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", NO_COLOR="1", GH_PAGER="", PAGER="")
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            kw = {"start_new_session": True} if os.name != "nt" else {}
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=out, stderr=err, env=env, **kw)
        except OSError as exc:
            return {"state": "no_tool", "why": str(exc)[:200], "prs": []}
        try:
            code = proc.wait(FORGE_SECONDS)
        except subprocess.TimeoutExpired:
            stop_child(proc)
            return {"state": "timeout", "why": "no answer in %d s" % FORGE_SECONDS, "prs": []}
        out.seek(0)
        err.seek(0)
        body = out.read(4 * 1024 * 1024 + 1)
        said = err.read(4096).decode("utf-8", "replace")
    if code != 0:
        first = next((x.strip() for x in said.splitlines() if x.strip()), "exit code %d" % code)
        return {"state": "no_network" if NET_WORDS.search(said) else "error", "why": first[:200], "prs": []}
    if len(body) > 4 * 1024 * 1024:
        return {"state": "unparsable", "why": "the answer is over 4 MB", "prs": []}
    state, prs = forge_parse(body.decode("utf-8", "replace"))
    return {"state": state, "why": "" if state == "ok" else "the answer is not the JSON asked for", "prs": prs}


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_json(path, value):
    """Write PATH whole or not at all (a temporary file renamed onto it)."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(str(tmp), str(path))
    except OSError:
        try:   # nothing half-written is left behind
            tmp.unlink()
        except OSError:
            pass
        raise


def checks_data(tasks, state="not_asked", why="", asked=0, slug=None, answer=None):
    """The data of the component Checks: every open pull request of the tasks against its checks, the failing ones first."""
    mine = task_prs(tasks, slug)
    data = {"state": state, "why": why, "asked": asked, "every": ASK_EVERY, "seconds": FORGE_SECONDS, "count": len(mine), "names": [], "prs": []}
    if state != "ok":
        return data
    found = {p["n"]: p for p in answer or [] if isinstance(p, dict) and isinstance(p.get("n"), int)}
    rows, names = [], []
    for t, number, url in sorted(mine, key=lambda x: x[1]):
        p = found.get(number)
        if p is None:   # not open on the forge (merged or closed since): not an open pull request
            continue
        mine_checks = {}
        for name, result in p.get("checks") or []:
            if not isinstance(name, str) or result not in CHECK_RANK:
                continue
            if name not in mine_checks or CHECK_RANK[result] < CHECK_RANK[mine_checks[name]]:
                mine_checks[name] = result   # the same name twice (a matrix): the worse of the two
            if name not in names:
                names.append(name)
        rows.append((t, number, url, mine_checks, p.get("unread") or 0, [n for n, _ in p.get("checks") or []]))
    for t, number, url, got, unread, order in rows:
        c = [got.get(n, "missing") for n in names]
        failed = []
        for n in order:
            if got.get(n) == "fail" and n not in failed:
                failed.append(n)
        # the pull request's own checks decide its state (a name only another pull request reports is a "missing" cell, drawn as such);
        # an entry that could not be read, or no check at all, keeps it from passing
        worst = min([CHECK_RANK[x] for x in got.values()] + ([CHECK_RANK["missing"]] if unread or not got else []))
        pr_state = [k for k, v in CHECK_RANK.items() if v == worst][0]
        data["prs"].append({"task": t.get("id", ""), "title": t.get("title", ""), "pr": number, "url": url, "state": pr_state, "c": c,
                            "failed": failed, "unread": unread})
    data["prs"].sort(key=lambda p: (CHECK_RANK[p["state"]], p["pr"]))
    data["names"] = names
    return data


def checks_refresh(out, tasks, slug, now=None):
    """Checks for one refresh: asks the forge (once, FORGE_SECONDS at most) unless it was asked less than ASK_EVERY seconds ago, in
    which case the answer kept in OUT/checks.json is shown. No forge, no tool, no open pull request: nothing is asked."""
    now = int(time.time()) if now is None else now
    gh_prs = task_prs(tasks)
    if not gh_prs:   # only none (no_prs), or some address the kit cannot read (no_forge: the card says no open task links a pull request in this form)
        return checks_data(tasks, "no_forge" if task_prs(tasks, other=True) else "no_prs", slug=slug)
    if not slug:
        return checks_data(tasks, "no_forge")
    if not task_prs(tasks, slug):
        return checks_data(tasks, "no_prs", slug=slug)
    gh = shutil.which("gh")
    if not gh:
        return checks_data(tasks, "no_tool", "gh is not on PATH", slug=slug)
    kept = read_json(Path(out) / CHECKS_FILE)
    if isinstance(kept, dict) and kept.get("slug") == slug and isinstance(kept.get("asked"), int) and 0 <= now - kept["asked"] < ASK_EVERY \
            and isinstance(kept.get("state"), str) and isinstance(kept.get("prs"), list):
        answer = kept
    else:
        answer = dict(ask_forge(gh, slug), slug=slug, asked=now)
        try:
            write_json(Path(out) / CHECKS_FILE, answer)
        except OSError:
            pass
    return checks_data(tasks, answer["state"], answer.get("why", ""), answer["asked"], slug, answer.get("prs"))


def live_check_off(*texts):
    return any((m.group(1).lower() in ("off", "no", "false")) for m in (LIVE_CHECK_KEY.search(t or "") for t in texts) if m)


class _Timed:
    """A socket whose every wait ends at DEADLINE (time.monotonic()): each step gets the time left, never a fresh limit of its own.
    Why (UAK-215): a server that sent its handshake or its answer one byte at a time reset the per-step limit with every byte, and the
    worker of the request outlived the 3 s bound with its connection open (one thread per minute under --watch)."""
    __slots__ = ()
    deadline = 0.0

    def _left(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise socket.timeout("the time of the request is over")
        self.settimeout(left)

    def do_handshake(self, *a, **kw):
        self._left()
        return super().do_handshake(*a, **kw)

    def recv(self, *a, **kw):
        self._left()
        return super().recv(*a, **kw)

    def recv_into(self, *a, **kw):
        self._left()
        return super().recv_into(*a, **kw)

    def send(self, *a, **kw):
        self._left()
        return super().send(*a, **kw)

    def sendall(self, *a, **kw):
        self._left()
        return super().sendall(*a, **kw)


def miss_kind(exc):
    if isinstance(exc, ssl.SSLError) or isinstance(exc, ssl.CertificateError):
        return "tls"
    if isinstance(exc, socket.timeout):
        return "timeout"
    if isinstance(exc, ConnectionRefusedError):
        return "refused"
    if isinstance(exc, socket.gaierror):
        return "dns"
    return "error"


def http_answer(conn, path, seconds):
    """One GET of PATH on CONN (an http.client connection, not yet open), SECONDS at most in all: the status line and the headers are
    read, the body is not, a redirect is its code. {"t", "code", "ms", "miss"}; a miss has no code and no time. Every step of the
    connection (connect, TLS handshake, send, each read) waits only for the time left, so the worker ends by the bound and closes the
    connection whatever state it is in; nothing of the request outlives it."""
    box, started = {}, time.monotonic()
    deadline = started + seconds
    timed = type("TimedSocket", (_Timed, socket.socket), {"__slots__": (), "deadline": deadline})
    make = conn._create_connection   # http.client's own hook (socket.create_connection): the plain socket of the connection

    def connect(address, timeout=None, *rest):
        left = deadline - time.monotonic()
        if left <= 0:
            raise socket.timeout("the time of the request is over")
        raw = make(address, min(timeout or left, left), *rest)
        try:
            s = timed(fileno=raw.detach())
        except OSError:
            raw.close()
            raise
        s.settimeout(max(deadline - time.monotonic(), 0.001))
        return s
    conn._create_connection = connect
    ctx = getattr(conn, "_context", None)   # an https connection: the TLS socket that takes the plain one's place is timed too
    if ctx is not None:
        ctx.sslsocket_class = type("TimedSSLSocket", (_Timed, ctx.sslsocket_class), {"__slots__": (), "deadline": deadline})

    def go():
        try:
            conn.request("GET", path, headers={"User-Agent": "uak-dash", "Accept": "*/*", "Connection": "close"})
            r = conn.getresponse()
            box["code"] = r.status
            box["ms"] = int((time.monotonic() - started) * 1000)
        except BaseException as exc:  # noqa: BLE001  (the thread reports, never raises)
            box["miss"] = miss_kind(exc)   # the kind only: the exception's frames would keep the response, and its socket, open
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
    th = threading.Thread(target=go, daemon=True)
    th.start()
    th.join(seconds)
    if th.is_alive():
        th.join(0.5)   # the worker's own wait ends at the same deadline: it closes the connection and returns
        return {"t": int(time.time()), "code": None, "ms": None, "miss": "timeout"}
    t = int(time.time())
    if "code" in box:
        return {"t": t, "code": box["code"], "ms": box["ms"], "miss": ""}
    return {"t": t, "code": None, "ms": None, "miss": box.get("miss", "error")}


def probe(url):
    """The one request of the deployment check, or None when URL is not an https address with a host and no credentials (live_url).
    No redirect is followed, no cookie or credential is sent, no proxy is used, the certificate is verified (the default context)."""
    if not live_url(url):
        return None
    parts = urllib.parse.urlsplit(url)
    path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
    conn = http.client.HTTPSConnection(parts.hostname, parts.port or 443, timeout=PROBE_SECONDS, context=ssl.create_default_context())
    return http_answer(conn, path, PROBE_SECONDS)


def deploy_answers(value):
    """The kept answers that have the right shape, the last DEPLOY_KEEP."""
    out = []
    for a in value if isinstance(value, list) else []:
        if not isinstance(a, dict) or not isinstance(a.get("t"), int) or isinstance(a.get("t"), bool):
            continue
        code, ms, miss = a.get("code"), a.get("ms"), a.get("miss")
        if not (code is None or (isinstance(code, int) and not isinstance(code, bool) and 100 <= code <= 599)) \
                or not (ms is None or (isinstance(ms, int) and not isinstance(ms, bool) and ms >= 0)) \
                or not isinstance(miss, str) or (code is None) == (miss == ""):
            continue
        out.append({"t": a["t"], "code": code, "ms": ms, "miss": miss[:20]})
    return out[-DEPLOY_KEEP:]


def base_project_text(root):
    return git("show", "refs/uak/dash-base:.uak/PROJECT.md", cwd=root, check=False).decode("utf-8", "replace")


def deploy_data(base_text, local_text="", watch=False, answers=None, why=""):
    """The data of the component Deployment from the base's PROJECT.md: none (no Live-URL), invalid (not an https address without
    credentials), off (Live-Check: off), waiting (nothing kept yet), ok (the answers kept) or error (WHY: the answers could not be
    kept)."""
    m = LIVE_URL_KEY.search(base_text or "")
    raw = m.group(1).strip() if m else ""
    url = live_url(raw)
    data = {"state": "ok", "url": url or "", "watch": bool(watch), "every": ASK_EVERY, "seconds": PROBE_SECONDS, "keep": DEPLOY_KEEP,
            "answers": [], "last": None, "why": ""}
    if live_check_off(base_text, local_text):
        data["state"] = "off"
    elif ":" not in raw:   # no value, or a word such as `none`: no address
        data["state"] = "none"
    elif not url:
        data["state"] = "invalid"
        data["url"] = raw[:200]
    else:
        data["answers"] = list(answers or [])
        data["last"] = data["answers"][-1] if data["answers"] else None
        data["state"] = "ok" if data["answers"] else "waiting"
        if why:
            data["state"], data["why"] = "error", why
    return data


def deploy_refresh(out, root, watch, now=None):
    """Deployment for one refresh. Under --watch (WATCH) the base's Live-URL is asked once unless the last kept answer, or the last
    request of this run (DEPLOY_RUN, in memory), is less than ASK_EVERY seconds old; the answer joins the last DEPLOY_KEEP in
    OUT/deploy.json. When that file cannot be written (a full disk, a read-only directory) the rule still holds, the answers of the
    run stay in memory and the data says they could not be kept (state error, with why). Without --watch nothing is asked."""
    now = int(time.time()) if now is None else now
    base = base_project_text(root)
    data = deploy_data(base, read(Path(root) / ".uak/PROJECT.md"), watch)
    if data["state"] not in ("ok", "waiting"):
        return data
    kept = read_json(Path(out) / DEPLOY_FILE)
    answers = deploy_answers(kept.get("answers")) if isinstance(kept, dict) and kept.get("url") == data["url"] else []
    run = DEPLOY_RUN.get(data["url"])
    if run and run["why"]:   # this run could not keep its answers: its memory decides (the time of its last request, its answers)
        answers = run["answers"]
    recent = (answers and 0 <= now - answers[-1]["t"] < ASK_EVERY) or (run and run["why"] and 0 <= now - run["asked"] < ASK_EVERY)
    if watch and not recent:
        got = probe(data["url"])
        if got:
            answers = (answers + [got])[-DEPLOY_KEEP:]
            run = DEPLOY_RUN[data["url"]] = {"asked": now, "answers": answers, "why": ""}
            try:
                write_json(Path(out) / DEPLOY_FILE, {"url": data["url"], "answers": answers})
            except OSError as exc:
                last = "%d in %d ms" % (got["code"], got["ms"]) if got["code"] is not None else "a miss (%s)" % got["miss"]
                run["why"] = "the answers could not be kept in %s beside the page (%s); the last answer: %s, asked again in a minute" \
                    % (DEPLOY_FILE, exc.strerror or type(exc).__name__, last)
    return deploy_data(base, read(Path(root) / ".uak/PROJECT.md"), watch, answers, run["why"] if run else "")


# Mode (sprint or marathon) is a PROJECT.md key; claims' meta/config.md has it only when the engine wrote one.
# Why (QA round C, 2026-11-14, C-12): the page reported mode "" for a sprint project. \r: a CRLF PROJECT.md (Windows).
MODE_KEY = re.compile(r"(?m)^[-* ]*\**Mode\**:\**[ \t]*`?([A-Za-z]+)`?[ \t\r]*$")


def project_mode(text):
    match = MODE_KEY.search(text or "")
    return match.group(1).lower() if match else ""


def base_mode(root):
    return project_mode(git("show", "refs/uak/dash-base:.uak/PROJECT.md", cwd=root, check=False).decode("utf-8", "replace"))


NAME_KEY = re.compile(r"^\s*(?:-\s*)?\**(?:Project|Project-Name|Name)\**\s*:\s*(.+?)\s*$", re.M | re.I)


def project_name(root):
    """The PROJECT's name, never a linked worktree's folder: what `.uak/PROJECT.md` declares (`Project: NAME`), else the
    repository name of the base remote, else the main checkout's folder (the parent of the common git dir)."""
    text = read(Path(root) / ".uak/PROJECT.md") if (Path(root) / ".uak/PROJECT.md").is_file() else ""
    m = NAME_KEY.search(text or "")
    if m and m.group(1).strip():
        return m.group(1).strip().strip("`\"'")[:60]
    remote = os.environ.get("UAK_REMOTE", "origin")
    url = git("config", "--get", "remote.%s.url" % remote, cwd=root, check=False).decode("utf-8", "replace").strip()
    tail = re.split(r"[/:\\]", url.rstrip("/\\"))[-1] if url else ""
    tail = tail[:-4] if tail.endswith(".git") else tail
    if tail:
        return tail
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=root, check=False).decode().strip()
    if common:
        c = Path(common)
        name = (c.parent if c.name == ".git" else c).name
        return name[:-4] if name.endswith(".git") else name
    return Path(root).name


def page_version(template):
    """A short hash of the page's file: the page compares it with the one in data.js and reloads itself when a newer page was written."""
    import hashlib
    return hashlib.sha1(Path(template).read_bytes()).hexdigest()[:12]


def base_commits(root):
    """Commits reachable from the base branch the page was read against (`git rev-list --count refs/uak/dash-base`); None when
    that ref is not there, so the share card leaves the figure out instead of showing a made-up zero."""
    out = git("rev-list", "--count", "refs/uak/dash-base", cwd=root, check=False).strip()
    return int(out) if out.isdigit() else None


def workspace_data(root, keep=None):
    """The same dashboard model, including a clearly labelled offline/local-plan state. `keep` (a dict, UAK-156): the
    claims copy and what was read beside it stay on disk and are put in it, for a caller that builds the model again
    from them (it removes the folder); without it the copy is removed here."""
    remote = os.environ.get("UAK_REMOTE", "origin")
    configured = git("config", "--get", "remote.%s.url" % remote, cwd=root, check=False).strip()
    extracted = None
    warning = "No remote is connected. Showing the local plan."
    if configured:
        try:
            extracted, backlog = snapshot(root)
            data = build(extracted, backlog, project_name(root))
            data.update(source="remote", connection="ok", warning="", refresh=20, live_url=base_live_url(root))
            commits = base_commits(root)
            if commits is not None:
                data["commits"] = commits
            data["mode"] = data.get("mode") or base_mode(root)
            data["viewer"] = viewer_of(root, data)
            if keep is not None:
                keep.update(dir=str(extracted), backlog=backlog, live_url=data["live_url"], base_mode=data["mode"])
                extracted = None
            return data
        except (OSError, RuntimeError, subprocess.SubprocessError):
            # A remote that exists but cannot be read is a different problem from no remote at all.
            warning = "Coordination could not refresh. Showing the local plan."
        finally:
            if extracted:
                shutil.rmtree(extracted, ignore_errors=True)
    with tempfile.TemporaryDirectory(prefix="uak-local-dashboard-") as folder:
        data = build(Path(folder), read(Path(root) / ".uak/TASKS.md"), project_name(root))
    data.update(source="local", connection="unreachable" if configured else "none", warning=warning, refresh=20,
                live_url=project_live_url(read(Path(root) / ".uak/PROJECT.md")))
    data["viewer"] = viewer_of(root, data)
    return data


def backlog_tasks(text):
    tasks, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^## ([A-Z][A-Z0-9]*-\d+)\s*[·—-]*\s*(.*)$", line)
        if m:
            cur = m.group(1)
            tasks[cur] = {"id": cur, "title": m.group(2).strip(), "priority": "", "paths": "", "depends": "", "estimate": ""}
            continue
        if line.startswith("# "):
            cur = None
        if cur:
            s = re.sub(r"\*\*", "", line).strip().lstrip("-").strip()
            for key, name in (("Priority", "priority"), ("Paths", "paths"), ("Depends on", "depends"), ("Estimate", "estimate")):
                if s.startswith(key + ":"):
                    tasks[cur][name] = s.split(":", 1)[1].strip()
    return tasks


def human_of(name, humans):
    m = re.match(r"^(.*)-[A-Za-z0-9]+$", name)
    base = m.group(1) if m and not re.search(r"-[A-Za-z0-9]+$", m.group(1)) else name
    return humans.get(name) or base


def ci_failed(c, tid, since):
    """Failed checks pr-sync told about the task since the tip was recorded (messages from `github` to task:ID,
    "#N CI failed: NAME URL"); same rule as review_ci_failed in lib/status.sh. pr-sync stores no SHA and no passes: the
    message time against the tip's time ties a failure to this tip. Returns "NAME" or "NAME +N", and when it was told."""
    names, first_at = [], 0
    for line in read(c / "inbox/log.md").splitlines():
        if not line.startswith("- "):
            continue
        p = line[2:].split(" | ", 6)
        if len(p) < 7 or p[2] != "github" or p[5] != tid or not p[1].isdigit() or int(p[1]) < since:
            continue
        for seg in p[6].split("CI failed: ")[1:]:
            name = seg.split(" https://")[0].split(" · ")[0]
            if name not in names:
                names.append(name)
                first_at = first_at or int(p[1])
    if not names:
        return "", 0
    return names[0] + (" +%d" % (len(names) - 1) if len(names) > 1 else ""), first_at


def review_substate(c, tid, rec, now, lease):
    """What a task in REVIEW waits for: the same words and rules as review_substate in lib/status.sh (the test compares
    them on one fixture). Derived from claims: Task-Tip, reviews/ID.md, reviews/ID.reviewing, queue/ID.md, messages
    (a failed check pr-sync told) and the worklog's `done` and `review` events. Returns kind, text, since, rounds, rejects, late."""
    tip = rec.get("Task-Tip", "")
    last_done = num(rec.get("Updated"))
    rounds = rejects = 0
    wl = c / rec.get("Worklog", "") if rec.get("Worklog") else None
    if wl and wl.is_file():
        for line in read(wl).splitlines():
            m = re.match(r"^- (\d+) \| [^|]*\| [^|]*\| ?(.*)$", line.rstrip("\r"))
            if not m:
                continue
            text = m.group(2)
            if text.startswith("done;"):
                last_done = int(m.group(1))
            elif text.startswith("review; reject;"):
                rounds += 1
                rejects += 1
            elif text.startswith("review; "):
                rounds += 1
    rv = fields(read(c / "reviews" / (tid + ".md")))
    lk = fields(read(c / "reviews" / (tid + ".reviewing")))
    rsha, verdict = rv.get("SHA", ""), rv.get("Verdict", "")
    rtime = num(rv.get("Reviewed")) or last_done
    if rsha and rsha == tip and verdict == "approve":
        q = fields(read(c / "queue" / (tid + ".md")))
        ci, ci_at = ci_failed(c, tid, last_done)
        if q.get("State") == "HUMAN":
            kind, text, since = "human", "approved, waiting for a human merge" + (": " + q["Reason"] if q.get("Reason") else ""), num(q.get("Updated")) or rtime
        elif ci:
            kind, text, since = "cifail", "approved, CI failed: " + ci, ci_at
        else:
            kind, text, since = "owner", "approved, waiting for the owner to merge", rtime
    elif rsha and rsha == tip:
        kind, text, since = "changes", "changes requested (round %d)" % rounds, rtime
    elif lk.get("Reviewer") and lk.get("SHA", "") == tip and now < num(lk.get("Until")):
        kind, text, since = "review", "in review by " + lk["Reviewer"], num(lk.get("Started")) or last_done
    elif rsha:
        kind, text, since = "rereview", "re-review (round %d)" % (rounds + 1), last_done
    else:
        kind, text, since = "waiting", "waiting for a reviewer", last_done
    return {"kind": kind, "text": text, "since": since, "rounds": rounds, "rejects": rejects,
            "late": bool(lease and since and now - since > lease)}


def harnesses(c, tid):
    """Who ran the task, on which harness and model (UAK-118 task-session records)."""
    out = []
    for d in sorted((c / "meta/task-sessions" / tid).glob("agent-*")):
        h = m = ""
        for f in sorted(d.glob("session-*.md")):
            r = fields(read(f))
            h, m = r.get("Harness", h), r.get("Model", m)
        if h or m:
            out.append({"agent": d.name[len("agent-"):], "harness": h or "unknown", "model": m or "unknown"})
    return out


def review_lease(project):
    """The review lease as status.sh review_lease_of: UAK_LEASE_SECONDS, else Lease-Seconds, else 1800; Review-Lease-Seconds, else 4 x the lease."""
    lease = 0
    for v in (os.environ.get("UAK_LEASE_SECONDS"), project.get("Lease-Seconds")):
        n = num(v) if str(v or "").strip().isdigit() else 0
        lease = lease or n
        if lease:
            break
    lease = lease or 1800
    v = str(project.get("Review-Lease-Seconds") or "").strip()
    return int(v) if v.isdigit() and int(v) > 0 else 4 * lease


def event_times(*texts):
    """UAK-211: the event's (start, deadline) epochs, 0 when not set: `Start-Epoch` and `Deadline-Epoch`, which `uak clock --write`
    puts in PROJECT.md (bullets and bold tolerated), read from the first text that has them. Never invented, never guessed."""
    out = []
    for key in ("Start-Epoch", "Deadline-Epoch"):
        value = 0
        for text in texts:
            m = re.search(r"^[-* ]*(?:\*\*)?%s:?(?:\*\*)?:? *`?(\d+)" % key, text or "", re.M)
            if m and int(m.group(1)) > 0:
                value = int(m.group(1))
                break
        out.append(value)
    return out[0], out[1]


def build(c, backlog_text, repo, root=None):
    now = int(time.time()) if not os.environ.get("UAK_NOW") else int(os.environ["UAK_NOW"])
    cfg = fields(read(c / "meta/config.md"))
    # The base branch's PROJECT.md (--claims: the checkout's, no fetch): where Lease-Seconds and Review-Lease-Seconds live.
    project_text = read(c / BASE_PROJECT) if (c / BASE_PROJECT).exists() else read(Path(root) / ".uak/PROJECT.md") if root else ""
    project = fields(project_text)
    presence = num(cfg.get("Presence-Seconds"), PRESENCE)
    plan = backlog_tasks(backlog_text + "\n" + read(c / "backlog/TASKS.md"))
    amended = backlog_tasks(read(c / "backlog/AMEND.md"))
    for k, v in amended.items():
        plan.setdefault(k, v).update({x: y for x, y in v.items() if y})

    # Tasks: the backlog, with the state and records from claims.
    tasks = {}
    for k, v in plan.items():
        tasks[k] = dict(v, state="AVAILABLE", owner="", pr="", progress="", progress_changed=0, updated=0, stalled=0)
    for f in sorted((c / "tasks").glob("*.md")):
        r = fields(read(f))
        tid = r.get("ID", f.stem)
        t = tasks.setdefault(tid, {"id": tid, "title": "", "priority": r.get("Priority", ""), "paths": r.get("Paths", ""), "depends": ""})
        t.update(state=r.get("State", "AVAILABLE"), owner=r.get("Owner", ""), pr=r.get("PR", ""), progress=r.get("Progress", ""),
                 progress_changed=num(r.get("Progress-Changed")), updated=num(r.get("Updated")), lease=num(r.get("Lease-Until")),
                 next=r.get("Next", ""), away=num(r.get("Away")), outside=r.get("Integrated-Outside") == "yes",
                 participants=r.get("Participants", ""), harnesses=harnesses(c, tid))
        if t["state"] == "REVIEW":
            lease_s = review_lease(project)
            t["sub"] = review_substate(c, tid, r, now, lease_s)
        if not t.get("paths"):
            t["paths"] = r.get("Paths", "")
        stall = num(cfg.get("Stall-Seconds"), STALL)
        if t["state"] == "CLAIMED" and t["progress_changed"] and now - t["progress_changed"] >= stall:
            t["stalled"] = (now - t["progress_changed"]) // 60

    # Messages.
    msgs = []
    for p in rows(read(c / "inbox/log.md"), 7):
        if len(p) < 7:
            continue
        msgs.append({"n": num(p[0]), "t": num(p[1]), "from": p[2], "to": [x for x in p[3].split(",") if x], "kind": p[4],
                     "task": "" if p[5] == "-" else p[5], "text": p[6]})

    # Agents: every identity seen anywhere, with presence.
    humans, seen, ended, sessions, events, checkpoints, started = {}, {}, {}, {}, {}, {}, {}
    for f in (c / "meta/agents").glob("*.md"):
        r = fields(read(f))
        n = f.stem
        seen[n] = max(seen.get(n, 0), num(r.get("Updated")))
        if r.get("Human") and r["Human"] != n:
            humans[n] = r["Human"]
        ended[n] = num(r.get("Session-Ended"))
        sessions[n], events[n], checkpoints[n], started[n] = num(r.get("Sessions")), num(r.get("Events")), num(r.get("Checkpoints")), num(r.get("Started"))
    for f in (c / "inbox/read").glob("*.md"):
        seen[f.stem] = max(seen.get(f.stem, 0), num(fields(read(f)).get("Updated")))
    sent = {}
    for m in msgs:
        seen[m["from"]] = max(seen.get(m["from"], 0), m["t"])
        sent[m["from"]] = sent.get(m["from"], 0) + 1
    retired = {f.stem for f in (c / "meta/retired").glob("*.md")}
    bare = {n for n in seen if not re.search(r"-[A-Za-z0-9]+$", n)}
    human_names = {n for n in bare if any(x.startswith(n + "-") for x in seen)} | set(humans.values())
    verdicts = {}
    for m in msgs:
        if m["kind"] in ("approve", "reject"):
            verdicts[m["from"]] = verdicts.get(m["from"], 0) + 1
    agents = []
    for n in sorted(seen):
        if n in ("scheduler", "github", ""):
            continue
        last = seen[n]
        if n in retired:
            status = "retired"
        elif ended.get(n, 0) >= last and ended.get(n, 0):
            status = "away"
        elif now - last <= presence:
            status = "online"
        elif now - last <= 3 * 3600:
            status = "recent"
        else:
            status = "offline"
        cur = [t for t in tasks.values() if t.get("owner") == n and t["state"] in ("CLAIMED", "BLOCKED", "REVIEW")]
        agents.append({"name": n, "human": human_of(n, humans), "is_human": n in human_names, "last_seen": last, "status": status,
                       "tasks": [{"id": t["id"], "state": t["state"]} for t in cur], "sessions": sessions.get(n, 0),
                       "events": events.get(n, 0), "checkpoints": checkpoints.get(n, 0), "messages": sent.get(n, 0),
                       "verdicts": verdicts.get(n, 0), "started": started.get(n, 0)})

    # Reviews, locks, queue.
    reviews = []
    for f in (c / "reviews").glob("*.md"):
        r = fields(read(f))
        reviews.append({"task": r.get("ID", f.stem), "verdict": r.get("Verdict", ""), "reviewer": r.get("Reviewer", ""),
                        "sha": r.get("SHA", "")[:7], "at": num(r.get("Reviewed"))})
    locks = []
    for f in (c / "reviews").glob("*.reviewing"):
        r = fields(read(f))
        if num(r.get("Until")) > now:
            locks.append({"task": f.stem, "reviewer": r.get("Reviewer", ""), "until": num(r.get("Until"))})
    queue = []
    for f in (c / "queue").glob("*.md"):
        r = fields(read(f))
        if r.get("State") not in ("INTEGRATED", "") or r.get("Reason"):
            if r.get("State") != "INTEGRATED":
                queue.append({"task": r.get("Task", f.stem), "state": r.get("State", ""), "reason": r.get("Reason", ""), "at": num(r.get("Updated"))})
    # Open review offers: the last review message per REVIEW task with no verdict on its tip.
    offers = []
    tips = {f.stem: fields(read(f)).get("Task-Tip", "") for f in (c / "tasks").glob("*.md")}
    vsha = {r["task"]: r["sha"] for r in reviews}
    for t in tasks.values():
        if t["state"] != "REVIEW":
            continue
        tip = tips.get(t["id"], "")
        if tip and vsha.get(t["id"], "") == tip[:7]:
            continue
        last = [m for m in msgs if m["kind"] == "review" and m["task"] == t["id"]]
        if last:
            offers.append({"task": t["id"], "to": last[-1]["to"], "since": last[-1]["t"], "owner": t["owner"]})

    # Black box.
    bb = []
    usage = {}
    for f in sorted((c / "blackbox").glob("*.md")):
        for p in rows(read(f)):
            if len(p) < 8:
                continue
            row = {"time": p[0], "kit": p[1], "harness": p[2], "source": p[4], "kind": p[5], "command": p[6], "what": p[7],
                   "fix": (p[8] if len(p) > 8 else "").replace("fix: ", "")}
            if row["kind"] == "usage":
                for kv in row["what"].split():
                    k, _, v = kv.partition(":")
                    if v.isdigit():
                        u = usage.setdefault(row["harness"], {})
                        u[k] = u.get(k, 0) + int(v)
                continue
            bb.append(row)
    bb.sort(key=lambda r: r["time"])

    decisions = [{"t": num(p[0]), "kind": p[1] if len(p) > 1 else "", "who": p[2] if len(p) > 2 else "", "text": " | ".join(p[3:])}
                 for p in rows(read(c / "DECISIONS.md")) if p and p[0].isdigit()]
    # UAK-320: a lesson is text from a person or an agent: read as bytes (a bad byte stays one, never U+FFFD), a record is one "\n"
    # line (not what str.splitlines() calls one: U+2028 and 0x1C..0x1E would cut it), and every field passes the one cleaner once,
    # here (lib/untrusted.py). The epoch is a number (num: 0 when it is not one), so it needs no clean.
    untrusted = ask_module("untrusted", "untrusted.py")
    lessons, gone = [], set()
    try:
        lesson_text = (c / "memory/LESSONS.md").read_bytes().decode("utf-8", "surrogateescape")
    except OSError:
        lesson_text = ""
    for line in lesson_text.split("\n"):
        line = line[:-1] if line.endswith("\r") else line   # a CRLF record: the CR is the line's end, not the text's
        if not line.startswith("- "):
            continue
        p = line[2:].split(" | ")
        p = p[:5] + [" | ".join(p[5:])] if len(p) > 6 else p
        if len(p) >= 6:
            if p[5].strip().startswith("forget #"):
                gone.add(p[5].strip()[8:])
            else:
                lessons.append({"n": p[0], "t": num(p[1]), "agent": p[2], "task": p[3], "paths": p[4], "text": p[5]})
    lessons = [x for x in lessons if x["n"].strip() not in gone]
    for x in lessons:
        for k in ("n", "agent", "task", "paths", "text"):
            x[k] = untrusted.clean(x[k], 1000).strip()

    tokens = {"total": 0, "by_task": {}, "by_harness": {}, "by_scope": {}, "by_model": {}, "by_kind": {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0}}
    for f in (c / "tokens").glob("*.md"):
        for p in rows(read(f)):
            if len(p) >= 9 and p[5].isdigit():
                t = sum(num(x) for x in p[5:9])
                tokens["total"] += t
                for key, val in (("by_task", p[0]), ("by_harness", p[1]), ("by_scope", p[3]), ("by_model", p[2])):
                    tokens[key][val] = tokens[key].get(val, 0) + t
                for key, val in zip(("input", "cache_write", "cache_read", "output"), p[5:9]):
                    tokens["by_kind"][key] += num(val)

    states = {}
    for t in tasks.values():
        states[t["state"]] = states.get(t["state"], 0) + 1
    live = [t for t in tasks.values() if t["state"] != "CANCELLED"]
    weight = {"INTEGRATED": 1.0, "REVIEW": 0.8, "CLAIMED": 0.4, "BLOCKED": 0.3}
    progress = {"done": round(100 * states.get("INTEGRATED", 0) / max(1, len(live))),
                "weighted": round(100 * sum(weight.get(t["state"], 0) for t in live) / max(1, len(live))),
                "total": len(live), "states": states,
                "outside": sum(1 for t in live if t["state"] == "INTEGRATED" and t.get("outside"))}
    freeze = num(cfg.get("Freeze-Epoch"))
    # UAK-211: the event's start and deadline, from the base branch's PROJECT.md (what `uak clock --write` wrote), else the claims' config.
    ev_start, ev_deadline = event_times(read(c / BASE_PROJECT) if (c / BASE_PROJECT).exists() else read(Path(root) / ".uak/PROJECT.md") if root else "", read(c / "meta/config.md"))
    # UAK-166: what the components read: the lease the review share divides by and the event's start (the first agent or message seen).
    review_s = review_lease(project)
    began = [v for v in started.values() if v] + [m["t"] for m in msgs[:1]]
    # The stories: every task that is not closed, plus the last TL_EMBED_INTEGRATED closed ones (by last move), compact.
    # Why bounded: a busy repo has 100+ tasks and data.js is re-read every refresh; older stories stay in `uak timeline ID`.
    ctx = tl_ctx(c, msgs, None)
    recs = {}
    for f in (c / "tasks").glob("*.md"):
        r = fields(read(f))
        recs[r.get("ID", f.stem)] = r
    closed = sorted((t for t in tasks.values() if t["state"] in ("INTEGRATED", "CANCELLED") and t["id"] in recs),
                    key=lambda t: -(t.get("updated") or 0))
    keep = [t["id"] for t in tasks.values() if t["state"] not in ("INTEGRATED", "CANCELLED")] + [t["id"] for t in closed[:TL_EMBED_INTEGRATED]]
    cache, timelines = {}, {}
    for tid in keep:
        timelines[tid] = compact_timeline(timeline(ctx, tid, recs.get(tid, {"State": tasks[tid]["state"], "Owner": tasks[tid].get("owner", "")}), now, root, cache))
    return {"repo": repo, "generated": now, "mode": cfg.get("Mode", ""), "freeze": freeze, "event": {"start": ev_start, "deadline": ev_deadline}, "progress": progress,
            "tasks": sorted(tasks.values(), key=lambda t: t["id"]), "agents": agents, "messages": msgs[-600:],
            "reviews": reviews, "locks": locks, "queue": queue, "offers": offers, "blackbox": bb[-400:], "usage": usage,
            "decisions": decisions[-60:], "lessons": lessons[-60:], "tokens": tokens,
            "review_lease": review_s, "started": min(began) if began else 0,
            # UAK-212: what build knows without asking anyone; `uak dash` replaces both with checks_refresh and deploy_refresh.
            "checks": checks_data(list(tasks.values())), "deploy": deploy_data(project_text),
            "timelines": timelines, "timeline_bound": {"embedded": len(timelines), "tasks": len(tasks), "closed_kept": TL_EMBED_INTEGRATED}}


# ---- A task's whole story (UAK-120): `uak timeline ID` and the dashboard's card dialog share these functions. ----
TL_EMBED_INTEGRATED = 15   # the page embeds the stories of every open task plus the last N closed ones (bounded data.js)


def tl_history(text):
    """The worklog's `## History` lines: '- epoch | STATE | actor | text [| Harness: h] [| Model: m]'. Harness and
    model are 'unknown' for events written before UAK-118: never a guess."""
    out, started = [], False
    for line in text.replace("\r", "").split("\n"):
        if line.startswith("## History"):
            started = True
            continue
        if not started:
            continue
        m = re.match(r"^- (\d+) \| ([A-Z]+) \| ([^|]*?) \| (.*)$", line)
        if not m:
            continue
        body, harness, model = m.group(4), "unknown", "unknown"
        mm = re.search(r" \| Model: (\S.*)$", body)
        if mm:
            model, body = mm.group(1).strip(), body[:mm.start()]
        mh = re.search(r" \| Harness: (\S.*)$", body)
        if mh:
            harness, body = mh.group(1).strip(), body[:mh.start()]
        out.append({"epoch": int(m.group(1)), "state": m.group(2), "actor": m.group(3).strip(), "text": body.strip(),
                    "harness": harness, "model": model})
    return out


def tl_ctx(c, msgs, decisions=None):
    """Everything a story needs that is not per task, read once: worklog histories by task, messages, DECISIONS rows,
    the ledger by task, tokens by task, the backlog's amendments."""
    c = Path(c)
    wl = {}
    for f in sorted((c / "worklog").glob("*.md")):
        text = read(f)
        m = re.search(r"[·]\s*([A-Z][A-Z0-9]*-\d+)\s*$", text.replace("\r", "").split("\n", 1)[0])
        if m:
            wl.setdefault(m.group(1), []).extend(tl_history(text))
    ledger = {}
    for f in sorted((c / "metrics").glob("*.tsv")):
        for line in read(f).replace("\r", "").split("\n"):
            p = line.split("\t")
            if len(p) >= 8 and not p[0].startswith("#") and p[2] not in ("", "-"):
                ledger.setdefault(p[2], []).append({"epoch": num(p[0]), "cmd": p[1], "rc": p[3], "code": p[4], "agent": p[6]})
    decs = []
    for p in rows(read(c / "DECISIONS.md")):
        if p and p[0].isdigit() and len(p) >= 4:
            decs.append({"t": int(p[0]), "kind": p[1], "who": p[2], "text": " | ".join(p[3:])})
    tokens = {}
    for f in (c / "tokens").glob("*.md"):
        for p in rows(read(f)):
            if len(p) >= 9 and p[5].isdigit():
                tokens[p[0]] = tokens.get(p[0], 0) + sum(num(x) for x in p[5:9])
    return {"c": c, "wl": wl, "msgs": msgs, "decs": decs, "ledger": ledger, "tokens": tokens}


def tl_files(root, old, new, cache):
    """Files changed between two tips, when both commits are in the repository at hand; else None."""
    key = (old, new)
    if key in cache:
        return cache[key]
    out = None
    if root and old and new:
        try:
            if all(run_git("cat-file", "-e", x + "^{commit}", cwd=root).returncode == 0 for x in (old, new)):
                r = run_git("diff", "--name-only", old, new, cwd=root)
                if r.returncode == 0:
                    out = [x for x in r.stdout.decode("utf-8", "replace").splitlines() if x]
        except RuntimeError:
            out = None
    cache[key] = out
    return out


def tl_reviews_history(root, tid):
    """The review file is one per task, overwritten: earlier verdicts live in the claims branch history. Returns
    (list of {verdict, sha, reviewer, at}, note); the note says when the history is not at hand."""
    if not root:
        return [], "unavailable: claims read from a directory, not from the claims branch"
    ref = "refs/uak/dash-claims"
    if run_git("rev-parse", "-q", "--verify", ref, cwd=root).returncode != 0:
        return [], "unavailable: the claims branch is not fetched here"
    r = run_git("log", "--format=%H", "-n", "40", ref, "--", "reviews/%s.md" % tid, cwd=root)
    out = []
    for h in r.stdout.decode("utf-8", "replace").split():
        f = fields(run_git("show", "%s:reviews/%s.md" % (h, tid), cwd=root).stdout.decode("utf-8", "replace"))
        if f.get("Verdict"):
            out.append({"verdict": f["Verdict"], "sha": f.get("SHA", ""), "reviewer": f.get("Reviewer", ""), "at": num(f.get("Reviewed"))})
    return out, "git log of reviews/%s.md on the claims branch: %d version%s" % (tid, len(out), "" if len(out) == 1 else "s")


def timeline(ctx, tid, rec, now, root=None, cache=None, history_root=None):
    """The story of one task: lines in order, each with its gap, agent, model and harness; totals from the same lines."""
    cache = {} if cache is None else cache
    c, hist = ctx["c"], sorted(ctx["wl"].get(tid, []), key=lambda e: e["epoch"])
    sess = {h["agent"]: h for h in harnesses(c, tid)}
    lines, seq = [], [0]

    def add(epoch, kind, agent, text, detail="", model="unknown", harness="unknown", sha=""):
        sx = sess.get(agent, {})
        if model == "unknown":
            model = sx.get("model", "unknown")
        if harness == "unknown":
            harness = sx.get("harness", "unknown")
        seq[0] += 1
        lines.append({"epoch": epoch, "kind": kind, "agent": agent or "-", "model": model, "harness": harness, "text": text,
                      "detail": detail, "sha": sha, "_s": seq[0]})

    # Planned and amended, by whom (DECISIONS).
    for d in ctx["decs"]:
        words = re.findall(r"[A-Z][A-Z0-9]*-\d+", d["text"])
        if d["kind"] == "plan" and tid in words and "added" in d["text"][:20]:
            add(d["t"], "plan", d["who"], "planned" + (" with %d other task%s" % (len(words) - 1, "" if len(words) == 2 else "s") if len(words) > 1 else ""))
        elif d["kind"] == "plan --amend" and tid in words:
            add(d["t"], "amend", d["who"], "plan amended", d["text"].split("amended:", 1)[-1].strip()[:600])
        elif d["kind"] == tid:
            add(d["t"], "decision", "-", "decision recorded", (d["who"] + (" | " + d["text"] if d["text"] else ""))[:600])
        elif d["kind"] == "allow" and tid in words:
            add(d["t"], "human", d["who"], "allowed by a human", d["text"][:600])
    msgs = [m for m in ctx["msgs"] if m["task"] == tid or ("task:" + tid) in m["to"]]
    used = set()
    verdict_seen, last_reviewed_sha, rejected_before, prev_actor_claim, last_state, lease_end = [], "", 0, None, "", 0
    rounds = rejects = 0
    red_seen, handed_to = set(), ""
    for e in hist:
        t, st, who = e["text"], e["state"], e["actor"]
        kw = dict(model=e["model"], harness=e["harness"])
        if lease_end and e["epoch"] > lease_end and not t.startswith("heartbeat"):
            add(lease_end, "expired", prev_actor_claim or "-", "lease expired: no heartbeat before the next move", "")
        if not t.startswith("heartbeat"):
            lease_end = 0
        if t.startswith("claim"):
            if prev_actor_claim and who != prev_actor_claim and last_state not in ("AVAILABLE", "CANCELLED", "INTEGRATED", "") and handed_to != who:
                add(e["epoch"], "takeover", who, "took the task over from %s" % prev_actor_claim, **kw)
            add(e["epoch"], "claim", who, "claimed" if not t.startswith("claim resumed") else "claim resumed in a new worktree",
                t.split("next:", 1)[1].strip() if "next:" in t else "", **kw)
            prev_actor_claim, handed_to = who, ""
        elif t.startswith("checkpoint"):
            add(e["epoch"], "checkpoint", who, "checkpoint", t.split("next:", 1)[1].strip() if "next:" in t else "", **kw)
        elif t.startswith("heartbeat"):
            mm = re.search(r"lease until (\d+)", t)
            lease_end = int(mm.group(1)) if mm else 0
            add(e["epoch"], "lease", who, "heartbeat, lease renewed" + (" until %s" % utc(lease_end) if lease_end else ""), **kw)
        elif t.startswith("done;"):
            ev = t.split("evidence: ", 1)[1] if "evidence: " in t else ""
            pr = re.search(r"PR (\S+?)(?:;|$)", t)
            ev = re.sub(r"; reviewer: .*$", "", ev)
            main_ev = ev.split(" · red at ")[0]
            for sha, why in re.findall(r"red at ([0-9a-f]{4,40}): (.*?)(?= · red at |$)", ev):
                if sha in red_seen:
                    continue   # the engine copies every earlier red into each resubmit's evidence: one red per SHA, when first seen
                red_seen.add(sha)
                add(e["epoch"], "red", who, "red recorded at %s" % sha[:7], why.strip(), **kw)
            tip = ""
            for m in msgs:
                if m["kind"] == "review" and m["from"] == who and abs(m["t"] - e["epoch"]) <= 120 and id(m) not in used:
                    mt = re.search(r"SHA ([0-9a-f]{40})", m["text"])
                    if mt:
                        tip = mt.group(1)
                        used.add(id(m))
                        break
            add(e["epoch"], "done", who, "done, PR %s" % (pr.group(1) if pr else "-") + (" · tip %s" % tip[:7] if tip else ""),
                main_ev, sha=tip, **kw)
            if verdict_seen:
                prior = verdict_seen[-1]
                files = tl_files(root, last_reviewed_sha, tip, cache)
                if not tip:
                    fx = "the tip's SHA was not recorded"
                elif files is None:
                    fx = "files changed: not available here (the base repo lacks one of the commits)"
                else:
                    fx = "files changed (%d): %s" % (len(files), ", ".join(files[:12]) + (" …" if len(files) > 12 else ""))
                add(e["epoch"], "tip", who, "new tip %s after %s by %s" % (tip[:7] or "?", "a reject" if prior[0] == "reject" else "an approval", prior[1]),
                    fx, sha=tip, **kw)
        elif t.startswith("review;"):
            mm = re.match(r"review; (approve|reject)(?:; SHA ([0-9a-f]+))?(?:; reviewer (\S+))?", t)
            if not mm:
                add(e["epoch"], "note", who, t[:200], **kw)
                continue
            verdict, sha, rv = mm.group(1), mm.group(2) or "", mm.group(3) or who
            reason = ""
            for m in msgs:
                if m["kind"] == verdict and m["from"] == who and abs(m["t"] - e["epoch"]) <= 120 and (not sha or sha[:7] in m["text"]):
                    reason = re.sub(r"^(Rejected|Approved) SHA \S+ by \S+\s*(?:[·.]\s*)?", "", m["text"]).strip() if verdict == "reject" else ""
                    break
            if verdict == "reject" and not reason:
                reason = "reason not recorded"
            rounds += 1
            rejects += verdict == "reject"
            verdict_seen.append((verdict, rv))
            last_reviewed_sha = sha
            add(e["epoch"], verdict, rv, ("rejected" if verdict == "reject" else "approved") + (" %s" % sha[:7] if sha else "") + (" (round %d)" % rounds),
                reason, sha=sha, **kw)
        elif t.startswith("merge rechazado"):
            add(e["epoch"], "human", who, "merge refused: a human has to merge", t.split(";", 1)[1].strip() if ";" in t else "", **kw)
        elif t.startswith("merge;"):
            add(e["epoch"], "merge", who, "merged by the gate", t.split(";", 1)[1].strip(), **kw)
        elif t.startswith("integrate"):
            unrev = "unreviewed" in t
            add(e["epoch"], "integrate", who, "integrated" + (" · Unreviewed" if unrev else "") + (" · outside the gate" if "outside the gate" in t else ""),
                t.split(";", 1)[1].strip(), **kw)
        elif t.startswith("handover") or t.startswith("handoff"):
            mh = re.search(r"\u2192 (\S+)", t)
            handed_to = mh.group(1) if mh else ""
            add(e["epoch"], "handover", who, t.split(";")[0] + (": " + t.split(";", 1)[1].strip() if ";" in t else ""), **kw)
        elif t.startswith("release"):
            add(e["epoch"], "release", who, "claim released" if st != "CANCELLED" else "cancelled", t.split(";", 1)[1].strip() if ";" in t else "", **kw)
        else:
            add(e["epoch"], "note", who, t[:200], **kw)
        last_state = st
    # CI results pr-sync told, and the human queue.
    refused = [(l["epoch"], l["detail"]) for l in lines if l["kind"] == "human"]
    for m in msgs:
        if m["from"] == "github" and "CI failed: " in m["text"]:
            names = []
            for seg in m["text"].split("CI failed: ")[1:]:
                n = seg.split(" https://")[0].split(" · ")[0]
                if n not in names:
                    names.append(n)
            add(m["t"], "ci", "github", "CI failed: " + ", ".join(names), "told by pr-sync")
        elif m["kind"] == "human" and not any(abs(m["t"] - ep) <= 900 for ep, _ in refused):
            add(m["t"], "human", m["from"], "in the human queue", re.sub(r"^Merge of \S+ in human queue:\s*", "", m["text"]))
    q = fields(read(c / "queue" / (tid + ".md")))
    if q.get("State") == "HUMAN" and q.get("Reason") and not any(l["kind"] == "human" and q["Reason"][:40] in l["detail"] for l in lines):
        add(num(q.get("Updated")), "human", q.get("Owner", "-"), "in the human queue", q["Reason"])
    lease = num(rec.get("Lease-Until"))
    state = rec.get("State", "")
    if state == "CLAIMED" and lease and lease < now:
        add(lease, "expired", rec.get("Owner", "-"), "lease expired and nobody has renewed it")
    lines.sort(key=lambda l: (l["epoch"], l["_s"]))
    prev = None
    for l in lines:
        l["gap"] = 0 if prev is None else max(0, l["epoch"] - prev)
        prev = l["epoch"]
        del l["_s"]
    # Totals. A gap belongs to the state the previous relabeling move put the task in; REVIEW splits like `status` does.
    open_ = state not in ("INTEGRATED", "CANCELLED") and bool(lines)
    points, r_n = [], 0
    for l in lines:
        k = l["kind"]
        if k == "plan" and not any(x["kind"] == "claim" and x["epoch"] < l["epoch"] for x in lines):
            points.append((l["epoch"], ("AVAILABLE", "waiting to be claimed")))
        elif k == "claim":
            points.append((l["epoch"], ("CLAIMED", "")))
        elif k == "done":
            points.append((l["epoch"], ("REVIEW", "waiting for a reviewer" if not r_n else "re-review (round %d)" % (r_n + 1))))
        elif k in ("approve", "reject"):
            r_n += 1
            points.append((l["epoch"], ("REVIEW", "changes requested (round %d)" % r_n if k == "reject" else "approved, waiting for the merge")))
        elif k == "human":
            points.append((l["epoch"], ("REVIEW", "approved, waiting for a human merge")))
        elif k == "ci" and points and (points[-1][1] or ("", ""))[1].startswith("approved"):
            points.append((l["epoch"], ("REVIEW", "approved, CI failed: " + l["text"][11:])))
        elif k == "release":
            points.append((l["epoch"], ("AVAILABLE", "released, waiting to be claimed") if l["text"] == "claim released" else None))
        elif k in ("integrate", "merge"):
            points.append((l["epoch"], None))
    points.append((now if open_ else (lines[-1]["epoch"] if lines else 0), None))
    spans = []
    for (at, lab), (nxt, _) in zip(points, points[1:]):
        if lab is not None and nxt > at:
            spans.append((lab, nxt - at))
    by_state, sums = [], {}
    for lab, secs in spans:
        key = lab
        sums[key] = sums.get(key, 0) + secs
    for key in sums:
        by_state.append({"state": key[0], "sub": key[1], "seconds": sums[key]})
    agents = {}
    for l in lines:
        if l["agent"] in ("-", "github"):
            continue
        a = agents.setdefault(l["agent"], {"agent": l["agent"], "model": "unknown", "harness": "unknown", "moves": 0, "kinds": []})
        a["moves"] += 1
        if l["model"] != "unknown":
            a["model"] = l["model"]
        if l["harness"] != "unknown":
            a["harness"] = l["harness"]
        if l["kind"] not in a["kinds"]:
            a["kinds"].append(l["kind"])
    cmds, errs = {}, []
    for r in ctx["ledger"].get(tid, []):
        cm = cmds.setdefault(r["cmd"], {"command": r["cmd"], "calls": 0, "errors": 0})
        cm["calls"] += 1
        if r["rc"].isdigit() and r["rc"] != "0":
            cm["errors"] += 1
            errs.append({"epoch": r["epoch"], "command": r["cmd"], "exit": int(r["rc"]), "code": r["code"], "agent": r["agent"]})
    hist_note, rev_hist = "not read here: `uak timeline %s` reads it" % tid, []
    if history_root is not None:
        rev_hist, hist_note = tl_reviews_history(history_root or None, tid)
        have = {(l["kind"], l["sha"][:7]) for l in lines if l["kind"] in ("approve", "reject")}
        for rv in rev_hist:
            k = "reject" if rv["verdict"] == "reject" else "approve"
            if (k, rv["sha"][:7]) not in have and rv["at"]:
                lines.append({"epoch": rv["at"], "kind": k, "agent": rv["reviewer"] or "-", "model": "unknown", "harness": "unknown",
                              "text": ("rejected" if k == "reject" else "approved") + " %s (from the reviews file history)" % rv["sha"][:7],
                              "detail": "", "sha": rv["sha"], "gap": 0})
                have.add((k, rv["sha"][:7]))
        lines.sort(key=lambda l: l["epoch"])
        for i, l in enumerate(lines):
            l["gap"] = 0 if i == 0 else max(0, l["epoch"] - lines[i - 1]["epoch"])
    return {"task": tid, "title": rec.get("Title", ""), "state": state or "AVAILABLE", "owner": rec.get("Owner", ""), "now": now,
            "empty": not lines, "open": open_, "lines": lines,
            "totals": {"states": by_state, "seconds": sum(s["seconds"] for s in by_state), "review_rounds": rounds, "rejects": rejects,
                       "agents": sorted(agents.values(), key=lambda a: (-a["moves"], a["agent"])),
                       "models": sorted({a["model"] for a in agents.values() if a["model"] != "unknown"}),
                       "commands": sorted(cmds.values(), key=lambda x: (-x["calls"], x["command"])), "errors": errs,
                       "tokens": ctx["tokens"].get(tid)},
            "sources": {"reviews_history": hist_note}}


def utc(epoch):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(epoch)) if epoch else "-"


def span_words(s):
    if s < 90:
        return "%ds" % s
    if s < 5400:
        return "%dm" % ((s + 30) // 60)
    if s < 172800:
        return "%dh%02dm" % (s // 3600, (s % 3600) // 60)
    return "%dd%02dh" % (s // 86400, (s % 86400) // 3600)


def render_timeline(tl):
    o = ["UAK TIMELINE · %s%s · %s%s" % (tl["task"], " · " + tl["title"] if tl["title"] else "", tl["state"],
                                          " · owner " + tl["owner"] if tl["owner"] else "")]
    if tl["empty"]:
        o.append("no history yet: %s has no plan line, claim or move on the claims branch." % tl["task"])
        return "\n".join(o)
    o.append("  %-19s  %7s  %-10s %-22s %s" % ("time (UTC)", "gap", "move", "agent (model, harness)", ""))
    for l in tl["lines"]:
        who = "%s (%s, %s)" % (l["agent"], l["model"], l["harness"]) if l["agent"] != "-" else "-"
        o.append("  %-19s  %7s  %-10s %s  %s" % (utc(l["epoch"]), "+" + span_words(l["gap"]) if l["gap"] else "", l["kind"], who, l["text"]))
        if l["detail"]:
            o.append("  %s%s" % (" " * 42, l["detail"]))
    t = tl["totals"]
    o.append("totals:")
    cur = None
    for s in t["states"]:
        o.append("  %-10s %-34s %s" % (s["state"] if s["state"] != cur else "", s["sub"], span_words(s["seconds"])))
        cur = s["state"]
    o.append("  in all %s%s" % (span_words(t["seconds"]), " (the open state counts up to now)" if tl["open"] else ""))
    o.append("review rounds: %d (%d rejected)" % (t["review_rounds"], t["rejects"]))
    o.append("agents: " + (" · ".join("%s %s/%s %d moves" % (a["agent"], a["model"], a["harness"], a["moves"]) for a in t["agents"]) or "none"))
    o.append("models: " + (", ".join(t["models"]) or "unknown"))
    o.append("commands: " + (" · ".join("%s %d%s" % (x["command"], x["calls"], " (%d failed)" % x["errors"] if x["errors"] else "")
                                       for x in t["commands"]) or "none in the ledger"))
    for e in t["errors"]:
        o.append("  error: %s exit %d%s by %s" % (e["command"], e["exit"], "" if e["code"] == "-" else " " + e["code"], e["agent"]))
    o.append("tokens: " + ("{:,}".format(t["tokens"]) if t["tokens"] is not None else "not published"))
    o.append("reviews history: " + tl["sources"]["reviews_history"])
    return "\n".join(o)


def compact_timeline(tl, cut=700):
    """The dashboard's copy: arrays, not objects, text bounded."""
    t = tl["totals"]
    def line(l):
        pr = re.search(r"PR (https://\S+?/pull/(\d+))", l["text"]) if l["kind"] == "done" else None
        text = l["text"].replace(pr.group(1), "#" + pr.group(2)) if pr else l["text"]   # the URL goes in a title, not in the flow
        return [l["epoch"], l["kind"], l["agent"], l["model"], l["harness"], text[:300], l["detail"][:cut], l["sha"][:7], pr.group(1) if pr else ""]
    return {"state": tl["state"], "open": tl["open"], "now": tl["now"],
            "lines": [line(l) for l in tl["lines"]],
            "states": [[s["state"], s["sub"], s["seconds"]] for s in t["states"]],
            "agents": [[a["agent"], a["model"], a["harness"], a["moves"], a["kinds"]] for a in t["agents"]],
            "rounds": t["review_rounds"], "rejects": t["rejects"], "tokens": t["tokens"],
            "commands": [[x["command"], x["calls"], x["errors"]] for x in t["commands"][:8]], "errors": len(t["errors"]),
            "history": tl["sources"]["reviews_history"]}


LOOK_TAG = '<html lang="en" data-pal="clasico">'
FONT_FILES = ("Inter.woff2", "JetBrainsMono.woff2", "OFL.txt")


def look_default(out):
    """The palette a page starts with, before the viewer chooses one (the choice stays in their browser).
    Lavanda in a checkout that never had a dashboard; Clasico, the colours of v6.8, where its output directory already
    exists, so nobody's panel changes colour by itself. The answer is kept in the directory (`palette`) once given."""
    out = Path(out)
    mark = out / "palette"
    try:
        saved = mark.read_text(encoding="utf-8").strip()
        if re.fullmatch(r"[a-z]+", saved):
            return saved
    except OSError:
        pass
    return "clasico" if out.exists() else "lavanda"


def page_html(template, pal):
    """dash.html as served: the default palette written into the <html> tag."""
    html = Path(template).read_text(encoding="utf-8")
    if not re.fullmatch(r"[a-z]+", pal):
        return html
    return html.replace('content="dev"', 'content="%s"' % page_version(template), 1).replace(LOOK_TAG, LOOK_TAG.replace("clasico", pal), 1)


# ---- UAK-167: a component as a spec (a small JSON file), and the look of every component. What a spec is and cannot do: .uak/docs/SECURITY.md.
# The page validates with the same table and the same sentences (pages/dash/js-22-spec.js); test_dashboard_widget_spec feeds both the same specs.
SPEC_SOURCES = {   # source -> its fields, in the order a spec shows them by default; t = text, n = number
    "tasks": (("id", "t"), ("title", "t"), ("state", "t"), ("owner", "t"), ("priority", "t"), ("age", "n")),
    "agents": (("name", "t"), ("status", "t"), ("human", "t"), ("tasks", "n"), ("events", "n"), ("messages", "n"), ("age", "n")),
    "reviews": (("task", "t"), ("verdict", "t"), ("reviewer", "t")),
    "moves": (("task", "t"), ("kind", "t"), ("agent", "t"), ("age", "n")),
    "messages": (("from", "t"), ("to", "t"), ("kind", "t"), ("text", "t"), ("age", "n")),
    "tokens": (("name", "t"), ("tokens", "n")),
    "merges": (("id", "t"), ("title", "t"), ("owner", "t"), ("age", "n")),
    "checks": (("pr", "n"), ("task", "t"), ("state", "t"), ("title", "t")),
    "deploy": (("code", "n"), ("ms", "n"), ("age", "n")),
}
SPEC_MARKS = ("number", "rows", "column", "lane", "fan", "line", "lollipop", "bars", "matrix", "curve")
SPEC_VALUE_MARKS = ("column", "lane", "line", "lollipop", "bars", "curve")   # the marks that draw a number
SPEC_ACCENTS = ("ink", "violet")   # names of tokens of the design system that are no state's colour; the page maps each to its CSS variable
SPEC_PARTS = ("title", "sentence", "legend", "rows", "link")
SPEC_OPS = ("is", "not", "has", "gt", "lt")
SPEC_KEYS = ("v", "name", "title", "source", "mark", "where", "group", "order", "desc", "max", "fields", "value", "accent", "hide")
SPEC_BYTES = 65536
SPEC_MAX_LISTED = 24
# Always used with .fullmatch: `$` also matches before a trailing newline, which the page's own check refuses.
SPEC_NAME = re.compile(r"[a-z][a-z0-9-]{0,31}")
SPEC_ECHO = re.compile(r"[A-Za-z0-9_.:-]{1,24}")


def _spec_no(subject, phrase):
    return None, "spec: %s %s" % (subject, phrase)


def _spec_subject(key, value):
    return '%s "%s"' % (key, value) if isinstance(value, str) and SPEC_ECHO.fullmatch(value) else key


def _spec_text(v, limit):
    return isinstance(v, str) and 1 <= len(v) <= limit and not re.search(r"[\x00-\x1f\x7f]", v)


def _spec_urlish(v):
    return "://" in v or re.match(r"(?i)\s*(javascript|data|vbscript|file):", v) is not None


def _spec_in(v, table):
    return isinstance(v, str) and v in table


def _spec_number(v, lo, hi):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi


def spec_fields(source, group=None):
    """The fields a spec can name for SOURCE: [(name, type)], or the group and the count when it groups."""
    base = list(SPEC_SOURCES[source])
    return [(group, dict(base)[group]), ("count", "n")] if group else base


def spec_check(obj):
    """(clean spec, None) or (None, the sentence that refuses it). Whitelist: only the keys of SPEC_KEYS, strings of bounded length with no control
    character, numbers in a range, names from closed lists; text that looks like a URL is refused. The page's UAKSpec.check says the same sentences."""
    if not isinstance(obj, dict):
        return _spec_no("it", "is not a JSON object")
    for k in obj:
        if k not in SPEC_KEYS:
            return _spec_no(_spec_subject("key", k), "is not a key a spec may have")
    if obj.get("v", 1) != 1 or isinstance(obj.get("v"), bool):
        return _spec_no("v", "must be 1")
    for k in ("name", "title", "source", "mark"):
        if k not in obj:
            return _spec_no(k, "is missing")
    name, title = obj["name"], obj["title"]
    if not isinstance(name, str) or not SPEC_NAME.fullmatch(name):
        return _spec_no(_spec_subject("name", name), "must be 1 to 32 characters: a-z, 0-9 and dashes, starting with a letter")
    if name in LAYOUT_TILES:
        return _spec_no(_spec_subject("name", name), "is the name of a built-in component")
    if not _spec_text(title, 40) or _spec_urlish(title):
        return _spec_no("title", "must be short text, 1 to 40 characters, and never an address")
    if not _spec_in(obj["source"], SPEC_SOURCES):
        return _spec_no(_spec_subject("source", obj["source"]), "is not a source of the dashboard's data")
    if not _spec_in(obj["mark"], SPEC_MARKS):
        return _spec_no(_spec_subject("mark", obj["mark"]), "is not one of the page's marks")
    src = obj["source"]
    where = obj.get("where", [])
    if not isinstance(where, list) or len(where) > 3:
        return _spec_no("where", "must be a list of at most 3 clauses")
    for w in where:
        if not isinstance(w, dict):
            return _spec_no("where", "must be a list of clauses")
        for k in w:
            if k not in ("field", "op", "value"):
                return _spec_no(_spec_subject("where key", k), "is not a key a clause may have")
        ftype = dict(SPEC_SOURCES[src]).get(w.get("field")) if _spec_in(w.get("field"), dict(SPEC_SOURCES[src])) else None
        if ftype is None:
            return _spec_no(_spec_subject("field", w.get("field")), "is not a field of " + src)
        if not _spec_in(w.get("op"), SPEC_OPS):
            return _spec_no(_spec_subject("op", w.get("op")), "is not one of is, not, has, gt, lt")
        v = w.get("value")
        if isinstance(v, str):
            ok = _spec_text(v, 64) and not _spec_urlish(v)
        else:
            ok = _spec_number(v, -10 ** 9, 10 ** 9)
        if not ok or (w["op"] in ("gt", "lt") and (ftype != "n" or isinstance(v, str))):
            return _spec_no("where value", "must be short text or a number in range (a number for gt and lt)")
    group = obj.get("group")
    if group is not None and not _spec_in(group, dict(SPEC_SOURCES[src])):
        return _spec_no(_spec_subject("group", group), "is not a field of " + src)
    have = dict(spec_fields(src, group))
    order = obj.get("order")
    if order is not None and not _spec_in(order, have):
        return _spec_no(_spec_subject("order", order), "is not a field of the rows")
    if "desc" in obj and not isinstance(obj["desc"], bool):
        return _spec_no("desc", "must be true or false")
    if "max" in obj:   # the page cannot tell 6.0 from 6 (JSON.parse), so a whole float is a whole number here too, kept as an int
        mx = obj["max"]
        if isinstance(mx, float) and mx.is_integer():
            mx = obj["max"] = int(mx)
        if isinstance(mx, bool) or not isinstance(mx, int) or not 1 <= mx <= 12:
            return _spec_no("max", "must be a whole number from 1 to 12")
    fields = obj.get("fields")
    if fields is not None:
        if not isinstance(fields, list) or not 1 <= len(fields) <= 3:
            return _spec_no("fields", "must be a list of 1 to 3 fields")
        for f in fields:
            if not _spec_in(f, have):
                return _spec_no(_spec_subject("field", f), "is not a field of the rows")
    value = obj.get("value", "count" if group and obj["mark"] in SPEC_VALUE_MARKS else None)
    if "value" in obj and (not isinstance(obj["value"], str) or have.get(obj["value"]) != "n"):
        return _spec_no(_spec_subject("value", obj["value"]), "is not a number field of the rows")
    if obj["mark"] in SPEC_VALUE_MARKS and value is None:
        return _spec_no("value", "is needed by the mark " + obj["mark"] + " (a number field)")
    if "accent" in obj and not _spec_in(obj["accent"], SPEC_ACCENTS):
        return _spec_no(_spec_subject("accent", obj["accent"]), "is not one of the accents: " + ", ".join(SPEC_ACCENTS))
    hide = obj.get("hide")
    if hide is not None:
        if not isinstance(hide, list) or len(hide) > len(SPEC_PARTS):
            return _spec_no("hide", "must be a list of parts")
        for p in hide:
            if not _spec_in(p, SPEC_PARTS):
                return _spec_no(_spec_subject("hide", p), "is not one of the parts: " + ", ".join(SPEC_PARTS))
    clean = {"v": 1}
    clean.update({k: json.loads(json.dumps(obj[k])) for k in SPEC_KEYS if k in obj and k != "v"})
    return clean, None


def spec_source_rows(source, data):
    """The rows of one source, each a dict field -> text, int or None. A key the data lacks is None, never an error."""
    g = data.get("generated") or 0

    def age(t):
        return max(0, int(g - t)) if isinstance(t, (int, float)) and not isinstance(t, bool) and t else None

    def n(v):
        return int(round(v)) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def t(v):
        return None if v is None or isinstance(v, (dict, list)) else str(v)[:120]

    def rows_of(items, build_row):
        return [build_row(x) for x in items if isinstance(x, dict)]

    tasks = data.get("tasks") if isinstance(data.get("tasks"), list) else []
    if source == "tasks":
        return rows_of(tasks, lambda x: {"id": t(x.get("id")), "title": t(x.get("title")), "state": t(x.get("state")), "owner": t(x.get("owner")), "priority": t(x.get("priority")), "age": age(x.get("updated"))})
    if source == "merges":
        done = sorted([x for x in tasks if isinstance(x, dict) and x.get("state") == "INTEGRATED"], key=lambda x: (-(x.get("updated") or 0), str(x.get("id"))))
        return rows_of(done, lambda x: {"id": t(x.get("id")), "title": t(x.get("title")), "owner": t(x.get("owner")), "age": age(x.get("updated"))})
    if source == "agents":
        return rows_of([a for a in (data.get("agents") or []) if isinstance(a, dict) and not a.get("is_human")],
                       lambda a: {"name": t(a.get("name")), "status": t(a.get("status")), "human": t(a.get("human")), "tasks": len(a["tasks"]) if isinstance(a.get("tasks"), list) else None,
                                  "events": n(a.get("events")), "messages": n(a.get("messages")), "age": age(a.get("last_seen"))})
    if source == "reviews":
        return rows_of(data.get("reviews") or [], lambda r: {"task": t(r.get("task")), "verdict": t(r.get("verdict")), "reviewer": t(r.get("reviewer"))})
    if source == "moves":
        out = []
        for tid, tl in (data.get("timelines") or {}).items():
            for line in (tl.get("lines") if isinstance(tl, dict) and isinstance(tl.get("lines"), list) else []):
                if isinstance(line, list) and len(line) > 2:
                    out.append({"task": t(tid), "kind": t(line[1]), "agent": t(line[2]), "age": age(line[0])})
        return out
    if source == "messages":
        msgs = [m for m in (data.get("messages") or []) if isinstance(m, dict)][::-1]
        return [{"from": t(m.get("from")), "to": t(",".join(str(x) for x in m["to"]) if isinstance(m.get("to"), list) else None), "kind": t(m.get("kind")), "text": t(m.get("text")), "age": age(m.get("t"))} for m in msgs]
    if source == "tokens":
        by = ((data.get("tokens") or {}).get("by_task") or {}) if isinstance(data.get("tokens"), dict) else {}
        return [{"name": t(k), "tokens": n(v)} for k, v in by.items()]
    if source == "checks":
        prs = (data.get("checks") or {}).get("prs") if isinstance(data.get("checks"), dict) else None
        return rows_of(prs if isinstance(prs, list) else [], lambda p: {"pr": n(p.get("pr")), "task": t(p.get("task")), "state": t(p.get("state")), "title": t(p.get("title"))})
    ans = (data.get("deploy") or {}).get("answers") if isinstance(data.get("deploy"), dict) else None
    return rows_of(ans if isinstance(ans, list) else [], lambda a: {"code": n(a.get("code")), "ms": n(a.get("ms")), "age": age(a.get("t"))})


def spec_rows(spec, data):
    """What a valid spec shows for DATA: {"count": rows that matched (groups when it groups), "rows": [[field text, ...]] up to max}. Text only."""
    src = spec["source"]
    rows = spec_source_rows(src, data)
    for w in spec.get("where", []):
        f, op, val = w["field"], w["op"], w["value"]
        keep = []
        for r in rows:
            v = r.get(f)
            if op == "is":
                ok = v is not None and str(v) == str(val)
            elif op == "not":
                ok = v is None or str(v) != str(val)
            elif op == "has":
                ok = v is not None and str(val).lower() in str(v).lower()
            else:
                ok = isinstance(v, int) and (v > val if op == "gt" else v < val)
            if ok:
                keep.append(r)
        rows = keep
    group = spec.get("group")
    if group:
        counts, seen = {}, []
        for r in rows:
            k = r.get(group)
            if k not in counts:
                counts[k] = 0
                seen.append(k)
            counts[k] += 1
        rows = [{group: k, "count": counts[k]} for k in seen]
    order = spec.get("order")
    if order:
        has = [r for r in rows if r.get(order) is not None]
        lack = [r for r in rows if r.get(order) is None]
        has.sort(key=lambda r: r[order], reverse=bool(spec.get("desc")))
        rows = has + lack
    names = spec_names(spec)
    shown = rows[:spec.get("max", 6)]
    return {"count": len(rows), "rows": [["" if r.get(f) is None else str(r.get(f)) for f in names] for r in shown]}


def spec_names(spec):
    """The fields a spec shows, in order: its own, else the group and the count, else the first three of the source."""
    group = spec.get("group")
    return spec.get("fields") or ([group, "count"] if group else [f for f, _ in SPEC_SOURCES[spec["source"]]][:3])


def spec_text(spec, data):
    out = spec_rows(spec, data)
    lines = ["%s · %s · mark %s · %d %s" % (spec["title"], spec["source"], spec["mark"], out["count"], "row" if out["count"] == 1 else "rows"), "  " + " | ".join(spec_names(spec))]
    lines += ["  " + " | ".join(c if c else "(empty)" for c in r) for r in out["rows"]]
    if out["count"] > len(out["rows"]):
        lines.append("  … %d more" % (out["count"] - len(out["rows"])))
    return lines


def spec_dirs(root):
    home = os.environ.get("UAK_DASH_HOME") or os.path.join(os.path.expanduser("~"), ".uak", "dash")
    return (("project", Path(root) / ".uak" / "dash" / "widgets") if root else None, ("person", Path(home) / "widgets"))


def spec_read(path):
    """(clean spec, None) or (None, sentence) for one file; never follows a symlink, never reads more than SPEC_BYTES."""
    try:
        if path.is_symlink() or not path.is_file():
            return _spec_no("file", "is not a plain file (a symlink is never followed)")
        if path.stat().st_size > SPEC_BYTES:
            return _spec_no("file", "is larger than %d KiB" % (SPEC_BYTES // 1024))
        obj = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError) as exc:   # UnicodeDecodeError is a ValueError
        return _spec_no("file", "cannot be read as JSON (%s)" % exc.__class__.__name__)
    clean, why = spec_check(obj)
    if clean and clean["name"] != path.stem:
        return _spec_no(_spec_subject("name", clean["name"]), "is not the name of its file (%s)" % path.stem)
    return clean, why


def specs_collect(root):
    """The specs of the person (UAK_DASH_HOME or ~/.uak/dash/widgets) and of the project (.uak/dash/widgets, which wins on a name): a list of
    {name, scope, spec} or {name, scope, error}, at most SPEC_MAX_LISTED. A file whose name is no name is left out."""
    found = {}
    for scope, folder in [d for d in reversed(spec_dirs(root)) if d]:
        try:
            files = sorted(p for p in folder.glob("*.json") if SPEC_NAME.fullmatch(p.stem))
        except OSError:
            continue
        for p in files:
            clean, why = spec_read(p)
            found[p.stem] = {"name": p.stem, "scope": scope, "spec": clean} if clean else {"name": p.stem, "scope": scope, "error": why}
    return [found[k] for k in sorted(found)][:SPEC_MAX_LISTED]


def spec_write(folder, name, body, top=None):
    """Write FOLDER/NAME.json through a new temporary file (O_EXCL, random name) renamed onto it. Returns the sentence that refuses, or None."""
    chain = [folder] if top is None else [top / ".uak", top / ".uak" / "dash", folder]
    for part in chain:
        if part.is_symlink():
            return "widget: %s is a symlink; specs are written only inside real directories" % part
    try:
        folder.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(folder), prefix=".spec.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(body)
        os.chmod(tmp, 0o644)
        os.replace(tmp, str(folder / (name + ".json")))
    except OSError as exc:
        return "widget: could not write %s (%s)" % (name, exc.strerror or exc)
    return None


def widget_main(argv):
    """`uak dash widget --list | --add FILE | --remove NAME | --export NAME | --check FILE [--person] [--claims DIR]`."""
    ap = argparse.ArgumentParser(prog="uak dash widget")
    grp = ap.add_mutually_exclusive_group(required=True)
    grp.add_argument("--list", action="store_true")
    grp.add_argument("--add", metavar="FILE")
    grp.add_argument("--remove", metavar="NAME")
    grp.add_argument("--export", metavar="NAME")
    grp.add_argument("--check", metavar="FILE")
    ap.add_argument("--person", action="store_true", help="the person's own directory (every project of theirs), not this project")
    ap.add_argument("--claims")
    a = ap.parse_args(argv)
    top = run_git("rev-parse", "--show-toplevel")
    root = Path(top.stdout.decode("utf-8", "replace").strip()) if top.returncode == 0 else None
    if root is None and not (a.person or a.check):
        print("widget: not a Git repository (use --person for your own directory)", file=sys.stderr)
        return 2
    dirs = dict(d for d in spec_dirs(root) if d)

    def need_name(name):
        if not SPEC_NAME.fullmatch(name):
            print("widget: %r is not a spec name (a-z, 0-9, dashes)" % name, file=sys.stderr)
            return False
        return True

    if a.list:
        items = specs_collect(root)
        for e in items:
            print("WIDGET %s · %s · %s" % (e["name"], e["scope"], ("%s on %s · %s" % (e["spec"]["mark"], e["spec"]["source"], e["spec"]["title"])) if "spec" in e else "refused: " + e["error"]))
        if not items:
            print("WIDGET none: uak dash widget --add FILE writes one to .uak/dash/widgets")
        return 0
    if a.add or a.check:
        path = Path(a.add or a.check)
        clean, why = spec_read_any(path)
        if why:
            print(why, file=sys.stderr)
            return 2
        if a.add:
            scope = "person" if a.person else "project"
            folder = dirs[scope]
            why = spec_write(folder, clean["name"], json.dumps(clean, indent=2) + "\n", None if a.person else root)
            if why:
                print(why, file=sys.stderr)
                return 2
            print("WIDGET_ADDED %s · %s · commit it (project) or find it in every project of yours (person)" % (clean["name"], scope))
            return 0
        if root is None:
            print("widget: --check needs the project's data: run it in a Git repository", file=sys.stderr)
            return 2
        tmp = None
        try:
            c, backlog = snapshot(root, a.claims)
            tmp = None if a.claims else c
            data = build(Path(c), backlog, project_name(root), root)
            data["checks"] = data.get("checks") or {}
        except Exception as exc:  # noqa: BLE001
            print("widget: the project's data could not be read (%s)" % str(exc)[:200], file=sys.stderr)
            return 2
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
        print("\n".join(spec_text(clean, data)))
        return 0
    if not need_name(a.export or a.remove):
        return 2
    name = a.export or a.remove
    scopes = ["person"] if a.person else ["project", "person"] if a.export else ["project"]
    for scope in scopes:
        path = dirs[scope] / (name + ".json")
        if path.is_file() or path.is_symlink():
            if a.export:
                clean, why = spec_read(path)
                if why:
                    print(why, file=sys.stderr)
                    return 2
                print(json.dumps(clean, indent=2))
                return 0
            try:
                path.unlink()
            except OSError as exc:
                print("widget: could not remove %s (%s)" % (name, exc.strerror or exc), file=sys.stderr)
                return 2
            print("WIDGET_REMOVED %s · %s" % (name, scope))
            return 0
    print("widget: no spec named %s%s" % (name, "" if a.person else " in this project (--person for your own directory)"), file=sys.stderr)
    return 2


def spec_read_any(path):
    """A file named on the command line: its name need not match its stem."""
    try:
        if path.stat().st_size > SPEC_BYTES:
            return _spec_no("file", "is larger than %d KiB" % (SPEC_BYTES // 1024))
        obj = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError) as exc:
        return _spec_no("file", "cannot be read as JSON (%s)" % exc.__class__.__name__)
    return spec_check(obj)


def look_parse(text, known):
    """`look=NAME:ACCENT:PART+PART,NAME:ACCENT:-` (a dash for none) -> ({name: {accent, hide}}, None) or (None, the sentence that refuses it)."""
    out = {}
    for item in [x for x in text.split(",") if x]:
        bits = item.split(":")
        if len(bits) != 3:
            return None, "layout: look=%s is not NAME:ACCENT:PARTS (a dash for none, parts joined by +)" % item
        name, accent, parts = bits
        if name not in known:
            return None, "layout: look names %r, which is not a component (known: %s)" % (name, ", ".join(known))
        if name in out:
            return None, "layout: look names %s twice" % name
        if accent != "-" and accent not in SPEC_ACCENTS:
            return None, "layout: the accent %r of %s is not one of %s" % (accent, name, ", ".join(SPEC_ACCENTS))
        hide = []
        for p in [x for x in parts.split("+") if x and x != "-"]:
            if p not in SPEC_PARTS:
                return None, "layout: the part %r of %s is not one of %s" % (p, name, ", ".join(SPEC_PARTS))
            if p not in hide:
                hide.append(p)
        entry = dict(({"accent": accent} if accent != "-" else {}), **({"hide": hide} if hide else {}))
        if not entry:
            return None, "layout: look for %s names no accent and no part" % name
        out[name] = entry
    if not out:
        return None, "layout: look= names nothing: leave it out instead"
    return out, None


def look_clean(raw, known):
    """The look of a stored layout: only known component names, accents and parts from the closed lists."""
    out = {}
    for name, e in (raw.items() if isinstance(raw, dict) else []):
        if name in known and isinstance(e, dict):
            entry = {}
            if e.get("accent") in SPEC_ACCENTS:
                entry["accent"] = e["accent"]
            hide = [p for p in SPEC_PARTS if isinstance(e.get("hide"), list) and p in e["hide"]]
            if hide:
                entry["hide"] = hide
            if entry:
                out[name] = entry
    return out


# The summary's components, in the default order and column (dash.html's BLOCKS; test_dashboard_layout checks both agree).
LAYOUT_COMPONENTS = (("needs", "main"), ("map", "main"), ("tasks", "main"), ("lanes", "main"),
                     ("progress", "side"), ("agents", "side"), ("pace", "side"), ("tokens", "side"))
# Components placed in the area under the two columns (UAK-166), each at a size S, M or L; none is placed until chosen (dash.html's TILES
# lists the same names in the catalogue's order; test_dashboard_layout checks both agree).
LAYOUT_TILES = ("queue", "blockers", "talk", "mine", "merges", "clock", "cost", "countdown", "checks", "deploy")
LAYOUT_SIZES = ("S", "M", "L")
LAYOUT_FILE = ".uak/dash/layout.json"


def layout_parse(words, specs=()):
    """`main=A,B side=C hide=D tiles=queue:M,cost:S` -> ({main, side, hide[, tiles]}, None) or (None, the sentence that refuses it).
    `look=NAME:ACCENT:PART+PART,...` records the look of a component (UAK-167). SPECS are the names of the project's specs, which are tiles too.
    Strict: only the three columns, tiles and look, only known component names, each at most once, "needs" never hidden. A component it does not name takes its
    default place in the page (a newer page may add components; an older team file keeps working)."""
    known = [n for n, _ in LAYOUT_COMPONENTS]
    out, seen, tiles, tile_names = {"main": [], "side": [], "hide": []}, set(), [], list(LAYOUT_TILES) + [x for x in specs if x not in LAYOUT_TILES]
    look = None
    if not words:
        return None, "layout --save needs the arrangement: main=NAME,NAME side=NAME,NAME [hide=NAME] (Edit in the page shows the command for yours)"
    for word in words:
        col, eq, names = word.partition("=")
        if col == "tiles" and eq:
            if tiles:
                return None, "layout: tiles= is given twice"
            for item in [x for x in names.split(",") if x]:
                name, _, size = item.partition(":")
                if name not in tile_names:
                    return None, "layout: %r is not a tile (known: %s)" % (name, ", ".join(tile_names))
                if size not in LAYOUT_SIZES:
                    return None, "layout: the size of %s is %r: it is S, M or L" % (name, size)
                if name in [t["n"] for t in tiles]:
                    return None, "layout: %s is named twice in tiles=" % name
                tiles.append({"n": name, "s": size})
            if not tiles:
                return None, "layout: tiles= names no tile: leave it out instead"
            continue
        if col == "look" and eq:
            if look is not None:
                return None, "layout: look= is given twice"
            look, why = look_parse(names, tile_names)
            if why:
                return None, why
            continue
        if not eq or col not in out:
            return None, "layout: %r is not main=, side=, hide=, tiles= or look=" % word
        if out[col]:
            return None, "layout: %s= is given twice" % col
        if not [x for x in names.split(",") if x]:
            return None, "layout: %s= names no component: leave the column out instead" % col
        for name in [x for x in names.split(",") if x]:
            if name not in known:
                return None, "layout: %r is not a component of the summary (known: %s)" % (name, ", ".join(known))
            if name in seen:
                return None, "layout: %s is named twice" % name
            if col == "hide" and name == "needs":
                return None, "layout: needs cannot be hidden: the summary always says what waits for you"
            seen.add(name)
            out[col].append(name)
    if tiles:
        out["tiles"] = tiles
    if look:
        out["look"] = look
    return out, None


def layout_clean(raw, spec_names=()):
    """A stored layout (the team's file or the person's) as the page reads it: only known component and tile names, sizes from LAYOUT_SIZES,
    a look from the closed lists; None when it is not a layout at all. Unknown names are dropped."""
    if not isinstance(raw, dict) or not isinstance(raw.get("main"), list) or not all(isinstance(raw.get(k, []), list) for k in ("side", "hide")):
        return None
    known = {n for n, _ in LAYOUT_COMPONENTS}
    out = {k: [n for n in raw.get(k, []) if isinstance(n, str) and n in known] for k in ("main", "side", "hide")}
    tiles = []
    known_tiles = list(LAYOUT_TILES) + [x for x in spec_names if x not in LAYOUT_TILES]
    for t in raw.get("tiles") if isinstance(raw.get("tiles"), list) else []:
        if isinstance(t, dict) and isinstance(t.get("n"), str) and t.get("n") in known_tiles and t["n"] not in [x["n"] for x in tiles]:
            tiles.append({"n": t["n"], "s": t.get("s") if t.get("s") in LAYOUT_SIZES else "S"})
    if tiles:
        out["tiles"] = tiles
    look = look_clean(raw.get("look"), known_tiles)
    if look:
        out["look"] = look
    return out


def team_layout(root):
    """The team's default arrangement (.uak/dash/layout.json of this checkout) for data.js, or None: a missing, unreadable or
    malformed file is no default (the page then uses its own order), never a failure of the dashboard. Unknown names are dropped."""
    try:
        raw = json.loads((Path(root) / LAYOUT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        names = [e["name"] for e in specs_collect(root)]
    except OSError:
        names = []
    return layout_clean(raw, names)


def layout_main(argv):
    """`uak dash layout`: print the team's default; `--save main=… side=… [hide=…]`: write it to .uak/dash/layout.json (that
    file only), for a task or the human to commit. The viewer's own arrangement stays in their browser."""
    ap = argparse.ArgumentParser(prog="uak dash layout")
    ap.add_argument("--save", nargs="*", metavar="COLUMN=NAMES")
    a = ap.parse_args(argv)
    top = run_git("rev-parse", "--show-toplevel")
    if top.returncode != 0:
        print("layout: not a Git repository", file=sys.stderr)
        return 2
    root = Path(top.stdout.decode("utf-8", "replace").strip())
    if a.save is None:
        cur = team_layout(root)
        if cur is None:
            print("LAYOUT no team default (%s): every viewer starts from the page's own order" % LAYOUT_FILE)
        else:
            print("LAYOUT %s · main=%s side=%s hide=%s%s" % (LAYOUT_FILE, ",".join(cur["main"]), ",".join(cur["side"]), ",".join(cur["hide"]),
                                                      " tiles=" + ",".join("%s:%s" % (t["n"], t["s"]) for t in cur["tiles"]) if cur.get("tiles") else "")
                  + (" look=" + ",".join("%s:%s:%s" % (n, e.get("accent", "-"), "+".join(e.get("hide", [])) or "-") for n, e in cur["look"].items()) if cur.get("look") else ""))
        return 0
    lay, why = layout_parse(a.save, [e["name"] for e in specs_collect(root) if "spec" in e])
    if why:
        print(why, file=sys.stderr)
        return 2
    why = layout_write(root, json.dumps(dict(lay, v=1), indent=2) + "\n")
    if why:
        print(why, file=sys.stderr)
        return 2
    print("LAYOUT_SAVED %s · commit it: a viewer with no arrangement of their own starts from it" % LAYOUT_FILE)
    return 0


def layout_write(root, body):
    """Write .uak/dash/layout.json of ROOT and nothing else, or return the sentence that refuses. .uak and .uak/dash must be real
    directories inside the repository (a symlink there could send the write anywhere); the content goes to a new temporary
    file of a random name created in .uak/dash (O_EXCL: a name planted as a symlink is never followed) and is renamed onto
    layout.json, which replaces a symlink at that name instead of writing through it. Why: the review of UAK-165 planted
    layout.json.tmp -> a file outside the repository and the fixed temporary name wrote there."""
    top = Path(root).resolve()
    folder = top
    for part in (".uak", "dash"):
        folder = folder / part
        if folder.is_symlink():
            return "layout: %s is a symlink; the team default is written only inside this repository" % folder.relative_to(top).as_posix()
        if folder.exists() and not folder.is_dir():
            return "layout: %s is not a directory" % folder.relative_to(top).as_posix()
        if not folder.exists():
            folder.mkdir()
    if top not in folder.resolve().parents:
        return "layout: .uak/dash resolves outside this repository"
    fd, tmp = tempfile.mkstemp(dir=str(folder), prefix=".layout.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(body)
        os.chmod(tmp, 0o644)   # mkstemp makes it 0600; the file is the team's, committed like any other
        os.replace(tmp, str(folder / "layout.json"))
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return "layout: could not write %s (%s)" % (LAYOUT_FILE, exc.strerror or exc)
    return None


# ---------------------------------------------------------------- `uak dash ui` (UAK-217): an agent acts on the person's own dashboard
# The person's arrangement is kept in this browser, where an agent cannot reach it; an agent's actions are kept in one file in the git directory of the
# checkout (uak-dash/agent-ui.json, beside the page's own output) and the page takes the layout from it when it changes. The team's .uak/dash/layout.json,
# PROJECT.md, the claims and the tasks are never written by these actions.
UI_ACTIONS = ("place", "remove", "size", "move", "accent", "hide", "show", "title")
UI_USAGE = {"place": "place NAME [SIZE]", "remove": "remove NAME", "size": "size NAME SIZE", "move": "move NAME before|after OTHER", "accent": "accent NAME TOKEN",
            "hide": "hide NAME PART", "show": "show NAME PART", "title": 'title NAME "TEXT"'}
UI_FILE = "agent-ui.json"
UI_KEEP = 20          # actions kept in the record (what --undo can take back, what the page can show)
UI_BYTES = 262144     # a file larger than this is not read
UI_TITLE = 40
UI_WHO = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
UI_BAD_TEXT = re.compile("[\\x00-\\x1f\\x7f-\\x9f\\u2028\\u2029\\ud800-\\udfff]")   # controls, C1 (U+0085 among them), the Unicode line and paragraph separators, and lone surrogates (text that is no UTF-8)
UI_LOCK_STALE = 30    # seconds after which a lock left by a dead process is taken over


def ui_dir(root):
    common = Path(root) / git("rev-parse", "--git-common-dir", cwd=root).decode().strip()
    return common.resolve() / "uak-dash"


def ui_show(v):
    """A value as it may be echoed in a sentence: only the plain characters of a name, never a line break or a control character."""
    return repr(v) if isinstance(v, str) and SPEC_ECHO.fullmatch(v) else "that"


def ui_title_ok(v):
    return isinstance(v, str) and 1 <= len(v) <= UI_TITLE and not UI_BAD_TEXT.search(v) and v.strip() == v and not _spec_urlish(v)


def ui_empty():
    return {"v": 1, "rev": 0, "layout": None, "titles": {}, "log": []}


def ui_titles_clean(raw, spec_names):
    return {k: v for k, v in (raw.items() if isinstance(raw, dict) else []) if isinstance(k, str) and k in spec_names and ui_title_ok(v)}


def ui_entry_clean(e, spec_names):
    """One record of the log, or None: every field from its closed list or its pattern; a hand-edited file cannot carry anything else."""
    if not isinstance(e, dict) or not isinstance(e.get("who"), str) or not UI_WHO.fullmatch(e["who"]) or e.get("act") not in UI_ACTIONS:
        return None
    name, detail, at, eid, before = e.get("name"), e.get("detail", ""), e.get("at"), e.get("id"), e.get("before")
    if not isinstance(name, str) or not SPEC_NAME.fullmatch(name) or not isinstance(detail, str) or len(detail) > UI_TITLE or UI_BAD_TEXT.search(detail):
        return None
    if isinstance(at, bool) or not isinstance(at, int) or at < 0 or isinstance(eid, bool) or not isinstance(eid, int) or eid < 0 or not isinstance(before, dict):
        return None
    lay = layout_clean(before.get("layout"), spec_names) if before.get("layout") is not None else None
    if before.get("layout") is not None and lay is None:
        return None
    out = {"id": eid, "who": e["who"], "at": at, "act": e["act"], "name": name, "detail": detail, "before": {"layout": lay, "titles": ui_titles_clean(before.get("titles"), spec_names)}}
    if e["act"] == "place" and e.get("added") == name:   # UAK-218: this place added the person's spec NAME; --undo removes it again
        out["added"] = name
    return out


def ui_load(root, spec_names):
    """The record of agent actions: the file of the git directory, validated again field by field; a missing, oversized, unreadable or malformed file is an empty record."""
    path = ui_dir(root) / UI_FILE
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > UI_BYTES:
            return ui_empty()
        raw = json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return ui_empty()
    if not isinstance(raw, dict):
        return ui_empty()
    rev = raw.get("rev")
    log = [x for x in (ui_entry_clean(e, spec_names) for e in raw.get("log") if isinstance(raw.get("log"), list)) if x] if isinstance(raw.get("log"), list) else []
    lay = layout_clean(raw.get("layout"), spec_names) if raw.get("layout") is not None else None
    return {"v": 1, "rev": rev if isinstance(rev, int) and not isinstance(rev, bool) and rev >= 0 else 0, "layout": lay,
            "titles": ui_titles_clean(raw.get("titles"), spec_names), "log": log[-UI_KEEP:]}


def agent_ui_data(root):
    """What data.js carries for the page (UAK_DATA.agent_ui): None when no agent ever acted; else the person's arrangement, titles, the revision and the last actions."""
    try:
        names = [e["name"] for e in specs_collect(root) if "spec" in e]
        st = ui_load(root, names)
    except (OSError, RuntimeError):
        return None
    if not st["rev"] and not st["log"] and st["layout"] is None:
        return None
    log = [{k: e[k] for k in ("id", "who", "at", "act", "name", "detail")} for e in st["log"]]
    return {"rev": st["rev"], "layout": st["layout"], "titles": st["titles"], "log": log}


def ui_full(lay):
    """The layout with every component of the summary in a place, as the page reads it (a component not named takes its default place)."""
    home = dict(LAYOUT_COMPONENTS)
    out, seen = {"main": [], "side": [], "hide": []}, set()
    for k in ("main", "side", "hide"):
        for n in lay.get(k, []):
            if n in home and n not in seen and not (k == "hide" and n == "needs"):
                seen.add(n)
                out[k].append(n)
    for i, (n, col) in enumerate(LAYOUT_COMPONENTS):
        if n in seen:
            continue
        at = 0
        for m, _ in LAYOUT_COMPONENTS[:i]:
            if m in out[col]:
                at = max(at, out[col].index(m) + 1)
        out[col].insert(at, n)
    if lay.get("tiles"):
        out["tiles"] = [dict(t) for t in lay["tiles"]]
    if lay.get("look"):
        out["look"] = json.loads(json.dumps(lay["look"]))
    return out


def ui_base(root, st, spec_names):
    """(layout, source): the person's file, else the team's layout, else the page's default."""
    if st["layout"] is not None:
        return ui_full(st["layout"]), "agent"
    team = team_layout(root)
    if team is not None:
        return ui_full(team), "team"
    return ui_full({"main": [], "side": [], "hide": []}), "default"


def ui_no(text):
    return None, None, "", "ui: " + text


def ui_apply(lay, titles, act, args, spec_names):
    """(layout, titles, detail, None) or (None, None, "", the sentence that refuses). Every value is checked against a closed list; the sentence lists the valid ones."""
    comps = [n for n, _ in LAYOUT_COMPONENTS]
    tiles_all = list(LAYOUT_TILES) + [x for x in spec_names if x not in LAYOUT_TILES]
    usage = UI_USAGE[act]
    count = {"place": (1, 2), "remove": (1, 1), "size": (2, 2), "move": (3, 3), "accent": (2, 2), "hide": (2, 2), "show": (2, 2), "title": (2, 2)}[act]
    if not count[0] <= len(args) <= count[1]:
        return ui_no("%s takes: %s" % (act, usage))
    lay = json.loads(json.dumps(lay))
    name = args[0]
    placed = [t["n"] for t in lay.get("tiles", [])]
    shown = lay["main"] + lay["side"]
    look = lay.setdefault("look", {})

    def tile_placed():
        if name in tiles_all and name in placed:
            return None
        return "%s is not a component placed under the columns (placed: %s)" % (ui_show(name), ", ".join(placed) or "none")

    def done(detail=""):
        if not lay.get("look"):
            lay.pop("look", None)
        if not lay.get("tiles"):
            lay.pop("tiles", None)
        return lay, titles, detail, None

    if act == "place":
        size = args[1] if len(args) > 1 else None
        if size is not None and size not in LAYOUT_SIZES:
            return ui_no("the size %s is not one of %s" % (ui_show(size), ", ".join(LAYOUT_SIZES)))
        if name in tiles_all:
            if name in placed:
                return ui_no("%s is already placed (to change its size: size %s %s)" % (name, name, "|".join(LAYOUT_SIZES)))
            lay.setdefault("tiles", []).append({"n": name, "s": size or "S"})
            return done(size or "S")
        if name in comps:
            if size is not None:
                return ui_no("%s is a component of the summary: it has no size" % name)
            if name in shown:
                return ui_no("%s is already shown in the summary" % name)
            lay["hide"].remove(name)
            return done_full(lay, titles, "")
        return ui_no("%s is not something to place (components of the summary: %s; components under the columns: %s)" % (ui_show(name), ", ".join(comps), ", ".join(tiles_all)))
    if act == "remove":
        if name in placed:
            lay["tiles"] = [t for t in lay["tiles"] if t["n"] != name]
            return done()
        if name in comps:
            if name == "needs":
                return ui_no("needs cannot be removed: the summary always says what waits for you")
            if name not in shown:
                return ui_no("%s is not shown in the summary (shown: %s)" % (name, ", ".join(shown)))
            for k in ("main", "side"):
                if name in lay[k]:
                    lay[k].remove(name)
            lay["hide"].append(name)
            return done()
        return ui_no("%s is not placed (placed under the columns: %s; shown in the summary: %s)" % (ui_show(name), ", ".join(placed) or "none", ", ".join(shown)))
    if act == "size":
        why = tile_placed()
        if why:
            return ui_no(why)
        if args[1] not in LAYOUT_SIZES:
            return ui_no("the size %s is not one of %s" % (ui_show(args[1]), ", ".join(LAYOUT_SIZES)))
        for t in lay["tiles"]:
            if t["n"] == name:
                t["s"] = args[1]
        return done(args[1])
    if act == "move":
        where, other = args[1], args[2]
        if where not in ("before", "after"):
            return ui_no("%s is not before or after" % ui_show(where))
        if name == other:
            return ui_no("%s cannot be moved next to itself" % name)
        if name in placed and other in placed:
            tl = lay["tiles"]
            mine = [t for t in tl if t["n"] == name][0]
            tl.remove(mine)
            at = [t["n"] for t in tl].index(other)
            tl.insert(at + (1 if where == "after" else 0), mine)
            return done("%s %s" % (where, other))
        if name in shown and other in shown:
            for k in ("main", "side"):
                if name in lay[k]:
                    lay[k].remove(name)
            col = "main" if other in lay["main"] else "side"
            lay[col].insert(lay[col].index(other) + (1 if where == "after" else 0), name)
            return done("%s %s" % (where, other))
        return ui_no("move needs two components placed under the columns (%s) or two shown in the summary (%s); %s and %s are not" % (", ".join(placed) or "none", ", ".join(shown), ui_show(name), ui_show(other)))
    if act in ("accent", "hide", "show"):
        why = tile_placed()
        if why:
            return ui_no(why)
        e = look.setdefault(name, {})
        if act == "accent":
            if args[1] not in SPEC_ACCENTS + ("none",):
                return ui_no("the accent %s is not one of %s" % (ui_show(args[1]), ", ".join(SPEC_ACCENTS + ("none",))))
            if args[1] == "none":
                e.pop("accent", None)
            else:
                e["accent"] = args[1]
        else:
            part = args[1]
            if part not in SPEC_PARTS:
                return ui_no("the part %s is not one of %s" % (ui_show(part), ", ".join(SPEC_PARTS)))
            hidden = [p for p in SPEC_PARTS if p in e.get("hide", [])]
            if act == "hide":
                if part in hidden:
                    return ui_no("%s of %s is already hidden" % (part, name))
                hidden.append(part)
            else:
                if part not in hidden:
                    return ui_no("%s of %s is not hidden (hidden: %s)" % (part, name, ", ".join(hidden) or "none"))
                hidden.remove(part)
            if hidden:
                e["hide"] = [p for p in SPEC_PARTS if p in hidden]
            else:
                e.pop("hide", None)
        if not e:
            look.pop(name, None)
        return done(args[1])
    # title
    if name not in spec_names:
        return ui_no("%s is not a spec of this project (specs: %s)" % (ui_show(name), ", ".join(spec_names) or "none"))
    if not ui_title_ok(args[1]):
        return ui_no("the title is 1 to %d characters, with no line break or control character, no space around it and no address" % UI_TITLE)
    titles = dict(titles, **{name: args[1]})
    return done(args[1])


def done_full(lay, titles, detail):
    """A component shown again goes to its default place."""
    lay = ui_full(dict(lay, hide=lay["hide"]))
    return lay, titles, detail, None


def ui_lock(folder):
    """Take the lock of the person's file: a file created with O_EXCL, tried for a few seconds, taken over when older than UI_LOCK_STALE. Returns (path, None) or (None, sentence)."""
    path = folder / "agent-ui.lock"
    try:
        wait = float(os.environ.get("UAK_UI_LOCK_WAIT") or 10)
    except ValueError:
        wait = 10
    end = time.monotonic() + max(0.0, min(wait, 30.0))
    while True:
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return path, None
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > UI_LOCK_STALE:
                    path.unlink()
                    continue
            except OSError:
                continue
        except OSError as exc:
            return None, "ui: could not take the lock (%s)" % (exc.strerror or exc)
        if time.monotonic() >= end:
            return None, "ui: another agent is changing the dashboard right now; run `uak dash ui --state` to read it again, then repeat your action"
        time.sleep(0.05)


def ui_write(folder, body):
    """Write agent-ui.json through a new temporary file (O_EXCL, random name) renamed onto it; None, or the sentence that refuses."""
    fd, tmp = tempfile.mkstemp(dir=str(folder), prefix=".agent-ui.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(body)
        os.chmod(tmp, 0o644)
        os.replace(tmp, str(folder / UI_FILE))
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return "ui: could not write the record (%s)" % (exc.strerror or exc)
    return None


def ui_now():
    try:
        return int(float(os.environ.get("UAK_NOW") or time.time()))
    except ValueError:
        return int(time.time())


def ui_change(root, spec_names, change):
    """Run CHANGE(state) -> (new state, message) or (None, sentence) under the lock; the file is read inside the lock, so two agents never overwrite each other. Returns (message, sentence)."""
    folder = ui_dir(root)
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        return None, "ui: %s is not a real directory" % folder.name
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return None, "ui: could not make the directory (%s)" % (exc.strerror or exc)
    lock, why = ui_lock(folder)
    if why:
        return None, why
    try:
        st = ui_load(root, spec_names)
        new, msg = change(st)
        if new is None:
            return None, msg
        new["rev"] = st["rev"] + 1
        new["log"] = new["log"][-UI_KEEP:]
        why = ui_write(folder, json.dumps(new, indent=1, ensure_ascii=True) + "\n")
        return (None, why) if why else (msg, None)
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def ui_actions(spec_names):
    comps = [n for n, _ in LAYOUT_COMPONENTS]
    tiles = list(LAYOUT_TILES) + [x for x in spec_names if x not in LAYOUT_TILES]
    sizes, parts, tokens = list(LAYOUT_SIZES), list(SPEC_PARTS), list(SPEC_ACCENTS) + ["none"]
    v = {"place": {"name": comps + tiles, "size": sizes}, "remove": {"name": comps[1:] + tiles}, "size": {"name": tiles, "size": sizes}, "move": {"name": comps + tiles, "where": ["before", "after"], "other": comps + tiles},
         "accent": {"name": tiles, "token": tokens}, "hide": {"name": tiles, "part": parts}, "show": {"name": tiles, "part": parts}, "title": {"name": list(spec_names), "text": "1 to %d characters, no control character, no address" % UI_TITLE}}
    return {"v": 1, "command": "uak dash ui ACTION ...", "actions": [{"action": a, "usage": UI_USAGE[a], "values": v[a]} for a in UI_ACTIONS],
            "also": {"--state": "what the person sees, as JSON", "--undo": "takes back the last action, as many times as there are (the last %d are kept)" % UI_KEEP, "--actions": "this list"},
            "never": "the team's layout, PROJECT.md, the claims and the tasks are not touched by any action"}


def un_round(x):
    return int(math.floor(x + 0.5))   # the page's Math.round: halves go up


def un_empty(why, tasks=None):
    """The card's empty state. With TASKS, a data that says "no_forge" while every open task's PR is none (task_prs: no pull request, no address) says "no_prs" (UAK-235)."""
    if tasks is not None and "(no_forge)" in why and not task_prs(tasks) and not task_prs(tasks, other=True):
        why = why.replace("(no_forge)", "(no_prs)")
    return {"state": "empty", "why": why}


def un_viewer(data):
    """Who the page takes as the person looking (js-10 viewer()): the human agent seen last."""
    best = None
    for a in data.get("agents") or []:
        if a.get("is_human") and (best is None or (a.get("last_seen") or 0) > (best.get("last_seen") or 0)):
            best = a
    return best["name"] if best else ""


def un_queue(d):
    late = [t for t in d.get("tasks") or [] if t.get("state") == "REVIEW" and t.get("sub")]
    if not late:
        return un_empty("no review is waiting")
    return {"waiting": len(late), "over_lease": len([t for t in late if t["sub"].get("late")])}


def un_blockers(d):
    tasks = d.get("tasks") or []
    dep, openn = {}, {t["id"]: t for t in tasks if t.get("state") not in ("INTEGRATED", "CANCELLED")}
    unb = {}
    for t in tasks:
        ids = []
        for x in re.findall(r"[A-Z][A-Z0-9]*-\d+", re.sub(r"\([^)]*\)", "", t.get("depends") or "")):
            if x != t["id"] and x not in ids:
                ids.append(x)
        for x in ids:
            unb.setdefault(x, []).append(t["id"])
    found = []
    for tid in openn:
        seen, todo = [], [tid]
        while todo:
            for x in unb.get(todo.pop(0), []):
                if x in openn and x not in seen and x != tid:
                    seen.append(x)
                    todo.append(x)
        if seen:
            found.append((-len(seen), tid))
    if not found:
        return un_empty("nothing waits for another task")
    found.sort()
    return {"blockers": len(found), "behind_top": -found[0][0], "top": found[0][1]}


def un_talk(d):
    msgs, me = d.get("messages") or [], un_viewer(d)
    if not msgs:
        return un_empty("no messages yet")
    def you(m):
        return any(x == "human" or (me and x == me) for x in (re.sub(r"^(agent|task):", "", str(y)) for y in m.get("to") or []))
    return {"messages": len(msgs), "for_you": len([m for m in msgs if you(m)])}


def un_mine(d):
    me = un_viewer(d)
    if not me:
        return un_empty("no identity: set UAK_HUMAN")
    by_agent = {a["name"]: a for a in d.get("agents") or []}
    by_task = {t["id"]: t for t in d.get("tasks") or []}
    now, rows, building = d.get("generated") or 0, 0, 0
    for a in d.get("agents") or []:
        if a.get("is_human") or not (a["name"] == me or by_agent[a["name"]].get("human") == me):
            continue
        rows += 1
        live = (a.get("tasks") or [None])[0]
        t = by_task.get(live["id"]) if live else None
        stalled = bool(t and (t.get("stalled") or (t.get("state") == "CLAIMED" and t.get("lease") and t["lease"] < now)))
        waiting = bool(t and isinstance(t.get("waiting_on"), list) and t["waiting_on"])
        if t and not stalled and t.get("state") == "CLAIMED" and not waiting:
            building += 1
    return {"agents": rows, "building": building} if rows else un_empty("none of the person's agents is working")


def un_merges(d):
    done = [t for t in d.get("tasks") or [] if t.get("state") == "INTEGRATED"]
    if not done:
        return un_empty("nothing has been integrated yet")
    g = d.get("generated") or 0
    return {"integrated": len(done), "since_last_s": max(0, g - (max(t.get("updated") or 0 for t in done) or g))}


def un_clock(d):
    p, g = d.get("progress") or {}, d.get("generated") or 0
    if d.get("mode") != "sprint":
        return un_empty("only in Hackathon mode")
    fz, st = d.get("freeze") or 0, d.get("started") or 0
    if not fz or not st or fz <= st:
        return un_empty("no freeze set")
    gone = max(0, min(100, un_round(100 * (g - st) / (fz - st))))
    return {"plan_done_pct": p.get("done", 0), "time_gone_pct": gone, "gap_points": p.get("done", 0) - gone}


def un_cost(d):
    bt = (d.get("tokens") or {}).get("by_task") or {}
    by, items, tok, hrs = {t["id"]: t for t in d.get("tasks") or []}, [], 0, 0.0
    for k, v in bt.items():
        m = re.match(r"^([\d.]+)\s*h\b", (by.get(k) or {}).get("estimate") or "")
        hh = float(m.group(1)) if m else 0
        if k in by and v > 0 and hh > 0:
            tok, hrs = tok + v, hrs + hh
            items.append((k, v / hh))
    if not items:
        return un_empty("no task with spend has an estimate in hours" if any(v > 0 for v in bt.values()) else "no token spend recorded")
    avg = tok / hrs
    pct = sorted(((-un_round(100 * r / avg), k) for k, r in items))
    return {"tasks": len(items), "over_average": len([x for x in pct if -x[0] > 100]), "top_task": pct[0][1], "top_pct": -pct[0][0]}


def un_countdown(d):
    dl, p = (d.get("event") or {}).get("deadline") or 0, d.get("progress") or {}
    if not dl:
        return un_empty("no deadline set")
    rem = dl - (d.get("generated") or 0)
    left = max(0, (p.get("total") or 0) - ((p.get("states") or {}).get("INTEGRATED") or 0))
    return {"seconds_left": max(0, rem), "past": rem <= 0, "tasks_left": left}


def un_checks(d):
    c = d.get("checks") or {}
    if c.get("state") != "ok" or not c.get("prs"):
        return un_empty("no pull request to show (%s)" % ("no_prs" if c.get("state") == "ok" else c.get("state") or "not_asked"), d.get("tasks") or [])
    prs = c["prs"]
    n = {k: len([p for p in prs if p.get("state") == k]) for k in ("fail", "running", "missing")}
    return {"pull_requests": len(prs), "failing": n["fail"], "running": n["running"], "not_reported": n["missing"], "figure": n["fail"] or n["running"] or n["missing"] or len(prs)}


def un_deploy(d):
    p = d.get("deploy") or {"state": "none"}
    if p.get("state") != "ok":
        return un_empty("no answer to show (%s)" % p.get("state"))
    ans = p.get("answers") or []
    return {"answers": len(ans), "misses": len([a for a in ans if a.get("code") is None]), "last_code": ans[-1].get("code"), "last_ms": ans[-1].get("ms")}


# One entry per component the catalogue places (LAYOUT_TILES): a component without one is a bug the tests name.
UI_NUMBERS = {"queue": un_queue, "blockers": un_blockers, "talk": un_talk, "mine": un_mine, "merges": un_merges, "clock": un_clock, "cost": un_cost,
              "countdown": un_countdown, "checks": un_checks, "deploy": un_deploy}


def ui_numbers(name, spec, data):
    """The numbers a component shows now, from the dashboard's own data: the headline figures a person reads on its card, or {"state": "empty", "why"}
    when the card shows none (the data it draws from is absent)."""
    if spec is not None:
        return {"lines": [str(x)[:200] for x in spec_text(spec, data)[:8]]}
    fn = UI_NUMBERS.get(name)
    return fn(data) if fn else un_empty("no numbers are defined for this component")


def ui_data(root, claims):
    """The data the page draws from, as `uak dash` builds it (what --state and the page both read)."""
    c, backlog = snapshot(root, claims)
    tmp = None if claims else c
    try:
        data = build(Path(c), backlog, project_name(root), root)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    data["checks"] = data.get("checks") or {}
    return data


def ui_state(root, claims, numbers=True):
    entries = specs_collect(root)
    spec_names = [e["name"] for e in entries if "spec" in e]
    st = ui_load(root, spec_names)
    lay, source = ui_base(root, st, spec_names)
    data = ui_data(root, claims) if numbers else None   # UAK-218: what goes to a coding tool carries no numbers (they hold the project's data)
    specs = {e["name"]: e["spec"] for e in entries if "spec" in e}
    look = lay.get("look", {})
    placed = [{"name": n, "kind": "component", "column": "main" if n in lay["main"] else "side"} for n in lay["main"] + lay["side"]]
    for t in lay.get("tiles", []):
        e = look.get(t["n"], {})
        item = {"name": t["n"], "kind": "tile", "size": t["s"]}
        if e.get("accent"):
            item["accent"] = e["accent"]
        if e.get("hide"):
            item["hidden_parts"] = e["hide"]
        if t["n"] in st["titles"]:
            item["title"] = st["titles"][t["n"]]
        if numbers:
            item["numbers"] = ui_numbers(t["n"], specs.get(t["n"]), data)
        placed.append(item)
    on = {t["n"] for t in lay.get("tiles", [])}
    offered = [n for n in list(LAYOUT_TILES) + spec_names if n not in on] + list(lay["hide"])
    changes = [{k: e[k] for k in ("who", "at", "act", "name", "detail")} for e in st["log"][-5:]]
    return {"v": 1, "source": source, "layout": {k: lay[k] for k in ("main", "side", "hide")}, "placed": placed, "offered": offered, "titles": st["titles"], "changes": changes, "undo": len(st["log"])}


def ui_main(argv):
    """`uak dash ui ACTION ARGS | --actions | --state [--claims DIR] | --undo`."""
    ap = argparse.ArgumentParser(prog="uak dash ui", add_help=True)
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--actions", action="store_true")
    grp.add_argument("--state", action="store_true")
    grp.add_argument("--undo", action="store_true")
    ap.add_argument("--claims")
    ap.add_argument("words", nargs="*")
    a = ap.parse_args(argv)
    top = run_git("rev-parse", "--show-toplevel")
    if top.returncode != 0:
        print("ui: not a Git repository", file=sys.stderr)
        return 2
    root = Path(top.stdout.decode("utf-8", "replace").strip())
    try:
        spec_names = [e["name"] for e in specs_collect(root) if "spec" in e]
    except OSError:
        spec_names = []
    if (a.actions or a.state or a.undo) and a.words:
        print("ui: %s takes no action words" % ("--actions" if a.actions else "--state" if a.state else "--undo"), file=sys.stderr)
        return 2
    if a.actions:
        print(json.dumps(ui_actions(spec_names), indent=1))
        return 0
    if a.state:
        try:
            print(json.dumps(ui_state(root, a.claims), indent=1, ensure_ascii=True))
        except Exception as exc:  # noqa: BLE001
            print("ui: the dashboard's data could not be read (%s)" % str(exc)[:200], file=sys.stderr)
            return 2
        return 0
    if a.undo:
        def back(st):
            if not st["log"]:
                return None, "ui: nothing to undo: no action of an agent is recorded"
            last = st["log"][-1]
            new = dict(st, layout=last["before"]["layout"], titles=last["before"]["titles"], log=st["log"][:-1])
            gone = ask_remove_spec(root, last["added"]) if last.get("added") else ""
            return new, "UI_UNDONE %s %s %s%s" % (last["who"], last["act"], last["name"], gone)
        msg, why = ui_change(root, spec_names, back)
    else:
        who = os.environ.get("UAK_AGENT", "")
        if not UI_WHO.fullmatch(who):
            print("ui: an action is made by a named agent: UAK_AGENT must be a name of a-z, 0-9, dashes", file=sys.stderr)
            return 2
        if not a.words:
            print("ui: say what to do: %s" % "; ".join(UI_USAGE[x] for x in UI_ACTIONS), file=sys.stderr)
            return 2
        act, args = a.words[0], a.words[1:]
        if act not in UI_ACTIONS:
            print("ui: %s is not an action (actions: %s)" % (ui_show(act), ", ".join(UI_ACTIONS)), file=sys.stderr)
            return 2

        def make(st):
            base, _ = ui_base(root, st, spec_names)
            lay, titles, detail, why = ui_apply(base, st["titles"], act, args, spec_names)
            if why:
                return None, why
            if lay is None:
                return None, "ui: nothing changed"
            entry = {"id": (st["log"][-1]["id"] + 1) if st["log"] else st["rev"] + 1, "who": who, "at": ui_now(), "act": act, "name": args[0], "detail": detail,
                     "before": {"layout": st["layout"], "titles": st["titles"]}}
            return dict(st, layout=lay, titles=titles, log=st["log"] + [entry]), "UI_DONE %s %s %s" % (who, act, " ".join(args))[:200]
        msg, why = ui_change(root, spec_names, make)
    if why:
        print(why.splitlines()[0], file=sys.stderr)
        return 2
    print(msg)
    return 0


# ---------------------------------------------------------------- `uak dash ask` (UAK-218): the person says what they want to see
# The sentence goes to the person's own coding tool, run headless as the reader of UAK-164 (planning.py: no tools, no file access, a fixed prompt,
# the data on standard input only), bounded in time and output (setup.py's run_command). What is sent: the sentence, the list of actions
# (ui_actions), the format of a spec (fixed by the kit) and the state without its numbers (ask_state). Its answer is DATA: one JSON object
# {"actions": [[ACTION, VALUE, ...], ...], "spec": null | SPEC}, parsed strictly (ask_parse), every action through ui_apply exactly as
# `uak dash ui` typed by a person, a spec through spec_check; anything else refuses the whole answer and nothing changes. Nothing is applied
# without the person's confirmation; what is applied is recorded in agent-ui.json like any action and taken back with --undo.
ASK_MAX_ACTIONS = 12
ASK_ANSWER_MAX = 16384
ASK_KEYS = ("actions", "spec")
ASK_DEPTH = 8


class AskRefused(ValueError):
    """The answer (or the sentence) is refused by the kit's validation: nothing changes."""


class AskFailed(ValueError):
    """The tool could not give an answer (time, size, exit, no result): nothing changes."""


def ask_module(name, file):
    spec = importlib.util.spec_from_file_location(name, str(Path(__file__).with_name(file)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ask_seconds(limit):
    """The time bound: planning.ASK_TIMEOUT, lowered (never raised) by UAK_ASK_SECONDS."""
    try:
        v = float(os.environ.get("UAK_ASK_SECONDS") or limit)
    except ValueError:
        v = limit
    return max(1, min(int(v), limit))


def ask_sentence(v, limit):
    if not isinstance(v, str) or not v.strip():
        raise AskRefused("say what you want to see on your dashboard")
    if len(v) > limit:
        raise AskRefused("the sentence is over %d characters" % limit)
    if UI_BAD_TEXT.search(v):
        raise AskRefused("the sentence is one line of plain text, with no line break or control character")
    return v.strip()


def ask_spec_format():
    """The format of a spec as the tool reads it: the kit's own constants, no project data."""
    return {"keys": list(SPEC_KEYS), "required": ["name", "title", "source", "mark"],
            "name": "1 to 32 characters: a-z, 0-9 and dashes, starting with a letter; never a built-in component or a spec that exists",
            "title": "1 to 40 characters of plain text, never an address",
            "sources": {src: {f: ("number" if t == "n" else "text") for f, t in fields} for src, fields in SPEC_SOURCES.items()},
            "marks": list(SPEC_MARKS), "value_marks": list(SPEC_VALUE_MARKS),
            "where": "at most 3 clauses {field, op, value}; op is one of %s; gt and lt take a number" % ", ".join(SPEC_OPS),
            "group": "a field of the source: the rows become that field and count", "order": "a field of the rows", "desc": "true or false",
            "max": "a whole number from 1 to 12", "fields": "1 to 3 fields of the rows", "value": "a number field of the rows, needed by the value marks",
            "accent": list(SPEC_ACCENTS), "hide": list(SPEC_PARTS)}


def ask_state(st):
    """The state the tool reads: --state without the numbers (they carry task titles, names and messages) and without the changes."""
    keep = ("name", "kind", "column", "size", "accent", "hidden_parts", "title")
    return {"v": 1, "source": st["source"], "layout": st["layout"], "placed": [{k: p[k] for k in keep if k in p} for p in st["placed"]],
            "offered": st["offered"], "titles": st["titles"], "undo": st["undo"]}


def ask_payload(sentence, spec_names, state):
    """Exactly what goes on the tool's standard input, as ASCII JSON."""
    return json.dumps({"sentence": sentence, "actions": ui_actions(spec_names), "spec": ask_spec_format(), "state": ask_state(state)},
                      ensure_ascii=True, separators=(",", ":"))


def _ask_pairs(items):
    out = {}
    for k, v in items:
        if k in out:
            raise AskRefused("the answer repeats the key %s" % ui_show(k))
        out[k] = v
    return out


def _ask_constant(name):
    raise AskRefused("the answer has %s, which is not a JSON value" % name)


def ask_texts(v, depth=0):
    """Every string of the answer, keys too: no control character, line or paragraph separator, or text that is no UTF-8."""
    if depth > ASK_DEPTH:
        raise AskRefused("the answer is nested too deeply")
    if isinstance(v, str):
        if UI_BAD_TEXT.search(v):
            raise AskRefused("a value of the answer has a line break, a control character or text that is no UTF-8")
    elif isinstance(v, dict):
        for k, x in v.items():
            ask_texts(k, depth + 1)
            ask_texts(x, depth + 1)
    elif isinstance(v, list):
        for x in v:
            ask_texts(x, depth + 1)


def ask_parse(text):
    """(actions, spec or None) from the model's text, or AskRefused. The text is one JSON object and nothing else (whitespace around it aside)."""
    if not isinstance(text, str) or len(text) > ASK_ANSWER_MAX:
        raise AskRefused("the answer is over %d characters" % ASK_ANSWER_MAX)
    try:
        obj = json.loads(text.strip(), object_pairs_hook=_ask_pairs, parse_constant=_ask_constant)
    except AskRefused:
        raise
    except (ValueError, RecursionError):
        raise AskRefused("the answer is not one JSON object and nothing else")
    if not isinstance(obj, dict):
        raise AskRefused("the answer is not a JSON object")
    for k in obj:
        if k not in ASK_KEYS:
            raise AskRefused("the answer has the key %s; only actions and spec are read" % ui_show(k))
    acts = obj.get("actions")
    if not isinstance(acts, list):
        raise AskRefused("the answer has no list of actions")
    if len(acts) > ASK_MAX_ACTIONS:
        raise AskRefused("the answer has more than %d actions" % ASK_MAX_ACTIONS)
    ask_texts(obj)
    out = []
    for i, a in enumerate(acts, 1):
        if not isinstance(a, list) or not 1 <= len(a) <= 4 or not all(isinstance(w, str) and 1 <= len(w) <= UI_TITLE for w in a):
            raise AskRefused("action %d is not a list of 1 to 4 short strings" % i)
        if a[0] not in UI_ACTIONS:
            raise AskRefused("action %d: %s is not an action (actions: %s)" % (i, ui_show(a[0]), ", ".join(UI_ACTIONS)))
        out.append(list(a))
    spec = obj.get("spec")
    if spec is not None and not isinstance(spec, dict):
        raise AskRefused("spec is neither null nor a JSON object")
    if not out:
        raise AskRefused("the answer has no action")
    return out, spec


def ask_taken(root):
    """Every spec name in use: the files of the project's and the person's directories (a refused file still holds its name)."""
    names = set(LAYOUT_TILES)
    for d in spec_dirs(root):
        if d:
            try:
                names.update(p.stem for p in d[1].glob("*.json"))
            except OSError:
                pass
    return names


def ask_plan(root, st, spec_names, taken, acts, spec):
    """Validate the whole answer against the state ST, as if a person typed each action in turn: {"steps", "spec", "layout", "titles"} or AskRefused."""
    clean, names = None, list(spec_names)
    if spec is not None:
        clean, why = spec_check(json.loads(json.dumps(spec)))
        if why:
            raise AskRefused(why)
        if clean["name"] in taken:
            raise AskRefused("a spec or a component named %s exists already" % clean["name"])
        if not any(a[0] == "place" and len(a) > 1 and a[1] == clean["name"] for a in acts):
            raise AskRefused("the new spec %s is placed by no action" % clean["name"])
        names.append(clean["name"])
    lay, _ = ui_base(root, st, names)
    titles, prev, steps = st["titles"], st["layout"], []
    for i, a in enumerate(acts, 1):
        new, new_titles, detail, why = ui_apply(lay, titles, a[0], a[1:], names)
        if why:
            raise AskRefused("action %d (%s): %s" % (i, a[0], why[4:] if why.startswith("ui: ") else why))
        steps.append({"words": a, "detail": detail, "before": {"layout": prev, "titles": titles}})
        lay, titles, prev = new, new_titles, new
    return {"steps": steps, "spec": clean, "layout": lay, "titles": titles}


def ask_run(run, planning, tool, payload, seconds):
    """One reading of the payload by TOOL in an empty folder of its own; (text, tokens) or AskFailed."""
    work = tempfile.mkdtemp(prefix="uak-ask-")
    try:
        command = planning.ask_command(tool, cwd=work)
        done = run(command, cwd=work, timeout=seconds, group=True, input=payload, limit=planning.ASK_OUTPUT_MAX)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if done.returncode == 124:
        raise AskFailed("the coding tool took longer than %d seconds and was stopped" % seconds)
    if done.returncode == 125:
        raise AskFailed("the coding tool printed more than %d KiB and was stopped" % (planning.ASK_OUTPUT_MAX // 1024))
    if done.returncode != 0:
        raise AskFailed("the coding tool ended with an error (exit %d)" % done.returncode)
    text, tokens = planning.headless_result(done.stdout or "")
    if text is None:
        raise AskFailed("the coding tool's output is not its JSON answer")
    return text, tokens


def ask_tiles(lay):
    return ["%s %s" % (t["n"], t["s"]) for t in lay.get("tiles", [])]


def ask_view(plan, base, data):
    """What the preview shows (the page's and the terminal's): the actions, the components placed before and after, and what a new spec draws."""
    view = {"steps": [{"words": s["words"], "detail": s["detail"]} for s in plan["steps"]], "before": ask_tiles(base), "after": ask_tiles(plan["layout"]),
            "hidden": [n for n in plan["layout"]["hide"]], "spec": None}
    if plan["spec"]:
        c = plan["spec"]
        try:
            lines = spec_text(c, data) if data is not None else None
            out = spec_rows(c, data) if data is not None else None
        except Exception:  # noqa: BLE001
            lines, out = None, None
        # `lines` is the terminal's summary; the page says the card in its own sentence from `columns`, `count` and `rows` (what a person reads)
        view["spec"] = {"name": c["name"], "title": c["title"], "source": c["source"], "mark": c["mark"], "columns": [str(x)[:40] for x in spec_names(c)],
                        "count": out["count"] if out else 0, "rows": [[str(x)[:60] for x in r] for r in out["rows"][:5]] if out else [],
                        "lines": [str(x)[:200] for x in lines[:10]] if lines else [], "data": lines is not None and out is not None}
    return view


def ask_text(view):
    out = ["ASK_PREVIEW %d action%s, nothing applied yet:" % (len(view["steps"]), "" if len(view["steps"]) == 1 else "s")]
    out += ["  " + " ".join(s["words"]) for s in view["steps"]]
    out.append("  placed under the columns now: %s" % (", ".join(view["before"]) or "none"))
    out.append("  placed after:                 %s" % (", ".join(view["after"]) or "none"))
    sp = view["spec"]
    if sp:
        out.append("  a new component, written in your own directory (every project of yours), as it draws with this project's data:")
        out += ["    " + x for x in sp["lines"]] if sp["data"] else ["    %s · %s · mark %s (the project's data could not be read now)" % (sp["title"], sp["source"], sp["mark"])]
    return out


def ask_who(root):
    who = os.environ.get("UAK_AGENT", "")
    if UI_WHO.fullmatch(who):
        return who
    try:
        words = git("config", "user.name", cwd=root, check=False).decode("utf-8", "replace").split()
    except (OSError, RuntimeError):
        words = []
    name = re.sub(r"[^a-z0-9_-]", "", words[0].lower())[:32] if words else ""
    return name if UI_WHO.fullmatch(name) else "you"


def ask_remove_spec(root, name):
    """--undo of the place that added the person's spec NAME: the file goes too (a plain file of the person's directory only)."""
    if not SPEC_NAME.fullmatch(name):
        return ""
    path = spec_dirs(root)[1][1] / (name + ".json")
    try:
        if path.is_file() and not path.is_symlink():
            path.unlink()
            return " (and removed the spec %s)" % name
    except OSError:
        pass
    return ""


def ask_apply(root, acts, spec, who):
    """Apply a validated answer under the lock of agent-ui.json: the answer is checked again against the state read inside the lock, the new spec
    is written in the person's directory, and each action is recorded as one entry (--undo takes them back one by one). Returns (message, sentence)."""
    spec_names = [e["name"] for e in specs_collect(root) if "spec" in e]
    taken = ask_taken(root)
    wrote = []

    def change(st):
        try:
            plan = ask_plan(root, st, spec_names, taken, acts, spec)
        except AskRefused as exc:
            return None, "ask: the answer was refused, nothing changed: %s" % exc
        if plan["spec"]:
            folder = spec_dirs(root)[1][1]
            why = spec_write(folder, plan["spec"]["name"], json.dumps(plan["spec"], indent=2) + "\n")
            if why:
                return None, "ask: nothing changed: %s" % why
            wrote.append(folder / (plan["spec"]["name"] + ".json"))
        eid = (st["log"][-1]["id"] + 1) if st["log"] else st["rev"] + 1
        added = plan["spec"]["name"] if plan["spec"] else None
        entries = []
        for s in plan["steps"]:
            e = {"id": eid, "who": who, "at": ui_now(), "act": s["words"][0], "name": s["words"][1] if len(s["words"]) > 1 else "", "detail": s["detail"], "before": s["before"]}
            if added and s["words"][0] == "place" and e["name"] == added:
                e["added"], added = added, None
            entries.append(e)
            eid += 1
        return dict(st, layout=plan["layout"], titles=plan["titles"], log=st["log"] + entries), "ASK_APPLIED %d action%s · bash .uak/bin/uak dash ui --undo takes back the last action; run it again for the one before" % (len(entries), "" if len(entries) == 1 else "s")

    msg, why = ui_change(root, spec_names, change)
    if why:
        for p in wrote:
            try:
                p.unlink()
            except OSError:
                pass
    return msg, why


def ask_by_hand(offers):
    codex = any(o.get("harness") == "codex" and o.get("available") for o in offers)
    return ("no coding tool here can read the sentence with no tools and no file access (Claude Code, installed in this project and signed in). %s"
            "Nothing was sent and nothing changed. Do it by hand: `bash .uak/bin/uak dash ui --actions` lists every action and its values, "
            "`bash .uak/bin/uak dash ui ACTION ...` makes one, and a component nobody built is a spec: a JSON file with the keys v, name, title, source, mark "
            "(and where, group, order, desc, max, fields, value, accent, hide; docs/DASHBOARD.md), added with `bash .uak/bin/uak dash widget --add FILE --person`."
            % ("Codex can read files on this computer, so the sentence is not sent to it. " if codex else ""))


def ask_main(argv):
    """`uak dash ask "SENTENCE" [--yes] [--claims DIR]`."""
    ap = argparse.ArgumentParser(prog="uak dash ask")
    ap.add_argument("sentence")
    ap.add_argument("--yes", action="store_true", help="apply the answer after the preview, without asking (an agent only when it was told to)")
    ap.add_argument("--claims")
    a = ap.parse_args(argv)
    planning = ask_module("uak_planning_ask", "planning.py")
    try:
        sentence = ask_sentence(a.sentence, planning.ASK_SENTENCE_MAX)
    except AskRefused as exc:
        print("ask: %s; nothing was sent and nothing changed" % exc, file=sys.stderr)
        return 2
    top = run_git("rev-parse", "--show-toplevel")
    if top.returncode != 0:
        print("ask: not a Git repository", file=sys.stderr)
        return 2
    root = Path(top.stdout.decode("utf-8", "replace").strip())
    setup = ask_module("uak_setup_ask", "setup.py")
    offers = planning.available_planners(root, lambda command, cwd=None, timeout=20, **kw: setup.run_command(command, cwd=cwd, timeout=min(timeout, 20), group=True))
    tool = planning.ask_tool(offers)
    if not tool:
        print("ask: " + ask_by_hand(offers), file=sys.stderr)
        return 2
    seconds = ask_seconds(planning.ASK_TIMEOUT)
    try:
        spec_names = [e["name"] for e in specs_collect(root) if "spec" in e]
        payload = ask_payload(sentence, spec_names, ui_state(root, a.claims, numbers=False))
        print("ASK your sentence goes to Claude Code, run with no tools and no file access, for up to %d s; it gets the sentence, the actions, the format of a spec and the state, nothing else" % seconds, flush=True)
        text, tokens = ask_run(setup.run_command, planning, tool, payload, seconds)
        acts, spec = ask_parse(text)
        st = ui_load(root, spec_names)
        plan = ask_plan(root, st, spec_names, ask_taken(root), acts, spec)
    except AskRefused as exc:
        print("ask: the answer was refused, nothing changed: %s" % exc, file=sys.stderr)
        return 1
    except (AskFailed, OSError, RuntimeError) as exc:
        print("ask: nothing changed: %s" % str(exc)[:300], file=sys.stderr)
        return 1
    try:
        data = ui_data(root, a.claims)
    except Exception:  # noqa: BLE001 - the preview says the data could not be read
        data = None
    print("\n".join(ask_text(ask_view(plan, ui_base(root, st, spec_names)[0], data))) + ("\n  the reading used %d tokens" % tokens if tokens else ""), flush=True)
    if not a.yes:
        ok = False
        if sys.stdin.isatty() and sys.stdout.isatty():
            try:
                ok = input("Apply these changes? [y/N] ").strip().lower() in ("y", "yes")
            except EOFError:
                ok = False
        if not ok:
            print("Nothing changed. To apply it, run the same command with --yes (an agent only when it was told to): the sentence is asked again and shown before it is applied.")
            return 0
    msg, why = ask_apply(root, acts, spec, ask_who(root))
    if why:
        print(why.splitlines()[0], file=sys.stderr)
        return 1
    print(msg)
    return 0


def viewer_of(root, data):
    """UAK-163: who is looking, for the page's "Needs you". The Git identity of this checkout (the one `uak status` and
    setup read): UAK_HUMAN, else the human of UAK_AGENT, else the first word of user.name. Never from the page. `human` is
    True when the project knows this person (an agent of theirs, or a human among its agents); `agents` are theirs."""
    env, name, source = os.environ, "", ""
    if env.get("UAK_HUMAN") or env.get("UAK_AGENT_HUMAN"):
        name, source = env.get("UAK_HUMAN") or env.get("UAK_AGENT_HUMAN"), "env"
    elif env.get("UAK_AGENT"):
        name, source = human_of(env["UAK_AGENT"], {}), "agent"
    else:
        try:
            words = git("config", "user.name", cwd=root, check=False).decode("utf-8", "replace").split()
        except (OSError, RuntimeError):
            words = []
        name, source = (words[0] if words else ""), "git"
    name = re.sub(r"[^a-z0-9_-]", "", name.lower())[:32]
    if not name:
        return {"name": "", "source": "", "human": False, "agents": []}
    agents = data.get("agents") or []
    mine = [a["name"] for a in agents if a.get("human") == name and not a.get("is_human")]
    known = bool(mine) or any(a["name"] == name and a.get("is_human") for a in agents)
    return {"name": name, "source": source, "human": known, "agents": mine}


def main():
    if sys.argv[1:2] == ["layout"]:
        return layout_main(sys.argv[2:])
    if sys.argv[1:2] == ["widget"]:
        return widget_main(sys.argv[2:])
    if sys.argv[1:2] == ["ui"]:
        return ui_main(sys.argv[2:])
    if sys.argv[1:2] == ["ask"]:
        return ask_main(sys.argv[2:])
    ap = argparse.ArgumentParser(prog="uak dash")
    ap.add_argument("--watch", nargs="?", const=20, type=int, default=0)
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--claims")
    ap.add_argument("--fresh", action="store_true", help="accepted; the dashboard and timeline always fetch")
    ap.add_argument("--timeline", metavar="ID")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.timeline:
        return timeline_main(a)
    root = git("rev-parse", "--show-toplevel").decode().strip()
    common = Path(root) / git("rev-parse", "--git-common-dir", cwd=root).decode().strip()
    out = Path(a.out) if a.out else common.resolve() / "uak-dash"
    pal = look_default(out)
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "palette").exists():
        (out / "palette").write_text(pal + "\n", encoding="utf-8")
    tpl = Path(__file__).with_name("dash.html")
    (out / "index.html").write_text(page_html(tpl, pal), encoding="utf-8")
    shutil.copyfile(tpl.with_name("workspace.js"), out / "workspace.js")
    fonts = tpl.with_name("fonts")
    if fonts.is_dir():
        (out / "fonts").mkdir(exist_ok=True)
        for name in FONT_FILES:
            if (fonts / name).is_file():
                shutil.copyfile(fonts / name, out / "fonts" / name)
    repo = project_name(root)
    refresh = a.watch or 20
    opened = False
    while True:
        tmp = None
        try:
            c, backlog = snapshot(root, a.claims)
            tmp = None if a.claims else c
            data = build(Path(c), backlog, repo, root)
            data["refresh"] = refresh
            data["page"] = page_version(tpl)
            if (out / "index.html").read_text(encoding="utf-8") != page_html(tpl, pal):
                (out / "index.html").write_text(page_html(tpl, pal), encoding="utf-8")
            data["live_url"] = (project_live_url(read(Path(root) / ".uak/PROJECT.md")) if a.claims
                                else base_live_url(root))
            data["layout"] = team_layout(root)   # the team's default arrangement of the summary (UAK-165), or None
            data["agent_ui"] = agent_ui_data(root)   # what an agent did to the person's arrangement (UAK-217), or None; the page only shows it
            try:
                data["specs"] = specs_collect(root)   # the components written as specs (UAK-167); the page validates them again
            except OSError:
                data["specs"] = []
            # UAK-212: the forge's checks (any run, once a minute at most) and the deployment (asked only under --watch). A failure
            # here is said in the component's data and never stops the refresh.
            try:
                data["checks"] = checks_refresh(out, data["tasks"], remote_slug(root))
            except Exception as exc:  # noqa: BLE001
                data["checks"] = checks_data(data["tasks"], "error", str(exc)[:200])
            try:
                data["deploy"] = deploy_refresh(out, root, bool(a.watch))
            except Exception as exc:  # noqa: BLE001
                data["deploy"] = dict(deploy_data(""), state="error", why=str(exc)[:200])
            commits = None if a.claims else base_commits(root)
            if commits is not None:
                data["commits"] = commits
            data["mode"] = data.get("mode") or (project_mode(read(Path(root) / ".uak/PROJECT.md")) if a.claims
                                                else base_mode(root))
            data["viewer"] = viewer_of(root, data)   # who is looking, after build (UAK-163)
            body = "window.UAK_DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
            (out / "data.js.tmp").write_text(body, encoding="utf-8")
            os.replace(out / "data.js.tmp", out / "data.js")
            print(f"DASH {out / 'index.html'} · {data['progress']['done']}% integrated · {len(data['agents'])} agents · "
                  f"{len(data['messages'])} messages · refresh {refresh} s", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"DASH_ERROR: {exc}", file=sys.stderr, flush=True)
            if not a.watch:
                return 1
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
        if a.open and not opened:
            webbrowser.open((out / "index.html").resolve().as_uri())
            opened = True
        if not a.watch:
            return 0
        time.sleep(a.watch)


def timeline_main(a):
    """`uak timeline ID [--json] [--claims DIR]`: one task's story, read-only from the claims branch."""
    tid = a.timeline
    if not re.match(r"^[A-Z][A-Z0-9]*-\d+$", tid):
        print("timeline: %s is not a task ID" % tid, file=sys.stderr)
        return 2
    top = run_git("rev-parse", "--show-toplevel")
    root = top.stdout.decode("utf-8", "replace").strip() if top.returncode == 0 else None
    if not root and not a.claims:
        print("timeline: not a Git repository", file=sys.stderr)
        return 2
    tmp = None
    try:
        if not a.claims and run_git("ls-remote", "--exit-code", "--heads", os.environ.get("UAK_REMOTE", "origin"), "claims", cwd=root).returncode != 0:
            print("timeline: no remote claims branch yet", file=sys.stderr)
            return 2
        c, backlog = snapshot(root or ".", a.claims)
        tmp = None if a.claims else c
        c = Path(c)
        now = int(os.environ.get("UAK_NOW") or time.time())
        msgs = [{"n": num(p[0]), "t": num(p[1]), "from": p[2], "to": [x for x in p[3].split(",") if x], "kind": p[4],
                 "task": "" if p[5] == "-" else p[5], "text": p[6]} for p in rows(read(c / "inbox/log.md"), 7) if len(p) >= 7]
        rec = fields(read(c / "tasks" / (tid + ".md")))
        plan = backlog_tasks(backlog + "\n" + read(c / "backlog/TASKS.md")).get(tid, {})
        rec = dict(rec, Title=plan.get("title", ""))
        ctx = tl_ctx(c, msgs)
        if not rec.get("ID") and not plan and tid not in ctx["wl"] and not any(tid in d["text"] for d in ctx["decs"]):
            print("timeline: %s is not on the claims branch" % tid, file=sys.stderr)
            return 1
        tl = timeline(ctx, tid, rec, now, root, {}, history_root=(False if a.claims else root))
        print(json.dumps(tl, ensure_ascii=False, indent=1) if a.json else render_timeline(tl))
        return 0
    except RuntimeError as exc:
        print("timeline: %s" % exc, file=sys.stderr)
        return 1
    finally:
        if tmp:
            shutil.rmtree(str(tmp), ignore_errors=True)


def run():
    try:
        return main()
    except RuntimeError as exc:  # a git failure or timeout before the loop: one line, not a traceback
        print(f"DASH_ERROR: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    import ledger_py  # UAK-136: closes this command's ledger line
    sys.exit(ledger_py.run(run))
