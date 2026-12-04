#!/usr/bin/env python3
"""UAK-271: a venue's network is said to be the network.

  an_ssh_port_22_failure_names_https          ssh to github.com refused or timed out on port 22 (a stand-in ssh that prints
                                              git's words): the first words and the three tries are today's; then the two ways
                                              over 443 as commands to paste, owner and repository read from the remote URL
                                              (scp-like, ssh:// and https forms, a login in the URL never shown); a remote that
                                              is not GitHub gets the sentence and no GitHub command; nothing rewrites a config
  the_unreachable_error_says_it_is_the_network  a real closed local port, a host that does not resolve (nowhere.invalid)
                                              and the stand-in say it is the network and not the kit, and what goes on offline;
                                              the same under LC_ALL and LANGUAGE of another language
  the_unreadable_words_leave_the_message      words the kit does not know (another language from the ssh itself) leave
                                              today's message, byte for byte
  credentials_and_addresses_say_so            permission denied (publickey), repository not found and a path that is not a
                                              repository get their own sentence: not the network; a LOCAL permission denied
                                              (a file of .git) is not called credentials
  the_hint_never_prints_what_it_did_not_parse a table of 50+ remote URLs (the normal ones and hostile ones: newline, escape,
                                              tokens in every position, aliases) x the failure classes: the exact class of
                                              sentence, no token, no control byte, any command is one allow-listed line
  nothing_leaves_the_machine                  every run of this file has the proxies at a closed local port and a stand-in ssh;
                                              a listener as proxy and the stand-in log show no request for github.com

Every case: the same exit code (1) and the same result code (remote-unreachable) as before. Real Git and real `uak` on local
fixtures; no case makes a request beyond this machine (remotes are local paths, 127.0.0.1, .invalid or a stand-in). Standard library only.
Run: python3 kit/.uak/tests/test_network_unreachable.py [--case NAME]."""
import argparse
import concurrent.futures
import json
import os
import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import expect, Runner, resolve_binary  # noqa: E402

FIRST = "GIT_ERROR: Remote unreachable (3 tries). "
OFFLINE = "Editing, committing and testing in your worktree still work"
REFUSED = "ssh: connect to host github.com port 22: Connection refused"


def tools(scratch):
    """A fake ssh (prints what FAKE_SSH_SAYS holds, exits 255) and a sleep that does not wait: the retries are the
    kit's, only their pauses are skipped here."""
    d = Path(scratch) / "stand-ins"
    d.mkdir(parents=True, exist_ok=True)
    (d / "fake-ssh.sh").write_text('[ -z "$FAKE_SSH_LOG" ] || printf \'%s\\n\' "$*" >> "$FAKE_SSH_LOG"\nprintf \'%s\\n\' "$FAKE_SSH_SAYS" >&2\nexit 255\n', encoding="utf-8")
    (d / "sleep").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    os.chmod(d / "sleep", 0o755)
    return d


def guard_env(r, stand, port=None):
    port = port or r.dead_port
    proxy = "http://127.0.0.1:%d" % port
    return {"https_proxy": proxy, "http_proxy": proxy, "ALL_PROXY": proxy, "HTTPS_PROXY": proxy, "HTTP_PROXY": proxy,
            "no_proxy": "", "NO_PROXY": "", "GIT_SSH_COMMAND": "bash '%s'" % (stand / "fake-ssh.sh").as_posix(),
            "FAKE_SSH_SAYS": "ssh: Could not resolve hostname stand-in: Name or service not known",
            "FAKE_SSH_LOG": (stand / "ssh-calls.log").as_posix(), "GIT_SSH_VARIANT": "ssh"}


def probe(r, f, stand, url, says=None, env=None):
    """`uak --json inbox` from the first worktree with origin set to URL: (exit code, result code, stderr)."""
    r.g(f.clones[0], "remote", "set-url", "origin", url)
    e = {"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": "",
         "PATH": str(stand) + os.pathsep + os.environ.get("PATH", ""),
         "UAK_SSH_MUX": "off"}  # a long temp path made macOS refuse the ControlPath socket: not what is tested here
    # The guard: whatever a case does, a request that leaves for the proxy goes to a closed local port, and ssh is a stand-in.
    e.update(guard_env(r, stand))
    if says is not None:
        e["FAKE_SSH_SAYS"] = says
    e.update(env or {})
    res = r.run([r.bash, ".uak/bin/uak", "--json", "inbox"], cwd=f.worktrees[0], env=e, allowed=None, timeout=240)
    try:
        doc = json.loads(res.stdout.strip().splitlines()[-1])
        code, text = doc.get("code"), "\n".join(doc.get("stderr") or [])
    except (ValueError, IndexError, AttributeError):
        code, text = "no JSON: " + res.stdout[-300:], res.stderr
    return res.returncode, code, text


