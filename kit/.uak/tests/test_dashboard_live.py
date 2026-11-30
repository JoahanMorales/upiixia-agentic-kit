#!/usr/bin/env python3
"""UAK-212: two components of the catalogue read the outside world, and only dash.py asks it.

Checks: dash.py asks the forge, with its own tool (`gh pr list --json`, one call for every open pull request of the tasks), at most
once per refresh and not more often than once a minute, with a limit of 5 s; each check is passed, failed, running or not reported; a
check's name cannot change the result of another; an answer that does not parse is never a pass; with no forge, no tool, no network
or no answer in time the data says which (the component then takes one row).

Deployment: only `dash.py --watch` asks the `Live-URL` of the base's PROJECT.md (refs/uak/dash-base, never the checkout, a task, a
branch or a message), at most once per refresh and not more often than once a minute: an https address only, one GET with no
credentials and no cookie, no redirect followed (a 3xx is recorded as its code), 3 s at most, the body not read. The last 24 answers
are kept in the directory the page is written to, never in the claims. A run without --watch asks nothing and shows what is kept.
`Live-Check: off` in PROJECT.md turns the request off.

The forge is a fake `gh` first on PATH (a .cmd on Windows); the deployment is a local server on 127.0.0.1. The TLS cases use a CA and
a certificate made here with `openssl` and trusted only through SSL_CERT_FILE, the standard variable of OpenSSL: the product's own
check (a verifying default context) is what runs. Where openssl is missing, the request below the scheme gate is tested over plain
HTTP and the line of the case says so. No request leaves this machine; Git only in throwaway fixtures."""
import argparse
import http.server
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from test_hack import resolve_binary
import test_dashboard_layout as lay
from test_dashboard_layout import NoBrowser, browser, classes, find, text_of, with_tiles

STATE = {"n": 0}


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