def error_text(err):
    lines = [line for line in err.splitlines() if line.strip()]
    expect(lines and lines[0].startswith(FIRST), "the first words are today's: %r" % err[:400])
    return err


def unchanged(rc, code, err, what):
    expect(rc == 1 and code == "remote-unreachable",
           "%s: exit %s and code %s, as before (1, remote-unreachable): %s" % (what, rc, code, err[:300]))


def an_ssh_port_22_failure_names_https(r):
    f = r.fixture("n271-port22", count=1)
    stand = tools(r.scratch)
    cmd = "git remote set-url origin https://github.com/acme/widgets.git"
    forms = ["git@github.com:acme/widgets.git", "ssh://git@github.com/acme/widgets.git", "ssh://git@github.com:22/acme/widgets",
             "git@GitHub.com:acme/widgets.git/", "ssh://octo:s3cret@github.com/acme/widgets.git"]  # ssh only: git never uses the stand-in for https
    for says in (REFUSED, "ssh: connect to host github.com port 22: Connection timed out",
                 "ssh: connect to host github.com port 22: Operation timed out"):
        for url in forms:
            rc, code, err = probe(r, f, stand, url, says)
            unchanged(rc, code, err, url)
            error_text(err)
            expect(err.splitlines()[0] == FIRST + says, "the first line is today's, whole: %r" % err.splitlines()[0])
            expect(cmd in err, "%s: the https command with owner and repository is missing:\n%s" % (url, err))
            expect("Host github.com\n" in err and "Hostname ssh.github.com\n" in err and "Port 443\n" in err and "User git\n" in err
                   and "ssh -T -p 443 git@ssh.github.com" in err, "%s: the ssh over 443 block is missing:\n%s" % (url, err))
            # The order: ssh over 443 FIRST (nothing else to set up); https second, saying it needs a credential first.
            expect(err.index("ssh -T -p 443") < err.index(cmd), "%s: https comes before ssh over 443:\n%s" % (url, err))
            tail = err[err.index(" 2. "):]
            expect("credential" in tail and "personal access token" in tail and "gh auth login" in tail and "username" in tail
                   and "your GitHub login or token" not in err, "%s: the https option does not say it needs a credential:\n%s" % (url, err))
            expect("docs.github.com/en/authentication/troubleshooting-ssh/using-ssh-over-the-https-port" in err,
                   "the page is not cited")
            expect("s3cret" not in err and "octo" not in err, "a login in the URL was shown:\n" + err)
    # Not GitHub: the sentence about port 22, no GitHub command.
    rc, code, err = probe(r, f, stand, "git@git.example.invalid:team/app.git",
                          "ssh: connect to host git.example.invalid port 22: Connection refused")
    unchanged(rc, code, err, "another host")
    expect("port 22" in err and "ssh.github.com" not in err and "set-url origin https://github" not in err
           and "docs.github.com" not in err, "another host got GitHub's commands:\n" + err)
    # GitHub, but the owner and repository cannot be read: the ssh way only, never a command with a guess.
    rc, code, err = probe(r, f, stand, "ssh://git@github.com/just-one", REFUSED)
    unchanged(rc, code, err, "unreadable path")
    expect("Port 443" in err and "set-url origin https://github.com/" not in err, "a guessed https command:\n" + err)
    # An owner with characters that are not safe to paste gets no https command.
    rc, code, err = probe(r, f, stand, "git@github.com:ac me/wid;gets.git", REFUSED)
    unchanged(rc, code, err, "unsafe path")
    expect("set-url origin https://github.com/" not in err, "an unsafe name in a command:\n" + err)
    # Port 22 is not what failed: no port-22 advice.
    rc, code, err = probe(r, f, stand, "git@github.com:acme/widgets.git",
                          "ssh: connect to host github.com port 2222: Connection refused")
    unchanged(rc, code, err, "port 2222")
    expect("Port 443" not in err and "the network" in err, "port 22 advice for another port:\n" + err)
    # The kit changed no git config of the person.
    cfg = r.g(f.clones[0], "config", "--get-all", "remote.origin.url").stdout.strip()
    expect(cfg == "git@github.com:acme/widgets.git", "the remote address was rewritten: " + cfg)
    return {"forms": len(forms) * 3}


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def real_env(says):
    """For the cases whose remote is on this machine (127.0.0.1 with a closed port) or under .invalid: the real ssh and the
    real https client, with no proxy at all, so the failure is the real one. Nothing is sent beyond this machine."""
    if says != "REAL":
        return {}
    return {"GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=5", "no_proxy": "*", "NO_PROXY": "*",
            "https_proxy": "", "http_proxy": "", "ALL_PROXY": "", "HTTPS_PROXY": "", "HTTP_PROXY": ""}


def the_unreachable_error_says_it_is_the_network(r):
    f = r.fixture("n271-network", count=1)
    stand = tools(r.scratch)
    cases = [("ssh://git@127.0.0.1:%d/acme/widgets.git" % free_port(), "REAL"),
             ("https://nowhere.invalid/acme/widgets.git", "REAL"),
             ("https://127.0.0.1:%d/acme/widgets.git" % free_port(), "REAL"),
             ("git@github.com:acme/widgets.git", "ssh: Could not resolve hostname github.com: Name or service not known"),
             ("git@github.com:acme/widgets.git", "ssh: connect to host github.com port 22: Network is unreachable"),
             ("git@github.com:acme/widgets.git", "ssh: connect to host github.com port 22: No route to host")]
    if shutil.which("ssh") is None:
        cases = cases[1:]
    for url, says in cases:
        rc, code, err = probe(r, f, stand, url, says, real_env(says))
        unchanged(rc, code, err, url)
        error_text(err)
        expect("the network" in err and "not the kit" in err,
               "%s: it does not say it is the network and not the kit:\n%s" % (url, err))
        expect(OFFLINE in err, "%s: what works offline is not said:\n%s" % (url, err))
        expect("Port 443" not in err or "port 22" in err, "port 22 advice without port 22:\n" + err)
    # Another language: the kit asks git for its own words, so the sentence is the same.
    for env in ({"LC_ALL": "es_ES.UTF-8", "LANGUAGE": "es", "LANG": "es_ES.UTF-8"}, {"LC_ALL": "ja_JP.UTF-8", "LANGUAGE": "ja"}):
        rc, code, err = probe(r, f, stand, "https://nowhere.invalid/acme/widgets.git", None, dict(real_env("REAL"), **env))
        unchanged(rc, code, err, "language " + env["LC_ALL"])
        expect("the network" in err, "under %s the sentence is gone:\n%s" % (env["LC_ALL"], err))
    return {"cases": len(cases) + 2}


def the_unreadable_words_leave_the_message(r):
    f = r.fixture("n271-unknown", count=1)
    stand = tools(r.scratch)
    for says in ("ssh: connexion a github.com port 22 : conexion rechazada", "fatal: something nobody knows",
                 "ssh: connect to host x port 22: Weird",
                 "error: cannot open '.git/FETCH_HEAD': Permission denied"):  # LOCAL: not credentials, the remote was not reached
        rc, code, err = probe(r, f, stand, "git@github.com:acme/widgets.git", says)
        unchanged(rc, code, err, says)
        lines = [line for line in err.splitlines() if line.strip()]
        expect(lines == [FIRST + says], "unknown words changed the message: %r" % err)
    return {"cases": 4}


def credentials_and_addresses_say_so(r):
    f = r.fixture("n271-credentials", count=1)
    stand = tools(r.scratch)
    plain = Path(r.scratch) / "not-a-repository"
    plain.mkdir()
    cases = [("git@github.com:acme/widgets.git", "git@github.com: Permission denied (publickey)."),
             ("git@github.com:acme/widgets.git", "ERROR: Repository not found."),
             ("git@github.com:acme/widgets.git", "fatal: Could not read from remote repository.\nPermission denied (publickey)."),
             (plain.as_posix(), None), ((Path(r.scratch) / "missing.git").as_posix(), None)]
    for url, says in cases:
        rc, code, err = probe(r, f, stand, url, says)
        unchanged(rc, code, err, url)
        error_text(err)
        expect("credentials or the address of the remote" in err and "not the network" in err,
               "%s: no sentence of its own:\n%s" % (url, err))
        expect("git remote -v" in err, "%s: the next step is missing:\n%s" % (url, err))
        expect("Port 443" not in err and OFFLINE not in err,
               "%s: the network's advice for a remote that answered:\n%s" % (url, err))
    return {"cases": len(cases)}