def load(root):
    STATE["n"] += 1
    spec = importlib.util.spec_from_file_location("dash_live_%d" % STATE["n"], str(root / ".uak/bin/lib/dash.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- the fake forge
FAKE_GH = r'''import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "calls.log"), "a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
with open(os.path.join(here, "pid"), "w") as fh:
    fh.write(str(os.getpid()))
with open(os.path.join(here, "mode.json"), encoding="utf-8") as fh:
    mode = json.load(fh)
time.sleep(mode.get("sleep", 0))
sys.stderr.write(mode.get("stderr", ""))
sys.stdout.write(mode.get("stdout", "[]"))
sys.stdout.flush()
sys.exit(mode.get("code", 0))
'''


class FakeGh:
    """`gh` on PATH, answering what mode.json says and writing each call's arguments to calls.log."""

    def __init__(self, tmp):
        self.dir = tmp / "fake-gh"
        self.dir.mkdir()
        (self.dir / "fakegh.py").write_text(FAKE_GH, encoding="utf-8")
        if os.name == "nt":   # Windows runs no #!/bin/sh file; shutil.which finds the .cmd through PATHEXT
            (self.dir / "gh.cmd").write_text('@"%s" "%%~dp0fakegh.py" %%*\r\n' % sys.executable, encoding="utf-8")
        else:
            w = self.dir / "gh"
            w.write_text('#!/bin/sh\nexec "%s" "$(dirname "$0")/fakegh.py" "$@"\n' % sys.executable, encoding="utf-8")
            w.chmod(0o755)
        self.say()

    def say(self, stdout="[]", code=0, stderr="", sleep=0):
        (self.dir / "mode.json").write_text(json.dumps({"stdout": stdout, "code": code, "stderr": stderr, "sleep": sleep}), encoding="utf-8")

    def calls(self):
        p = self.dir / "calls.log"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []

    def path(self):
        return str(self.dir) + os.pathsep + os.environ.get("PATH", "")


class OnPath:
    """PATH of this process for an in-process call: the fake first, or only an empty folder (no tool at all)."""

    def __init__(self, value):
        self.value, self.saved = value, None

    def __enter__(self):
        self.saved = os.environ.get("PATH", "")
        os.environ["PATH"] = self.value
        return self

    def __exit__(self, *exc):
        os.environ["PATH"] = self.saved


def run_check(name, status="COMPLETED", conclusion="SUCCESS"):
    return {"__typename": "CheckRun", "name": name, "status": status, "conclusion": conclusion, "workflowName": "ci"}


def status_ctx(name, state):
    return {"__typename": "StatusContext", "context": name, "state": state}


def pr(number, checks, repo="o/r"):
    return {"number": number, "url": "https://github.com/%s/pull/%d" % (repo, number), "statusCheckRollup": checks}


def claims_dir(tmp, tasks=None):
    """A claims checkout written by hand: T-1 CLAIMED with PR 7, T-2 REVIEW with PR 8, T-3 INTEGRATED with PR 9 (closed: never shown),
    T-4 REVIEW with a pull request of another repository (never asked), T-5 AVAILABLE with no PR."""
    c = tmp / "claims"
    (c / "tasks").mkdir(parents=True)
    (c / "meta").mkdir()
    (c / "meta/config.md").write_text("Mode: sprint\n", encoding="utf-8")
    rows = tasks or [("T-1", "CLAIMED", "https://github.com/o/r/pull/7"), ("T-2", "REVIEW", "https://github.com/o/r/pull/8"),
                     ("T-3", "INTEGRATED", "https://github.com/o/r/pull/9"), ("T-4", "REVIEW", "https://github.com/other/x/pull/3"),
                     ("T-5", "AVAILABLE", "")]
    for tid, state, url in rows:
        (c / "tasks" / (tid + ".md")).write_text("ID: %s\nState: %s\nOwner: kit-0\nUpdated: 1\nPR: %s\n" % (tid, state, url), encoding="utf-8")
    return c


def tasks_of(c):
    out = []
    for f in sorted((c / "tasks").glob("*.md")):
        r = dict(x.split(": ", 1) for x in f.read_text(encoding="utf-8").splitlines() if ": " in x)
        out.append({"id": r["ID"], "state": r["State"], "pr": r.get("PR", "").strip(), "title": "title of " + r["ID"]})
    return out


def by_pr(checks):
    return {p["pr"]: p for p in checks["prs"]}


def cells(checks, number):
    p = by_pr(checks)[number]
    return dict(zip(checks["names"], p["c"]))


# ---------------------------------------------------------------- a project and the page's command
def git(fx, *args, env=None):
    return subprocess.run([resolve_binary("git"), "-C", str(fx)] + list(args), check=True, capture_output=True, env=env or clean_env())


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_")) and k not in ("SSL_CERT_FILE", "SSL_CERT_DIR")}
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env.update(extra)
    return env


def project(tmp, base, local=None, remote="https://github.com/o/r.git", name="proj"):
    """A repository whose base (refs/uak/dash-base, what `uak dash` fetches) has BASE as .uak/PROJECT.md; with LOCAL, the checkout
    is on a task branch whose PROJECT.md says LOCAL instead."""
    fx = tmp / name
    fx.mkdir()
    git(fx, "init", "-q", "-b", "main")
    git(fx, "config", "user.name", "Fixture")
    git(fx, "config", "user.email", "fx@example.invalid")
    (fx / ".uak").mkdir()
    (fx / ".uak/PROJECT.md").write_text(base, encoding="utf-8")
    (fx / ".uak/TASKS.md").write_text("# Plan\n", encoding="utf-8")
    git(fx, "add", "-A")
    git(fx, "commit", "-q", "-m", "base")
    git(fx, "update-ref", "refs/uak/dash-base", "HEAD")
    if remote:
        git(fx, "remote", "add", "origin", remote)
    if local is not None:
        git(fx, "checkout", "-q", "-b", "feat/t-1")
        (fx / ".uak/PROJECT.md").write_text(local, encoding="utf-8")
        git(fx, "commit", "-q", "-am", "task")
    return fx


def run_dash(root, fx, out, claims, gh, *extra, env=None, timeout=120):
    e = env or clean_env()
    e["PATH"] = gh.path()
    cmd = [sys.executable, str(root / ".uak/bin/lib/dash.py"), "--claims", str(claims), "--out", str(out)] + list(extra)
    return subprocess.run(cmd, cwd=str(fx), env=e, capture_output=True, text=True, timeout=timeout)


def page_data(out):
    text = (out / "data.js").read_text(encoding="utf-8")
    head = "window.UAK_DATA = "
    expect(text.startswith(head), "data.js starts with the assignment")
    return json.loads(text[len(head):].rstrip().rstrip(";"))


class Watch:
    """`dash.py --watch 1` run by this test (and ended by it) until it printed N refreshes."""

    def __init__(self, root, fx, out, claims, gh, env=None):
        e = env or clean_env()
        e["PATH"] = gh.path()
        cmd = [sys.executable, "-u", str(root / ".uak/bin/lib/dash.py"), "--claims", str(claims), "--out", str(out), "--watch", "1"]
        self.p = subprocess.Popen(cmd, cwd=str(fx), env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.lines = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.lines.append(line)

    def until(self, n, seconds=60):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if len([x for x in self.lines if x.startswith("DASH ")]) >= n:
                return
            if self.p.poll() is not None:
                break
            time.sleep(0.1)
        raise AssertionError("--watch printed %d refreshes, not %d: %r" % (len([x for x in self.lines if x.startswith("DASH ")]), n, self.lines[-6:]))

    def stop(self):
        if self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait(10)


# ---------------------------------------------------------------- the local deployment
class Site:
    """A server on 127.0.0.1 that counts every connection (a TLS handshake that fails is still one) and records each request.
    /ok 200 and its body only 4 s later (a client that reads the body would miss the 3 s limit); /redirect 301 to /ok with a cookie;
    /slow headers after 5 s; /down 503."""

    def __init__(self, tls=None):
        site = self
        self.connections, self.requests = 0, []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                site.requests.append({"path": self.path, "method": "GET", "headers": {k.lower(): v for k, v in self.headers.items()}})
                try:
                    if self.path == "/redirect":
                        self.send_response(301)
                        self.send_header("Location", "/ok")
                        self.send_header("Set-Cookie", "session=abc")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                    elif self.path == "/slow":
                        time.sleep(5)
                        self.send_response(200)
                        self.end_headers()
                    elif self.path == "/down":
                        self.send_response(503)
                        self.send_header("Content-Length", "4")
                        self.end_headers()
                        self.wfile.write(b"down")
                    else:
                        self.send_response(200)
                        self.send_header("Content-Length", "100000")
                        self.end_headers()
                        self.wfile.flush()
                        time.sleep(4)
                        self.wfile.write(b"x" * 100000)
                except OSError:
                    pass

            def do_HEAD(self):
                site.requests.append({"path": self.path, "method": "HEAD", "headers": {k.lower(): v for k, v in self.headers.items()}})
                self.send_response(200)
                self.end_headers()

        class S(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def get_request(self):
                sock, addr = self.socket.accept()
                site.connections += 1
                return sock, addr

            def handle_error(self, request, client_address):
                pass

        self.srv = S(("127.0.0.1", 0), H)
        if tls:
            import ssl
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(str(tls["leaf"]), str(tls["key"]))
            self.srv.socket = ctx.wrap_socket(self.srv.socket, server_side=True, do_handshake_on_connect=False)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def url(self, path, scheme="https"):
        return "%s://127.0.0.1:%d%s" % (scheme, self.port, path)

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def openssl():
    found = shutil.which("openssl")
    if found:
        return found
    if os.name == "nt":
        base = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git"
        for p in (base / "usr/bin/openssl.exe", base / "mingw64/bin/openssl.exe"):
            if p.is_file():
                return str(p)
    return None


def make_tls(tmp):
    """A CA and a certificate for 127.0.0.1 signed by it, made here; None when openssl is not installed."""
    exe = openssl()
    if not exe:
        return None
    d = tmp / "tls"
    d.mkdir()
    (d / "ca.cnf").write_text("[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ca\n[dn]\nCN=uak test CA\n"
                              "[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n"
                              "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n", encoding="utf-8")
    (d / "leaf.cnf").write_text("[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=127.0.0.1\n", encoding="utf-8")
    (d / "leaf.ext").write_text("[leaf]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
                                "extendedKeyUsage=serverAuth\nsubjectAltName=IP:127.0.0.1\nsubjectKeyIdentifier=hash\n"
                                "authorityKeyIdentifier=keyid\n", encoding="utf-8")
    env = dict(os.environ, MSYS_NO_PATHCONV="1", MSYS2_ARG_CONV_EXCL="*")
    for args in (["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "2", "-config", "ca.cnf"],
                 ["req", "-new", "-newkey", "rsa:2048", "-nodes", "-keyout", "leaf.key", "-out", "leaf.csr", "-config", "leaf.cnf"],
                 ["x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-set_serial", "2", "-days", "2",
                  "-out", "leaf.pem", "-extfile", "leaf.ext", "-extensions", "leaf"]):
        r = subprocess.run([exe] + args, cwd=str(d), capture_output=True, text=True, env=env, timeout=120)
        expect(r.returncode == 0, "openssl %s: %s" % (args[0], r.stderr[-400:]))
    return {"ca": d / "ca.pem", "leaf": d / "leaf.pem", "key": d / "leaf.key"}


class Trust:
    """SSL_CERT_FILE of this process names the test's CA (the standard OpenSSL variable the product's default context reads)."""

    def __init__(self, tls):
        self.tls, self.saved = tls, None

    def __enter__(self):
        self.saved = os.environ.get("SSL_CERT_FILE")
        if self.tls:
            os.environ["SSL_CERT_FILE"] = str(self.tls["ca"])
        return self

    def __exit__(self, *exc):
        if self.saved is None:
            os.environ.pop("SSL_CERT_FILE", None)
        else:
            os.environ["SSL_CERT_FILE"] = self.saved


def kept(out):
    p = out / "deploy.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def plain(mod, site, path):
    """The request below the scheme gate, over plain HTTP to the local server: the same function the https probe calls."""
    import http.client
    return mod.http_answer(http.client.HTTPConnection("127.0.0.1", site.port, timeout=mod.PROBE_SECONDS), path, mod.PROBE_SECONDS)


# ---------------------------------------------------------------- the cases
def checks_show_pass_fail_running_and_missing(root, tmp):
    """One call of `gh pr list --json` for the open pull requests of the tasks; each cell passed, failed, running or not reported; the
    failing pull request first with the name of the failing check; the order does not depend on the forge's; closed tasks, other
    repositories and pull requests the forge does not list as open are left out; the page's data carries it; the minute rule holds."""
    mod = load(root)
    gh = FakeGh(tmp)
    c = claims_dir(tmp)
    answer = [pr(8, [run_check("lint"), run_check("test"), run_check("build"), status_ctx("audit", "PENDING")]),
              pr(7, [run_check("lint", "COMPLETED", "FAILURE"), run_check("test"), run_check("build", "IN_PROGRESS", None)]),
              pr(99, [run_check("lint", "COMPLETED", "FAILURE")]),
              pr(3, [run_check("lint", "COMPLETED", "FAILURE")], repo="other/x")]
    gh.say(json.dumps(answer))
    out = tmp / "out1"
    out.mkdir()
    with OnPath(gh.path()):
        ch = mod.checks_refresh(out, tasks_of(c), "o/r")
    expect(ch["state"] == "ok" and ch["asked"] > 0, "the forge answered: %r" % ch)
    calls = gh.calls()
    expect(len(calls) == 1, "one call for every pull request: %r" % calls)
    a = calls[0]
    expect(a[:2] == ["pr", "list"] and "--json" in a and a[a.index("-R") + 1] == "o/r" and "statusCheckRollup" in a[a.index("--json") + 1],
           "gh pr list -R o/r --json ...statusCheckRollup: %r" % a)
    expect(ch["names"] == ["lint", "test", "build", "audit"], "the names, first seen by pull request number: %r" % ch["names"])
    expect([p["pr"] for p in ch["prs"]] == [7, 8], "only the open pull requests of open tasks of this repository, the failing one first: %r" % ch["prs"])
    expect(cells(ch, 7) == {"lint": "fail", "test": "pass", "build": "running", "audit": "missing"}, "PR 7: %r" % cells(ch, 7))
    expect(cells(ch, 8) == {"lint": "pass", "test": "pass", "build": "pass", "audit": "running"}, "PR 8: %r" % cells(ch, 8))
    p7, p8 = by_pr(ch)[7], by_pr(ch)[8]
    expect(p7["state"] == "fail" and p7["failed"] == ["lint"] and p7["task"] == "T-1" and p7["url"] == "https://github.com/o/r/pull/7", "PR 7: %r" % p7)
    expect(p8["state"] == "running" and p8["failed"] == [] and p8["task"] == "T-2", "PR 8: %r" % p8)
    # every outcome GitHub gives, and a pull request with no check at all
    gh.say(json.dumps([pr(7, [run_check("a", "COMPLETED", "NEUTRAL"), run_check("b", "COMPLETED", "SKIPPED"), run_check("c", "COMPLETED", "CANCELLED"),
                              run_check("d", "COMPLETED", "TIMED_OUT"), run_check("e", "QUEUED", None), status_ctx("f", "SUCCESS"),
                              status_ctx("g", "ERROR"), status_ctx("h", "FAILURE"), status_ctx("i", "EXPECTED"), run_check("j", "COMPLETED", "ACTION_REQUIRED")]),
                       pr(8, [])]))
    out2 = tmp / "out2"
    out2.mkdir()
    with OnPath(gh.path()):
        ch = mod.checks_refresh(out2, tasks_of(c), "o/r")
    expect(cells(ch, 7) == {"a": "pass", "b": "pass", "c": "fail", "d": "fail", "e": "running", "f": "pass", "g": "fail", "h": "fail", "i": "running", "j": "fail"},
           "each outcome: %r" % cells(ch, 7))
    expect(by_pr(ch)[7]["failed"] == ["c", "d", "g", "h", "j"], "every failing name, in order: %r" % by_pr(ch)[7]["failed"])
    expect(set(cells(ch, 8).values()) == {"missing"} and by_pr(ch)[8]["state"] == "missing", "no check reported is not a pass: %r" % by_pr(ch)[8])
    # PR 8 failing and PR 7 passing: 8 comes first, whatever order the forge gives
    for order in (1, -1):
        gh.say(json.dumps([pr(7, [run_check("lint")]), pr(8, [run_check("lint", "COMPLETED", "FAILURE")])][::order]))
        o = tmp / ("out-order%d" % order)
        o.mkdir()
        with OnPath(gh.path()):
            ch = mod.checks_refresh(o, tasks_of(c), "o/r")
        expect([p["pr"] for p in ch["prs"]] == [8, 7] and [p["state"] for p in ch["prs"]] == ["fail", "pass"], "fail first: %r" % ch["prs"])
    # the page's data, from the command; a second run within the minute reuses the answer; a minute later it asks again
    fx = project(tmp, "Mode: sprint\n")
    gh.say(json.dumps(answer))
    before = len(gh.calls())
    out = tmp / "page"
    r = run_dash(root, fx, out, c, gh)
    expect(r.returncode == 0, r.stdout + r.stderr)
    d = page_data(out)
    expect(d["checks"]["state"] == "ok" and [p["pr"] for p in d["checks"]["prs"]] == [7, 8] and d["checks"]["prs"][0]["failed"] == ["lint"],
           "data.js carries the checks: %r" % d.get("checks"))
    expect(len(gh.calls()) == before + 1, "one call in the refresh")
    r = run_dash(root, fx, out, c, gh)
    expect(r.returncode == 0 and len(gh.calls()) == before + 1, "not more often than once a minute: %d calls" % (len(gh.calls()) - before))
    expect(page_data(out)["checks"]["prs"][0]["failed"] == ["lint"], "the kept answer is shown")
    keep = json.loads((out / "checks.json").read_text(encoding="utf-8"))
    keep["asked"] -= 61
    (out / "checks.json").write_text(json.dumps(keep), encoding="utf-8")
    r = run_dash(root, fx, out, c, gh)
    expect(r.returncode == 0 and len(gh.calls()) == before + 2, "a minute later it asks again")
    expect(not [p for p in c.rglob("*") if p.name in ("checks.json", "deploy.json")], "nothing is kept in the claims")


def a_slow_forge_says_so_and_does_not_block(root, tmp):
    """A forge that does not answer in 5 s is stopped at 5 s (its process ended), the data says timeout and claims no result, and the
    refresh writes the page anyway."""
    mod = load(root)
    expect(mod.FORGE_SECONDS == 5, "the limit is 5 s: %r" % mod.FORGE_SECONDS)
    gh = FakeGh(tmp)
    gh.say(json.dumps([pr(7, [run_check("lint")])]), sleep=30)
    c = claims_dir(tmp)
    out = tmp / "out"
    out.mkdir()
    started = time.monotonic()
    with OnPath(gh.path()):
        ch = mod.checks_refresh(out, tasks_of(c), "o/r")
    took = time.monotonic() - started
    expect(4.5 <= took < 8, "stopped at the limit: %.1f s" % took)
    expect(ch["state"] == "timeout" and ch["prs"] == [] and ch["count"] == 2, "the data says it, with no result: %r" % ch)
    if os.name != "nt":
        pid = int((gh.dir / "pid").read_text())
        time.sleep(0.3)
        gone = False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            gone = True
        except PermissionError:
            gone = False
        if not gone:   # a zombie of our own child is not a running forge
            try:
                gone = "Z" in Path("/proc/%d/stat" % pid).read_text().split(")")[-1].split()[0]
            except OSError:
                gone = True
        expect(gone, "the forge's process is ended at the limit")
    fx = project(tmp, "Mode: sprint\n")
    page = tmp / "page"
    started = time.monotonic()
    r = run_dash(root, fx, page, c, gh)
    took = time.monotonic() - started
    expect(r.returncode == 0 and took < 25, "the refresh finishes: %.1f s %s" % (took, r.stderr))
    d = page_data(page)
    expect(d["checks"]["state"] == "timeout" and d["checks"]["prs"] == [], "the page says timeout: %r" % d["checks"])
    expect(d["tasks"] and d["progress"], "the rest of the page is written")


def a_check_name_cannot_change_another(root, tmp):
    """Names holding `|`, a newline, a quote and a fragment of JSON, the words of a result, nothing at all: each cell is its own check's
    result, in any order; the same name twice is the worse of the two; a check with no name, an unknown word or an answer that does
    not parse is never a pass."""
    mod = load(root)
    gh = FakeGh(tmp)
    c = claims_dir(tmp)
    names = [("lint|completed|success", "FAILURE"), ("a\nb", "SUCCESS"), ('x","conclusion":"SUCCESS', "FAILURE"), ("ok|success", "FAILURE"),
             ("", "SUCCESS"), ("  ", "FAILURE"), ("__proto__", "SUCCESS"), ("test", "SUCCESS"), ("build|in_progress|", "SUCCESS"), ("é ✓", "FAILURE")]
    want = {n: ("pass" if v == "SUCCESS" else "fail") for n, v in names}
    for k, order in enumerate((1, -1)):
        gh.say(json.dumps([pr(7, [run_check(n, "COMPLETED", v) for n, v in names][::order]), pr(8, [run_check("lint|completed|success")])]))
        out = tmp / ("out%d" % k)
        out.mkdir()
        with OnPath(gh.path()):
            ch = mod.checks_refresh(out, tasks_of(c), "o/r")
        expect(cells(ch, 7) == want, "each name keeps its own result (order %d): %r" % (order, cells(ch, 7)))
        expect(cells(ch, 8)["lint|completed|success"] == "pass" and cells(ch, 8)["ok|success"] == "missing", "PR 8: %r" % cells(ch, 8))
        expect(by_pr(ch)[7]["failed"] == [n for n, v in names if v == "FAILURE"][::order], "the failing names, as given: %r" % by_pr(ch)[7]["failed"])
    # the same name twice (a matrix): the worse result; a nameless check, an unknown word: the pull request is not a pass
    gh.say(json.dumps([pr(7, [run_check("test"), run_check("test", "COMPLETED", "FAILURE"), run_check("lint")]),
                       pr(8, [run_check("lint"), {"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "SUCCESS"}, "junk", run_check("x", "COMPLETED", "MAYBE")])]))
    out = tmp / "dup"
    out.mkdir()
    with OnPath(gh.path()):
        ch = mod.checks_refresh(out, tasks_of(c), "o/r")
    expect(cells(ch, 7)["test"] == "fail" and cells(ch, 7)["lint"] == "pass", "the same name twice: %r" % cells(ch, 7))
    expect(by_pr(ch)[8]["state"] == "missing" and cells(ch, 8)["x"] == "missing" and cells(ch, 8)["lint"] == "pass", "unreadable parts: %r" % by_pr(ch)[8])
    # every readable check passed, one entry could not be read: the pull request is still not a pass
    gh.say(json.dumps([pr(7, [run_check("lint"), {"__typename": "CheckRun", "name": None, "status": "COMPLETED", "conclusion": "FAILURE"}]),
                       pr(8, [run_check("lint"), "junk"])]))
    out = tmp / "unread"
    out.mkdir()
    with OnPath(gh.path()):
        ch = mod.checks_refresh(out, tasks_of(c), "o/r")
    expect([by_pr(ch)[n]["state"] for n in (7, 8)] == ["missing", "missing"] and [by_pr(ch)[n]["unread"] for n in (7, 8)] == [1, 1],
           "an entry that cannot be read keeps the pull request from passing: %r" % ch["prs"])
    # answers that do not parse: nothing passes
    for k, bad in enumerate(("not json", json.dumps([pr(7, [run_check("lint")])])[:-7], json.dumps({"prs": []}), json.dumps([pr(7, "lint|COMPLETED|SUCCESS")]), "")):
        gh.say(bad)
        out = tmp / ("bad%d" % k)
        out.mkdir()
        with OnPath(gh.path()):
            ch = mod.checks_refresh(out, tasks_of(c), "o/r")
        passed = [p for p in ch["prs"] if p["state"] == "pass" or "pass" in p["c"]]
        expect(not passed, "answer %d is never a pass: %r" % (k, ch))
        expect(ch["state"] in ("unparsable", "ok"), "answer %d: %r" % (k, ch["state"]))
        if k in (0, 1, 2, 4):
            expect(ch["state"] == "unparsable" and ch["prs"] == [], "answer %d does not parse: %r" % (k, ch))


def no_forge_takes_one_row(root, tmp):
    """The data says which it is, with no result and no call where none is needed: no forge (no GitHub remote), no tool (no gh on
    PATH), no network, the tool failing, no answer in time is the slow case; and no open pull request at all."""
    mod = load(root)
    gh = FakeGh(tmp)
    c = claims_dir(tmp)
    tasks = tasks_of(c)

    def ask(slug, path=None, name="o"):
        out = tmp / ("out-" + name)
        out.mkdir()
        with OnPath(path if path is not None else gh.path()):
            return mod.checks_refresh(out, tasks, slug)
    for url, slug in (("https://github.com/O/R.git", "O/R"), ("git@github.com:O/R.git", "O/R"), ("https://github.com/o/r", "o/r"),
                      ("ssh://git@github.com/o/r.git", "o/r"), ("https://gitlab.com/o/r.git", None), ("/srv/git/r.git", None), ("", None),
                      ("https://github.com/o/r/extra", None), ("https://github.com/o;r/x.git", None)):
        expect(mod.forge_slug(url) == slug, "the remote %r is %r: %r" % (url, slug, mod.forge_slug(url)))
    ch = ask(None, name="noforge")
    # no forge to ask: every GitHub pull request of an open task counts (T-1, T-2 and T-4's of another repository)
    expect(ch["state"] == "no_forge" and ch["prs"] == [] and ch["count"] == 3 and not gh.calls(), "no forge: %r" % ch)
    empty = tmp / "empty-bin"
    empty.mkdir()
    ch = ask("o/r", str(empty), "notool")
    expect(ch["state"] == "no_tool" and ch["prs"] == [], "no tool: %r" % ch)
    gh.say("", code=1, stderr="error connecting to api.github.com\ncheck your internet connection or https://githubstatus.com\n")
    ch = ask("o/r", name="nonet")
    expect(ch["state"] == "no_network" and ch["prs"] == [], "no network: %r" % ch)
    gh.say("", code=4, stderr="To get started with GitHub CLI, please run:  gh auth login\n")
    ch = ask("o/r", name="noauth")
    expect(ch["state"] == "error" and "gh auth login" in ch["why"] and ch["prs"] == [], "the tool failed, and says why: %r" % ch)
    n = len(gh.calls())
    out = tmp / "out-noprs"
    out.mkdir()
    with OnPath(gh.path()):
        ch = mod.checks_refresh(out, [t for t in tasks if t["id"] in ("T-3", "T-5")], "o/r")
    expect(ch["state"] == "no_prs" and ch["count"] == 0 and len(gh.calls()) == n, "no open pull request: nothing asked: %r" % ch)
    # the command: a remote that is not GitHub asks nothing and the page says no forge
    fx = project(tmp, "Mode: sprint\n", remote="https://gitlab.com/o/r.git")
    page = tmp / "page"
    r = run_dash(root, fx, page, c, gh)
    d = page_data(page)
    expect(r.returncode == 0 and d["checks"]["state"] == "no_forge" and len(gh.calls()) == n, "the page: %r" % d["checks"])
    # build alone (the wizard, tests) never asks and says so
    built = mod.build(c, "", "demo")
    expect(built["checks"]["state"] == "not_asked" and built["checks"]["count"] == 3 and built["checks"]["prs"] == [], "build: %r" % built["checks"])


def deployment_records_the_last_answers(root, tmp):
    """Under --watch the Live-URL of the base answers with a code and a time in milliseconds; a miss is recorded as a miss with no
    time; the last 24 answers are kept in the page's directory (never in the claims), oldest out first; one request a minute at most."""
    mod = load(root)
    expect((mod.PROBE_SECONDS, mod.ASK_EVERY, mod.DEPLOY_KEEP) == (3, 60, 24), "3 s, once a minute, 24 kept")
    tls = make_tls(tmp)
    site = Site(tls)
    gh = FakeGh(tmp)
    try:
        fx = project(tmp, "Mode: sprint\nLive-URL: %s\n" % site.url("/ok"))
        out = tmp / "out"
        out.mkdir()
        now = int(time.time())
        old = [{"t": now - 3600 + 60 * i, "code": 200, "ms": 100 + i, "miss": ""} for i in range(30)]
        (out / "deploy.json").write_text(json.dumps({"url": site.url("/ok"), "answers": old}), encoding="utf-8")
        with Trust(tls):
            dep = mod.deploy_refresh(out, fx, True)
        expect(site.connections == 1, "one request: %d" % site.connections)
        k = kept(out)
        expect(len(k["answers"]) == 24 and k["answers"][:23] == old[-23:], "the last 24, oldest out first: %r" % k["answers"][:2])
        last = k["answers"][-1]
        expect(dep["answers"] == k["answers"] and dep["last"] == last and dep["state"] == "ok" and dep["url"] == site.url("/ok") and dep["watch"] is True,
               "the data shows what is kept: %r" % dep)
        if tls:
            expect(last["code"] == 200 and isinstance(last["ms"], int) and 0 <= last["ms"] < 3000 and last["miss"] == "", "an answer: %r" % last)
        else:
            expect(last["code"] is None and last["ms"] is None and last["miss"] == "tls", "no openssl here: the https request to a plain server is a miss: %r" % last)
        # within the minute nothing is asked; a minute later one more
        with Trust(tls):
            mod.deploy_refresh(out, fx, True)
        expect(site.connections == 1 and len(kept(out)["answers"]) == 24, "not more often than once a minute")
        k = kept(out)
        k["answers"][-1]["t"] -= 61
        (out / "deploy.json").write_text(json.dumps(k), encoding="utf-8")
        with Trust(tls):
            mod.deploy_refresh(out, fx, True)
        expect(site.connections == 2 and len(kept(out)["answers"]) == 24, "a minute later: %d" % site.connections)
        # a missed answer: nothing listens; a slow answer: stopped at 3 s; the codes of the answers below the scheme gate
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        dead = s.getsockname()[1]
        s.close()
        fx2 = project(tmp, "Live-URL: https://127.0.0.1:%d/\n" % dead, name="dead")
        out2 = tmp / "out2"
        out2.mkdir()
        miss = mod.deploy_refresh(out2, fx2, True)["last"]
        expect(miss["code"] is None and miss["ms"] is None and miss["miss"] == "refused" and miss["t"] > 0, "a miss: %r" % miss)
        plain_site = Site()
        try:
            for path, code in (("/ok", 200), ("/down", 503), ("/redirect", 301)):
                a = plain(mod, plain_site, path)
                expect(a["code"] == code and isinstance(a["ms"], int) and a["miss"] == "", "%s: %r" % (path, a))
            started = time.monotonic()
            a = plain(mod, plain_site, "/slow")
            expect(a["miss"] == "timeout" and a["code"] is None and time.monotonic() - started < 3.8, "slow: %r" % a)
        finally:
            plain_site.close()
        if tls:
            fx3 = project(tmp, "Live-URL: %s\n" % site.url("/down"), name="down")
            out3 = tmp / "out3"
            out3.mkdir()
            with Trust(tls):
                expect(mod.deploy_refresh(out3, fx3, True)["last"]["code"] == 503, "a 503 is an answer with its code")
            fx4 = project(tmp, "Live-URL: %s\n" % site.url("/slow"), name="slowp")
            out4 = tmp / "out4"
            out4.mkdir()
            started = time.monotonic()
            with Trust(tls):
                a = mod.deploy_refresh(out4, fx4, True)["last"]
            expect(a["miss"] == "timeout" and time.monotonic() - started < 3.8, "a slow answer over https: %r" % a)
        # the command under --watch: three refreshes, one request, kept beside the page and not in the claims
        c = claims_dir(tmp)
        before = sorted(p.relative_to(c).as_posix() for p in c.rglob("*"))
        page = tmp / "page"
        conns = site.connections
        env = clean_env(SSL_CERT_FILE=str(tls["ca"])) if tls else clean_env()
        w = Watch(root, fx, page, c, gh, env=env)
        try:
            w.until(3)
        finally:
            w.stop()
        expect(site.connections == conns + 1, "three refreshes, one request: %d" % (site.connections - conns))
        d = page_data(page)
        expect(d["deploy"]["state"] == "ok" and len(d["deploy"]["answers"]) == 1 and d["deploy"]["watch"] is True, "the page: %r" % d["deploy"])
        expect((page / "deploy.json").is_file() and sorted(p.relative_to(c).as_posix() for p in c.rglob("*")) == before, "kept beside the page, the claims untouched")
        if tls:
            expect(d["deploy"]["last"]["code"] == 200, "over https: %r" % d["deploy"]["last"])
    finally:
        site.close()
    return "tls" if tls else "no openssl"


def only_https_and_no_redirect(root, tmp):
    """An address that is not https, or that carries credentials, is never asked (the server sees nothing); a redirect is recorded as
    its code and never followed; one GET with no cookie and no credentials; the body is not read; the certificate is verified."""
    mod = load(root)
    site = Site()
    try:
        for url in (site.url("/ok", "http"), "ftp://127.0.0.1:%d/" % site.port, "https://user:pw@127.0.0.1:%d/ok" % site.port, "javascript:alert(1)"):
            expect(mod.probe(url) is None, "%s is not asked" % url)
        for k, line in enumerate(("Live-URL: %s" % site.url("/ok", "http"), "Live-URL: https://user:pw@127.0.0.1:%d/ok" % site.port)):
            fx = project(tmp, line + "\n", name="bad%d" % k)
            out = tmp / ("bad%d-out" % k)
            out.mkdir()
            dep = mod.deploy_refresh(out, fx, True)
            expect(dep["state"] == "invalid" and dep["answers"] == [] and not (out / "deploy.json").exists(), "%r: %r" % (line, dep))
        expect(site.connections == 0 and not site.requests, "the server saw nothing: %d" % site.connections)
        # below the scheme gate: one GET, no cookie, no credentials, the 301 not followed, the body not read
        a = plain(mod, site, "/redirect")
        expect(a["code"] == 301 and [r["path"] for r in site.requests] == ["/redirect"], "a redirect is its code: %r %r" % (a, site.requests))
        h = site.requests[0]["headers"]
        expect(site.requests[0]["method"] == "GET" and "cookie" not in h and "authorization" not in h and "proxy-authorization" not in h, "no credentials: %r" % h)
        a = plain(mod, site, "/redirect")
        expect("cookie" not in site.requests[1]["headers"], "the cookie set by the first answer is not sent back")
        started = time.monotonic()
        a = plain(mod, site, "/ok")
        expect(a["code"] == 200 and time.monotonic() - started < 2.5, "the body (4 s later) is not read: %r %.1f" % (a, time.monotonic() - started))
        expect(len(site.requests) == 3, "one request each: %r" % [r["path"] for r in site.requests])
    finally:
        site.close()
    tls = make_tls(tmp)
    if not tls:
        return "no openssl"
    secure = Site(tls)
    try:
        with Trust(tls):
            a = mod.probe(secure.url("/redirect"))
            expect(a["code"] == 301 and [r["path"] for r in secure.requests] == ["/redirect"], "over https a redirect is its code: %r" % a)
            started = time.monotonic()
            a = mod.probe(secure.url("/ok"))
            expect(a["code"] == 200 and time.monotonic() - started < 2.5, "over https the body is not read: %r" % a)
            h = secure.requests[-1]["headers"]
            expect("cookie" not in h and "authorization" not in h, "no credentials: %r" % h)
        a = mod.probe(secure.url("/ok"))   # no SSL_CERT_FILE: the test's CA is not trusted
        expect(a["code"] is None and a["miss"] == "tls", "an untrusted certificate is a miss, never an answer: %r" % a)
    finally:
        secure.close()
    return "tls"


def a_run_without_watch_asks_nothing(root, tmp):
    """`uak dash` without --watch makes no request to the Live-URL and shows the answers kept by the last --watch run; with nothing
    kept it says it is waiting for one."""
    mod = load(root)
    site = Site()
    gh = FakeGh(tmp)
    try:
        url = site.url("/ok")
        fx = project(tmp, "Live-URL: %s\n" % url)
        c = claims_dir(tmp)
        page = tmp / "page"
        page.mkdir()
        now = int(time.time())
        old = [{"t": now - 600, "code": 200, "ms": 210, "miss": ""}, {"t": now - 300, "code": None, "ms": None, "miss": "timeout"},
               {"t": now - 100, "code": 301, "ms": 190, "miss": ""}]
        (page / "deploy.json").write_text(json.dumps({"url": url, "answers": old}), encoding="utf-8")
        r = run_dash(root, fx, page, c, gh)
        expect(r.returncode == 0, r.stderr)
        expect(site.connections == 0, "no request without --watch: %d" % site.connections)
        d = page_data(page)["deploy"]
        expect(d["state"] == "ok" and d["answers"] == old and d["last"] == old[-1] and d["watch"] is False and d["url"] == url, "what is kept: %r" % d)
        dep = mod.deploy_refresh(page, fx, False)
        expect(site.connections == 0 and dep["answers"] == old, "in-process too: %r" % dep)
        # nothing kept: waiting for a --watch run; kept answers of another address are not this one's
        fx2 = project(tmp, "Live-URL: %s\n" % site.url("/down"), name="other")
        dep = mod.deploy_refresh(page, fx2, False)
        expect(dep["state"] == "waiting" and dep["answers"] == [] and site.connections == 0, "another address, nothing kept: %r" % dep)
        empty = tmp / "empty"
        empty.mkdir()
        expect(mod.deploy_refresh(empty, fx, False)["state"] == "waiting", "nothing kept yet")
        # no Live-URL: it says so; and the build alone (no command) never asks
        fx3 = project(tmp, "Mode: sprint\n", name="nourl")
        expect(mod.deploy_refresh(empty, fx3, True)["state"] == "none", "no Live-URL")
        fx4 = project(tmp, "Live-URL: none\n", name="noneurl")
        expect(mod.deploy_refresh(empty, fx4, True)["state"] == "none", "Live-URL: none is no address")
        built = mod.build(c, "", "demo")
        expect(built["deploy"]["state"] in ("none", "waiting", "off", "invalid") and built["deploy"]["answers"] == [], "build: %r" % built["deploy"])
        expect(site.connections == 0, "still nothing asked")
    finally:
        site.close()


def the_check_can_be_turned_off(root, tmp):
    """`Live-Check: off` in the base's PROJECT.md (or this checkout's) stops the request; the data says off and keeps nothing; the
    address comes from the base only: a task branch that changes Live-URL, or a claims file that names one, is never asked."""
    mod = load(root)
    site = Site()
    other = Site()
    try:
        url = site.url("/ok")
        for k, line in enumerate(("Live-Check: off", "- **Live-Check:** off", "Live-Check: `off`")):
            fx = project(tmp, "Live-URL: %s\n%s\n" % (url, line), name="off%d" % k)
            out = tmp / ("off%d-out" % k)
            out.mkdir()
            dep = mod.deploy_refresh(out, fx, True)
            expect(dep["state"] == "off" and dep["answers"] == [] and not (out / "deploy.json").exists(), "%r: %r" % (line, dep))
        expect(site.connections == 0, "off asks nothing: %d" % site.connections)
        fx = project(tmp, "Live-URL: %s\n" % url, local="Live-URL: %s\nLive-Check: off\n" % url, name="localoff")
        out = tmp / "localoff-out"
        out.mkdir()
        expect(mod.deploy_refresh(out, fx, True)["state"] == "off" and site.connections == 0, "off in this checkout is off too")
        # on (the key absent, or `on`): one request, to the base's address, never the branch's
        fx = project(tmp, "Live-URL: %s\nLive-Check: on\n" % url, local="Live-URL: %s\n" % other.url("/ok"), name="on")
        out = tmp / "on-out"
        out.mkdir()
        dep = mod.deploy_refresh(out, fx, True)
        expect(site.connections == 1 and other.connections == 0 and dep["url"] == url and dep["state"] == "ok", "the base's address only: %r" % dep)
        # the command: a claims file naming another address, and the branch's, are never asked
        c = claims_dir(tmp)
        (c / "base-project.md").write_text("Live-URL: %s\n" % other.url("/ok"), encoding="utf-8")
        gh = FakeGh(tmp)
        page = tmp / "page"
        w = Watch(root, fx, page, c, gh)
        try:
            w.until(2)
        finally:
            w.stop()
        expect(other.connections == 0, "never the claims' or the branch's address")
        expect(page_data(page)["deploy"]["url"] == url, "the page names the base's address")
        offfx = project(tmp, "Live-URL: %s\nLive-Check: off\n" % url, name="offcmd")
        page2 = tmp / "page2"
        n = site.connections
        w = Watch(root, offfx, page2, c, gh)
        try:
            w.until(2)
        finally:
            w.stop()
        expect(site.connections == n and page_data(page2)["deploy"]["state"] == "off", "the command with the check off asks nothing")
    finally:
        site.close()
        other.close()


# ---------------------------------------------------------------- the two components drawn (UAK-212): sizes, cells, states
SIZES = lay.SIZES
NAMES = ["lint", "test", "build", "audit"]
PRS = [
    {"task": "T-1", "title": "build the base", "pr": 7, "url": "https://x/pull/7", "state": "fail", "c": ["fail", "pass", "running", "missing"], "failed": ["lint"], "unread": 0},
    {"task": "T-2", "title": "first review", "pr": 8, "url": "https://x/pull/8", "state": "running", "c": ["pass", "pass", "running", "pass"], "failed": [], "unread": 0},
    {"task": "T-3", "title": "second review", "pr": 9, "url": "https://x/pull/9", "state": "pass", "c": ["pass", "pass", "pass", "pass"], "failed": [], "unread": 0}]
GLYPH = {"pass": "M3 6.5l2.2 2.2L9 3.5", "fail": "M3 3l6 6M9 3l-6 6", "run": "", "missing": "M3 6h6"}   # the drawn mark of each state (a path), none for the half-filled running cell


def checks_of(state="ok", prs=PRS, names=NAMES, why="", count=3):
    return {"state": state, "why": why, "asked": lay.G, "every": 60, "seconds": 5, "count": count, "names": names if state == "ok" else [], "prs": prs if state == "ok" else []}


def answers(n=24, miss_at=(9,)):
    out = []
    for i in range(n):
        t = lay.G - (n - i) * 300
        out.append({"t": t, "code": None, "ms": None, "miss": "timeout"} if i in miss_at else {"t": t, "code": 200, "ms": 200 + i, "miss": ""})
    return out


def deploy_of(state="ok", ans=None, url="https://demo.example.dev/app", why=""):
    ans = answers() if ans is None and state == "ok" else (ans or [])
    return {"state": state, "url": url, "watch": True, "every": 60, "seconds": 3, "keep": 24, "answers": ans, "last": ans[-1] if ans else None, "why": why}


def live_data(root, tmp, checks=None, deploy=None):
    data, _ = lay.claims(root, tmp)
    data["checks"] = checks or checks_of()
    data["deploy"] = deploy or deploy_of()
    return data


def comp(root, tmp, data, name, size, lang="en"):
    return lay.sized(root, tmp, data, name, size, lang=lang)


def cell_rows(t):
    return [(classes(x)[1], "".join((p.get("a") or {}).get("d", "") for p in find(x, lambda y: y["t"] == "path")), (x.get("a") or {}).get("aria-label")) for x in find(t, lambda y: y["t"] == "i" and "ck" in classes(y) and (y.get("a") or {}).get("aria-label"))]


def checks_matrix_in_three_sizes(root, tmp):
    """Checks: the matrix of the mock-up, pull requests across and checks down, each cell a letter and a shape (passed, failed,
    running, not reported), the failing pull request first, with the name of the failing check; S the number and a small matrix,
    M the matrix and the rows, L the matrix, the rows with their tasks and the key."""
    data = live_data(root, tmp)
    s, m, l = (comp(root, tmp, data, "checks", z) for z in SIZES)
    cells = cell_rows(m)
    kinds = [c[0] for c in cells]
    expect(kinds == ["fail", "pass", "pass", "pass", "pass", "pass", "run", "run", "pass", "missing", "pass", "pass"], "the cells by check then by pull request: %r" % kinds)
    expect(all(c[1] == GLYPH[c[0]] for c in cells) and len(set(GLYPH.values())) == 4, "each state has its own mark: %r" % cells)
    expect(cells[0][2] == "lint: failed" and cells[6][2] == "build: running" and cells[9][2] == "audit: not reported", "each cell says its check and state: %r" % cells)
    heads = [text_of(x) for x in find(m, lambda y: "ph2" in classes(y))]
    expect(heads == ["#7", "#8", "#9"], "failing first: %r" % heads)
    expect([text_of(x) for x in find(m, lambda y: "rl2" in classes(y))] == NAMES, "the checks name the rows")
    expect(text_of(find(s, lambda y: "k" in classes(y))[0]).strip() == "1" and "failing" in text_of(s), "S: one pull request fails: %r" % text_of(s))
    expect("#7 fails lint" in text_of(s) and len(cell_rows(s)) == 12 and not [x for x in find(s, lambda y: "rl2" in classes(y)) if text_of(x).strip()], "S: the failing one by name, a small matrix with no labels")
    rows = [text_of(x) for x in find(m, lambda y: y["t"] == "li")]
    expect(len(rows) == 3 and "#7" in rows[0] and "fails lint" in rows[0] and "running" in rows[1] and "all passed" in rows[2], "M: a row per pull request: %r" % rows)
    lrows = [text_of(x) for x in find(l, lambda y: y["t"] == "li")]
    expect(len(lrows) == 3 and "T-1" in lrows[0] and "build the base" in lrows[0], "L: with the task and the title: %r" % lrows)
    expect(all(w in text_of(l) for w in ("passed", "failed", "running", "not reported")) and len(find(l, lambda y: "kk" in classes(y))) == 4, "L: the key tells the four marks")
    return "node"


def a_project_file_with_windows_line_ends_is_read(root, tmp):
    """The Live-URL and the switch are read from a PROJECT.md written with CRLF (a file edited on Windows)."""
    mod = load(root)
    d = mod.deploy_data("Mode: sprint\r\nLive-URL: https://demo.example.dev/app\r\nLive-Check: on\r\n")
    expect(d["state"] == "waiting" and d["url"] == "https://demo.example.dev/app", "the address is read: %r" % d)
    expect(mod.deploy_data("Live-URL: https://demo.example.dev/\r\nLive-Check: off\r\n")["state"] == "off", "and the switch")


def checks_when_nothing_passes_or_fails(root, tmp):
    """The number of S follows what there is: failing, else running, else not reported, else passing."""
    run = [dict(PRS[1])]
    miss = [dict(PRS[0], state="missing", c=["pass", "missing", "pass", "pass"], failed=[])]
    ok = [dict(PRS[2])]
    for prs, num, word in ((run, "1", "running"), (miss, "1", "not reported"), (ok, "1", "passing")):
        t = comp(root, tmp, live_data(root, tmp, checks=checks_of(prs=prs)), "checks", "S")
        expect(text_of(find(t, lambda y: "k" in classes(y))[0]).strip() == num and word in text_of(t), "%s: %r" % (word, text_of(t)))
    return "node"


def checks_names_are_text(root, tmp):
    """A check or a title written as markup or with a `|` is shown as that text, in every size."""
    names = ["<b>bad</b>", "a|b"]
    prs = [{"task": "T-1", "title": "<i>t</i>", "pr": 7, "url": "https://x/pull/7", "state": "fail", "c": ["fail", "pass"], "failed": ["<b>bad</b>"], "unread": 0}]
    data = live_data(root, tmp, checks=checks_of(prs=prs, names=names, count=1))
    for z in SIZES:
        t = comp(root, tmp, data, "checks", z)
        expect(not find(t, lambda y: y["t"] in ("b", "u") and text_of(y).strip() in ("bad",)), "%s: no markup from a name" % z)
        if z != "S":
            expect("<b>bad</b>" in text_of(t) and "a|b" in text_of(t), "%s: the names as text: %r" % (z, text_of(t)))
    return "node"


def each_state_of_checks_takes_one_row(root, tmp):
    """Not asked, no pull request, no forge, no tool, no network, a slow forge, a failing forge and an unreadable answer: one row that
    says which, at every size; the rows differ from each other."""
    seen = {}
    for st in ("not_asked", "no_prs", "no_forge", "no_tool", "no_network", "timeout", "error", "unparsable"):
        c = checks_of(state=st, why="boom" if st == "error" else "", count=0 if st in ("not_asked", "no_prs") else 2)
        for z in SIZES:
            t = comp(root, tmp, live_data(root, tmp, checks=c), "checks", z)
            li = find(t, lambda y: y["t"] == "li")
            expect(len(li) == 1 and "why" in classes(li[0]) and not find(t, lambda y: "cm" in classes(y)), "%s at %s: one row: %r" % (st, z, text_of(t)))
            seen.setdefault(st, set()).add(text_of(li[0]))
        expect(len(seen[st]) == 1, "the same words at every size")
    expect(len({next(iter(v)) for v in seen.values()}) == len(seen), "each state says its own thing: %r" % seen)
    expect("5 s" in next(iter(seen["timeout"])) and "boom" in next(iter(seen["error"])) and "2 open" in next(iter(seen["no_network"])), "the limit, the reason and the count are said")
    return "node"


def deployment_draws_the_answers(root, tmp):
    """Deployment: S the time of the last answer and the curve, M the curve with its axes and the code and address, L the curve and the
    last five answers; the missed answer is marked on the curve with a cross and a line, and counted."""
    data = live_data(root, tmp)
    s, m, l = (comp(root, tmp, data, "deploy", z) for z in SIZES)
    for t in (s, m, l):
        expect(len(find(t, lambda y: y["t"] == "path" and "x" in classes(y) and "miss" in classes(y))) == 1, "the missed answer is marked once")
        expect(len(find(t, lambda y: y["t"] == "line" and "miss" in classes(y))) == 1, "and has its line")
    expect("223 ms" in text_of(s) and "1 miss in the last 24 answers" in text_of(s), "S: %r" % text_of(s))
    expect("demo.example.dev/app" in text_of(m) and "200" in text_of(m) and "1 miss" in text_of(m), "M: %r" % text_of(m))
    rows = [text_of(x) for x in find(l, lambda y: y["t"] == "li")]
    expect(len(rows) == 5 and "223 ms" in rows[0] and "200" in rows[0], "L: the last five, newest first: %r" % rows)
    expect("https://demo.example.dev/app" in text_of(l) and "1 miss in the last 24 answers" in text_of(l), "L names the address")
    only_miss = answers(3, miss_at=(0, 2))
    t = comp(root, tmp, live_data(root, tmp, deploy=deploy_of(ans=only_miss)), "deploy", "S")
    expect(len(find(t, lambda y: y["t"] == "path" and "x" in classes(y))) == 2 and "timed out" in text_of(t) and "bad" in "".join(" ".join(classes(y)) for y in find(t, lambda y: True)), "a last answer that missed says how: %r" % text_of(t))
    return "node"


def each_state_of_deployment_takes_one_row(root, tmp):
    """Waiting, no address, an address that is not https, off and an error: one row that says which, at every size."""
    seen = {}
    cases = {"waiting": deploy_of("waiting"), "none": deploy_of("none", url=""), "invalid": deploy_of("invalid", url="http://x.dev"), "off": deploy_of("off"), "error": deploy_of("error", why="boom")}
    for st, d in cases.items():
        for z in SIZES:
            t = comp(root, tmp, live_data(root, tmp, deploy=d), "deploy", z)
            li = find(t, lambda y: y["t"] == "li")
            expect(len(li) == 1 and "why" in classes(li[0]) and not find(t, lambda y: y["t"] == "svg"), "%s at %s: one row: %r" % (st, z, text_of(t)))
            seen.setdefault(st, set()).add(text_of(li[0]))
    texts = {k: next(iter(v)) for k, v in seen.items()}
    expect(len(set(texts.values())) == 5, "each says its own thing: %r" % texts)
    expect("uak dash --watch" in texts["waiting"] and "Live-URL" in texts["none"] and "PROJECT.md" in texts["none"] and "http://x.dev" in texts["invalid"] and "off" in texts["off"] and "boom" in texts["error"], "what to do is said: %r" % texts)
    return "node"


def both_have_three_sizes(root, tmp):
    """Both components come in S, M and L: S one column, M two, L two by two rows; nothing leaves its card at 1280 or 390 px, nothing
    scrolls sideways, the four kinds of cell tell apart without colour, both are offered in Verify whatever the data, and the
    Spanish page has no English left."""
    data = live_data(root, tmp)
    for name in ("checks", "deploy"):
        for z in SIZES:
            expect((comp(root, tmp, data, name, z).get("a") or {}).get("data-sz") == z, "%s at %s" % (name, z))
    probe = """() => { const t = document.querySelector('.deck > .tile'), c = t.querySelector('.card'), r = e => e.getBoundingClientRect();
      const kids = Array.from(c.querySelectorAll('*')).filter(e => r(e).width && (r(e).bottom > r(c).bottom + 1 || r(e).right > r(c).right + 1)).map(e => e.tagName + '.' + e.className);
      return { out: kids.slice(0, 6), empty: Math.round(r(c).height), sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }; }"""
    for name in ("checks", "deploy"):
        for z in SIZES:
            with browser(root, tmp, data, seed=with_tiles([(name, z)])) as pg:
                box = pg.evaluate(probe)
                expect(not box["out"], "%s %s: nothing leaves the card: %r" % (name, z, box))
                if name == "checks":
                    look = pg.evaluate("() => Array.from(document.querySelectorAll('.cm .ck')).map(e => [e.className.replace('ck ', ''), e.innerHTML, getComputedStyle(e).backgroundColor + '|' + getComputedStyle(e).borderTopStyle])")
                    by = {}
                    for k, g, paint in look:
                        by[k] = (g, paint)
                    expect(len(by) == 4 and len({v[1] for v in by.values()}) == 4, "%s %s: four looks: %r" % (name, z, by))
                    expect(len({v[0] for v in by.values()}) == 4, "%s %s: four marks: %r" % (name, z, by))
                expect(not pg.errors, pg.errors)
    with browser(root, tmp, data, phone=True, seed=with_tiles([("checks", "S"), ("checks", "M"), ("checks", "L"), ("deploy", "S"), ("deploy", "M"), ("deploy", "L")])) as pg:
        box = pg.evaluate("() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })")
        expect(box["sw"] <= box["cw"], "no sideways scroll at 390 px: %r" % box)
    with browser(root, tmp, data) as pg:
        pg.evaluate("document.querySelector('[data-f=\"tray:open\"]').click()")
        pg.wait_for_selector(".tray")
        pg.evaluate("document.querySelector('.tray [data-cat=\"Verify\"]').click()")
        got = pg.evaluate("Array.from(document.querySelectorAll('.tray .opt')).map(o => o.getAttribute('data-c'))")
        expect(got == ["checks", "deploy"], "Verify offers both: %r" % got)
    for bad in (checks_of("no_forge"), checks_of("timeout")):
        with browser(root, tmp, live_data(root, tmp, checks=bad, deploy=deploy_of("none", url="")), seed={}) as pg:
            pg.evaluate("document.querySelector('[data-f=\"tray:open\"]').click()")
            pg.wait_for_selector(".tray")
            pg.evaluate("document.querySelector('.tray [data-cat=\"Verify\"]').click()")
            expect(pg.evaluate("document.querySelectorAll('.tray .opt').length") == 2, "offered when empty too")
    es = [t for t in lay.tiles_page(root, tmp, data, [("checks", "S"), ("checks", "M"), ("checks", "L"), ("deploy", "S"), ("deploy", "M"), ("deploy", "L")], lang="es")["texts"] if t.strip()]
    english = [x for x in es if re.search(r"(Checks|Deployment|pull requests? (failing|passing|running)|last answer|fails|passed|miss)", x)]
    expect(not english, "English left in the Spanish tiles: %r" % english[:6])
    return "browser"


def a_kept_answer_with_a_boolean_is_dropped(root, tmp):
    """A kept answer whose ms or code is a boolean has the wrong type (True is an int in Python): it is dropped like any other."""
    mod = load(root)
    good = {"t": 5, "code": 200, "ms": 10, "miss": ""}
    bad = [dict(good, ms=True), dict(good, ms=False), dict(good, code=True), dict(good, code=False), dict(good, t=True)]
    expect(mod.deploy_answers(bad + [good]) == [good], "only the well-typed answer is kept: %r" % mod.deploy_answers(bad + [good]))
    expect(mod.deploy_answers([dict(good, code=None, ms=None, miss="timeout")]) != [], "a miss with no code and no time stays")


# ---------------------------------------------------------------- UAK-215: the bounds hold when the server or the disk misbehaves
# A server in its own process (so its threads and sockets are not counted with the client's) that sends one byte every 0.2 s: "tls"
# the first record of a TLS handshake (16 KB announced), "http" a plain answer, "tls-answer" a full-speed handshake (the test's
# certificate) and then the answer. Each connection prints CLOSED and the seconds it lived once the client has closed it (or OPEN
# after 20 s: the trickle stops there, so a failing case cannot hang the suite).
TRICKLE = r'''import select, socket, ssl, sys, threading, time
mode = sys.argv[1]
ctx = None
if mode == "tls-answer":
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(sys.argv[2], sys.argv[3])
HANDSHAKE = b"\x16\x03\x03\x40\x00\x02\x00\x3f\xfc\x03\x03" + bytes(range(256)) * 64
ANSWER = b"HTTP/1.1 200 OK\r\nX-Slow: " + b"a" * 60000
srv = socket.socket()
srv.bind(("127.0.0.1", 0))
srv.listen(8)
print("PORT %d" % srv.getsockname()[1], flush=True)


def serve(c):
    t0 = time.monotonic()
    said = "OPEN"
    try:
        if ctx is not None:
            c.settimeout(5)
            c = ctx.wrap_socket(c, server_side=True)
        data, i = (HANDSHAKE if mode == "tls" else ANSWER), 0
        while time.monotonic() - t0 < 20:
            ready, _, _ = select.select([c], [], [], 0.2)
            if ready and not c.recv(65536):
                said = "CLOSED"
                break
            c.sendall(data[i:i + 1])
            i += 1
    except (OSError, ValueError):
        said = "CLOSED"
    print("%s %.2f" % (said, time.monotonic() - t0), flush=True)
    try:
        c.close()
    except OSError:
        pass


while True:
    conn, _ = srv.accept()
    threading.Thread(target=serve, args=(conn,), daemon=True).start()
'''


class Trickle:
    """The trickling server above, started and ended by this test."""

    def __init__(self, tmp, mode, tls=None):
        script = tmp / "trickle.py"
        script.write_text(TRICKLE, encoding="utf-8")
        args = [sys.executable, "-u", str(script), mode] + ([str(tls["leaf"]), str(tls["key"])] if tls else [])
        self.p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.lines = []
        threading.Thread(target=self._read, daemon=True).start()
        end = time.monotonic() + 30
        while not [x for x in self.lines if x.startswith("PORT ")]:
            if time.monotonic() > end or self.p.poll() is not None:
                self.stop()
                raise AssertionError("the trickling server did not start: %r" % self.lines[-4:])
            time.sleep(0.05)
        self.port = int([x for x in self.lines if x.startswith("PORT ")][0].split()[1])

    def _read(self):
        for line in self.p.stdout:
            self.lines.append(line.strip())

    def ends(self, n, seconds):
        """The first N connection ends the server printed, waiting SECONDS at most."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = [x for x in self.lines if x.startswith(("CLOSED ", "OPEN "))]
            if len(got) >= n:
                return got[:n]
            time.sleep(0.05)
        return [x for x in self.lines if x.startswith(("CLOSED ", "OPEN "))]

    def stop(self):
        if self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait(10)


def open_sockets():
    """The sockets of this process that still hold a connection (a socket marked closed while a reader holds it still does)."""
    import gc
    return {id(o) for o in gc.get_objects() if isinstance(o, socket.socket) and o.fileno() != -1}


def a_trickled_handshake_leaves_no_thread(root, tmp):
    """A server that sends its TLS handshake, or its answer, one byte at a time: the request is a timeout at the 3 s bound, and by then
    the connection is closed whatever state it is in: no thread of the request is left, no socket stays open in this process, and the
    server sees the client close it. Why: the review of UAK-212 showed a worker that outlived the bound (one thread per minute)."""
    import http.client
    mod = load(root)
    tls = make_tls(tmp)
    cases = [("tls", None), ("http", None)] + ([("tls-answer", tls)] if tls else [])
    for mode, cert in cases:
        sub = tmp / ("trickle-" + mode)
        sub.mkdir()
        srv = Trickle(sub, mode, cert)
        try:
            threads, socks = set(threading.enumerate()), open_sockets()
            started = time.monotonic()
            with Trust(cert):
                if mode == "http":
                    a = mod.http_answer(http.client.HTTPConnection("127.0.0.1", srv.port, timeout=mod.PROBE_SECONDS), "/", mod.PROBE_SECONDS)
                else:
                    a = mod.probe("https://127.0.0.1:%d/" % srv.port)
            took = time.monotonic() - started
            expect(a["code"] is None and a["ms"] is None and a["miss"] == "timeout" and took < 3.8, "%s: a timeout at the bound: %r %.1f s" % (mode, a, took))
            end = started + 6   # a fixed bound: a worker that outlives it fails here instead of hanging the suite
            while time.monotonic() < end:
                left_threads = [t.name for t in threading.enumerate() if t not in threads and t.is_alive()]
                left_socks = open_sockets() - socks
                if not left_threads and not left_socks:
                    break
                time.sleep(0.05)
            gone = time.monotonic() - started
            expect(not left_threads and not left_socks and gone < 4.5, "%s: nothing of the request is left after the bound: threads %r, sockets %d, %.1f s" % (mode, left_threads, len(left_socks), gone))
            ends = srv.ends(1, 4)
            expect(len(ends) == 1 and ends[0].startswith("CLOSED ") and float(ends[0].split()[1]) < 4.5, "%s: the server sees the connection closed: %r" % (mode, ends))
        finally:
            srv.stop()
    return "tls" if tls else "no openssl: handshake and plain answer"


def unkept_site(tmp):
    tls = make_tls(tmp)
    return tls, Site(tls)


def a_failed_write_keeps_the_once_a_minute_rule(root, tmp):
    """The answers cannot be written beside the page (here a path under a file, and a directory named deploy.json, on every system):
    the watcher still asks at most once a minute, from the time of the last request it keeps in memory for the run, and the data says
    the answers could not be kept."""
    mod = load(root)
    tls, site = unkept_site(tmp)
    gh = FakeGh(tmp)
    try:
        fx = project(tmp, "Mode: sprint\nLive-URL: %s\n" % site.url("/ok"))
        (tmp / "a-file").write_text("not a directory\n", encoding="utf-8")
        out = tmp / "a-file" / "out"
        now = int(time.time())
        with Trust(tls):
            first = mod.deploy_refresh(out, fx, True, now=now)
            expect(site.connections == 1, "one request: %d" % site.connections)
            for later in (1, 30, 59):
                dep = mod.deploy_refresh(out, fx, True, now=now + later)
                expect(site.connections == 1, "%d s later, nothing asked although nothing was kept: %d" % (later, site.connections))
            expect(first["state"] == "error" and "could not be kept" in first.get("why", "") and dep["state"] == "error" and dep.get("why") == first.get("why"), "the data says so: %r" % dep)
            mod.deploy_refresh(out, fx, True, now=now + 61)
            expect(site.connections == 2, "a minute later, one more: %d" % site.connections)
        # the command: a directory where deploy.json would go, three refreshes, one request, no temporary file left
        c = claims_dir(tmp)
        page = tmp / "page"
        (page / "deploy.json").mkdir(parents=True)
        conns = site.connections
        w = Watch(root, fx, page, c, gh, env=clean_env(SSL_CERT_FILE=str(tls["ca"])) if tls else clean_env())
        try:
            w.until(3)
        finally:
            w.stop()
        d = page_data(page)["deploy"]
        expect(site.connections == conns + 1, "three refreshes, one request: %d" % (site.connections - conns))
        expect(d["state"] == "error" and "could not be kept" in d.get("why", "") and not (page / "deploy.json.tmp").exists(), "the page's data: %r" % d)
    finally:
        site.close()
    return "tls" if tls else "no openssl"


def the_page_says_the_answers_were_not_kept(root, tmp):
    """What deploy_refresh returns when the answers cannot be kept is drawn as one row that says so, at every size."""
    mod = load(root)
    tls, site = unkept_site(tmp)
    try:
        fx = project(tmp, "Live-URL: %s\n" % site.url("/ok"))
        (tmp / "a-file").write_text("x", encoding="utf-8")
        with Trust(tls):
            dep = mod.deploy_refresh(tmp / "a-file" / "out", fx, True)
    finally:
        site.close()
    expect(site.connections == 1, "asked once: %d" % site.connections)
    for z in SIZES:
        t = comp(root, tmp, live_data(root, tmp, deploy=dep), "deploy", z)
        li = find(t, lambda y: y["t"] == "li")
        expect(len(li) == 1 and "why" in classes(li[0]) and "could not be kept" in text_of(li[0]), "%s: the row says the answers were not kept: %r" % (z, text_of(t)))
    return "node"


TESTS = [checks_show_pass_fail_running_and_missing, a_slow_forge_says_so_and_does_not_block, a_check_name_cannot_change_another,
         no_forge_takes_one_row, deployment_records_the_last_answers, only_https_and_no_redirect, a_run_without_watch_asks_nothing,
         the_check_can_be_turned_off, checks_matrix_in_three_sizes, a_project_file_with_windows_line_ends_is_read, checks_when_nothing_passes_or_fails, checks_names_are_text, each_state_of_checks_takes_one_row,
         deployment_draws_the_answers, each_state_of_deployment_takes_one_row, both_have_three_sizes, a_kept_answer_with_a_boolean_is_dropped,
         a_trickled_handshake_leaves_no_thread, a_failed_write_keeps_the_once_a_minute_rule, the_page_says_the_answers_were_not_kept]


def main():
    parser = argparse.ArgumentParser()   # the CI runner calls every file with `--package <kit>`: a path is never a case name
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_")]:
        del os.environ[key]
    os.environ.pop("SSL_CERT_FILE", None)
    failed = ran = skipped = 0
    only = args.case or []
    for test in [t for t in TESTS if not only or t.__name__ in only]:
        ran += 1
        tmp = Path(tempfile.mkdtemp(prefix="uak-live-"))
        started = time.monotonic()
        try:
            how = test(root, tmp)
            print("PASS %s (%s%.2fs)" % (test.__name__, (how + ", ") if how else "", time.monotonic() - started), flush=True)
        except NoBrowser:
            skipped += 1   # a case that needs node or Chromium and finds none: a counted skip in the form ci_select reads, never a PASS
            print("SKIP %s (no browser)" % test.__name__, flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]), flush=True)
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    if not ran:
        failed += 1
        print("FAIL no test ran (a file that runs nothing must not pass)")
    print("TEST_DASHBOARD_LIVE_RESULT %s failed=%d skipped=%d" % ("PASS" if not failed else "FAIL", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