TOKEN = "gh" + "p_" + "Zq9X" * 5  # built from pieces: never one literal
NL, ESC = "\n", "\x1b"
CLASSES = {  # name: (what git said, kind)
    "refused22": ("ssh: connect to host github.com port 22: Connection refused", "p22"),
    "timeout22": ("ssh: connect to host github.com port 22: Connection timed out", "p22"),
    "curl-new": ("fatal: unable to access 'https://127.0.0.1:56181/a/w.git/': Failed to connect to 127.0.0.1 port 56181 after 0 ms: Could not connect to server", "net"),
    "curl-old": ("fatal: unable to access 'https://x.invalid/a/w.git/': Failed to connect to x.invalid port 443: Connection refused", "net"),
    "curl-couldnt": ("fatal: unable to access 'https://x.invalid/a/w.git/': Couldn't connect to server", "net"),
    "curl-resolve-old": ("fatal: unable to access 'https://x.invalid/a/w.git/': Couldn't resolve host 'x.invalid'", "net"),
    "curl-timeout": ("fatal: unable to access 'https://x.invalid/a/w.git/': Connection timed out after 300001 milliseconds", "net"),
    "curl-ssl-timeout": ("fatal: unable to access 'https://x.invalid/a/w.git/': SSL connection timeout", "net"),
    "curl-proxy": ("fatal: unable to access 'https://x.invalid/a/w.git/': Could not resolve proxy: p.invalid", "net"),
    "curl-http403": ("fatal: unable to access 'https://x.invalid/a/w.git/': The requested URL returned error: 403", "none"),
    "resolve": ("fatal: unable to access 'x': Could not resolve host: github.com", "net"),
    "publickey": ("git@github.com: Permission denied (publickey).\nfatal: Could not read from remote repository.", "addr"),
    "notfound": ("ERROR: Repository not found.", "addr"),
    "noprompt": ("fatal: could not read Username for 'https://github.com': terminal prompts disabled", "addr"),
    "local-perm": ("error: cannot open '.git/FETCH_HEAD': Permission denied", "none"),
    "unknown": ("fatal: something nobody knows", "none"),
}
# (url, host that may be printed or None, "owner/repo" that may be printed or None). The URL is a list of pieces joined later.
ROWS = [
    ("git@github.com:acme/widgets.git", "github.com", "acme/widgets"),
    ("git@github.com:acme/widgets", "github.com", "acme/widgets"),
    ("git@GitHub.com:Acme/Widgets.git/", "github.com", "Acme/Widgets"),
    ("ssh://git@github.com/acme/widgets.git", "github.com", "acme/widgets"),
    ("ssh://git@github.com:22/acme/widgets", "github.com", "acme/widgets"),
    ("https://github.com/acme/widgets.git", "github.com", "acme/widgets"),
    ("http://github.com/acme/widgets", "github.com", "acme/widgets"),
    ("git://github.com/acme/widgets.git", "github.com", "acme/widgets"),
    ("ssh://git@github.com/acme/my.repo_x-1.git", "github.com", "acme/my.repo_x-1"),
    ("git@gitlab.com:team/app.git", "gitlab.com", "team/app"),
    ("git@git.example.invalid:team/app.git", "git.example.invalid", "team/app"),
    ("git@github.com-work:acme/widgets.git", "github.com-work", "acme/widgets"),
    ("ssh://git@github.com/just-one", "github.com", None),
    ("git@github.com:a/b/c.git", "github.com", None),
    ("git@github.com:acme/..", "github.com", None),
    ("git@github.com:acme/.", "github.com", None),
    ("git@github.com:acme/-x", "github.com", None),
    ("git@github.com:-acme/x", "github.com", None),
    ("git@github.com:acme/", "github.com", None),
    ("git@github.com:/x", "github.com", None),
    ("git@github.com:", "github.com", None),
    ("git@github.com:o/a" + NL + "rm", None, None),
    ("git@github.com:o/a" + NL + "rm.git", None, None),
    ("git@github.com:o/r" + ESC + "[31m.git", None, None),
    ("git@github.com:o/r\t.git", None, None),
    ("git@github.com:o/r\r.git", None, None),
    ("git@github.com:o/r\x7f.git", None, None),
    ("git@github.com:o/r x.git", None, None),
    ("git@github.com:o/r;rm.git", "github.com", None),
    ("git@github.com:o/$(id).git", "github.com", None),
    ("git@github.com:o/`id`.git", "github.com", None),
    ("git@github.com:o/r&&id.git", "github.com", None),
    ("git@github.com:o/r'.git", "github.com", None),
    ("git@github.com:o/\u00e9.git", "github.com", None),
    ("git@github.com:" + "o" * 40 + "/r.git", "github.com", None),
    ("git@github.com:o/" + "r" * 101 + ".git", "github.com", None),
    ("git@" + "h" * 300 + ".com:o/r.git", None, None),
    ("https://" + TOKEN + "@github.com/o/r.git", "github.com", "o/r"),
    ("https://user:" + TOKEN + "@github.com/o/r.git", "github.com", "o/r"),
    ("https://user:p@ss-" + TOKEN + "@github.com/o/r.git", "github.com", "o/r"),
    ("https://user:p@ss@github.com/o/r.git", "github.com", "o/r"),
    ("https://github.com/o/r@" + TOKEN, "github.com", None),
    ("https://github.com/o/r.git?token=" + TOKEN, "github.com", None),
    ("https://github.com/o/r.git#" + TOKEN, "github.com", None),
    ("https://github.com?x=" + TOKEN + "/o/r.git", None, None),
    (TOKEN + "@github.com:o/r.git", "github.com", "o/r"),
    ("user:" + TOKEN + "@github.com:o/r.git", "user", None),
    ("ssh://" + TOKEN + "@github.com:22/o/r", "github.com", "o/r"),
    ("https://github.com:" + TOKEN + "@evil.example/o/r.git", "evil.example", "o/r"),
    ("https://github.com@evil.example/o/r.git", "evil.example", "o/r"),
    ("https://evil.example/@github.com/o/r.git", "evil.example", None),
    ("ssh://git@[::1]/o/r", None, "o/r"),
    ("/srv/git/repo.git", None, None),
    ("C:/work/repo.git", None, None),
    ("../relative/repo.git", None, None),
    ("file:///tmp/" + TOKEN, None, None),
    ("", None, None),
]
URL_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-")


def the_hint_never_prints_what_it_did_not_parse(r):
    """The function alone, over every row x every class of what git said, in one bash: no network at all."""
    rows = [(u, h, p) for u, h, p in ROWS]
    expect(len(rows) >= 40, "the table is too short")
    errs = {}
    for name, (says, _) in CLASSES.items():
        errs[name] = Path(r.scratch) / ("says-" + name + ".txt")
        errs[name].write_text(says + "\n", encoding="utf-8")
    urls = Path(r.scratch) / "table-urls.bin"
    urls.write_bytes(b"".join(u.encode("utf-8") + b"\0" for u, _, _ in rows))
    driver = Path(r.scratch) / "table.sh"
    driver.write_text('. "$1/.uak/bin/lib/net.sh"\nn=0\nwhile IFS= read -r -d "" u; do\n  n=$((n+1))\n  for c in "${@:3}"; do\n'
                      '    printf "@@ROW %s %s@@\\n" "$n" "$c"\n    net_unreachable_hint "$2/says-$c.txt" "$u"\n  done\ndone < "$2/table-urls.bin"\n', encoding="utf-8")
    res = r.run([r.bash, driver.as_posix(), str(r.package), Path(r.scratch).as_posix()] + list(CLASSES), allowed=None, timeout=240)
    out = res.stdout
    expect(res.returncode == 0, "the driver failed: %s" % res.stderr[:300])
    got = {}
    key = None
    for line in out.split("\n"):
        if line.startswith("@@ROW "):
            _, n, c = line.strip("@").split(" ")
            key = (int(n) - 1, c)
            got[key] = []
        elif key is not None:
            got[key].append(line)
    expect(len(got) == len(rows) * len(CLASSES), "rows missing in the output: %d" % len(got))
    cmd_ok = __import__("re").compile(r"^ {7}git remote set-url origin https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+\.git$")
    for (i, c), lines in got.items():
        url, host, path = rows[i]
        text = "\n".join(lines)
        what = "row %d %r x %s" % (i, url[:50], c)
        kind = CLASSES[c][1]
        expect(TOKEN not in text and "Zq9X" not in text, "%s: a token was printed:\n%s" % (what, text))
        bad = [ch for ch in text if ord(ch) < 32 and ch != "\n" or ord(ch) == 127 or ord(ch) > 126]
        expect(not bad, "%s: control or non-ASCII bytes in the output: %r" % (what, bad[:3]))
        for ln in lines:
            if "set-url origin https://github.com/" in ln:
                expect(cmd_ok.match(ln), "%s: a command that is not one allow-listed line: %r" % (what, ln))
        if kind == "none":
            expect(text.strip() == "", "%s: words that are not the network's or credentials' got a hint:\n%s" % (what, text))
            continue
        shown = ""
        if host:
            shown = " (%s%s)" % (host, ", " + path if path else "")
        if kind == "addr":
            expect("credentials or the address of the remote%s, not the network" % shown in text, "%s: the credentials sentence:\n%s" % (what, text))
            continue
        expect("This is the network, not the kit: this machine cannot reach the remote%s, and this command" % shown in text,
               "%s: the network sentence (wanted address %r):\n%s" % (what, shown, text))
        if kind == "net":
            expect("Port 22" not in text, "%s: port 22 advice without port 22" % what)
            continue
        expect("Port 22 (ssh) is closed" in text, "%s: no port 22 sentence" % what)
        if host == "github.com":
            expect("ssh -T -p 443 git@ssh.github.com" in text and "Port 443" in text, "%s: the 443 block is missing:\n%s" % (what, text))
            if path:
                want = "git remote set-url origin https://github.com/%s.git" % path
                expect(want in text and text.index("ssh -T -p 443") < text.index(want), "%s: https option missing or first:\n%s" % (what, text))
                expect("credential" in text and "gh auth login" in text, "%s: https does not say it needs a credential" % what)
            else:
                expect("set-url" not in text, "%s: a command with no validated owner and repository:\n%s" % (what, text))
        else:
            expect("ssh.github.com" not in text and "set-url" not in text and "Ask whoever" not in text,
                   "%s: GitHub's advice for a host that is not github.com:\n%s" % (what, text))
    return {"rows": len(rows), "classes": len(CLASSES)}


def nothing_leaves_the_machine(r):
    """A listener as the proxy and the stand-in ssh: a run of this file's kind of case makes no request for github.com."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    listener.settimeout(0.2)
    seen = []
    stop = []

    def accept():
        while not stop:
            try:
                conn, _ = listener.accept()
                seen.append(conn.recv(200))
                conn.close()
            except (socket.timeout, OSError):
                pass

    import threading
    t = threading.Thread(target=accept, daemon=True)
    t.start()
    try:
        f = r.fixture("n271-offline", count=1)
        stand = tools(r.scratch)
        log = stand / "ssh-calls.log"
        log.write_text("", encoding="utf-8")
        for url in ("git@github.com:acme/widgets.git", "ssh://git@github.com/acme/widgets.git", "git@github.com-work:acme/w.git"):
            rc, code, err = probe(r, f, stand, url, REFUSED, guard_env(r, stand, listener.getsockname()[1]))
            unchanged(rc, code, err, url)
        time.sleep(0.5)
    finally:
        stop.append(1)
        t.join(2)
        listener.close()
    expect(not seen, "a request reached the listener (the proxy): %r" % seen[:2])
    calls = log.read_text(encoding="utf-8")
    expect("github.com" in calls and calls.count("\n") >= 3, "the stand-in ssh was not the one asked:\n" + calls)
    return {"requests": 0}


TESTS = [an_ssh_port_22_failure_names_https, the_unreachable_error_says_it_is_the_network,
         the_unreadable_words_leave_the_message, credentials_and_addresses_say_so,
         the_hint_never_prints_what_it_did_not_parse, nothing_leaves_the_machine]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    tmp = tempfile.mkdtemp(prefix="uak-network-unreachable-")
    try:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        r.dead_port = free_port()  # nothing listens: every proxy setting of this file points here

        def one(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:3000]

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, tests))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("NETWORK_UNREACHABLE_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
