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
  credentials_and_addresses_say_so            permission denied, repository not found and a path that is not a repository
                                              get their own sentence: not the network, with the remote's address

Every case: the same exit code (1) and the same result code (remote-unreachable) as before. Real Git and real `uak` on local
fixtures, no real network. Standard library only.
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
    (d / "fake-ssh.sh").write_text('printf \'%s\\n\' "$FAKE_SSH_SAYS" >&2\nexit 255\n', encoding="utf-8")
    (d / "sleep").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    os.chmod(d / "sleep", 0o755)
    return d


def probe(r, f, stand, url, says=None, env=None):
    """`uak --json inbox` from the first worktree with origin set to URL: (exit code, result code, stderr)."""
    r.g(f.clones[0], "remote", "set-url", "origin", url)
    e = {"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": "",
         "PATH": str(stand) + os.pathsep + os.environ.get("PATH", ""),
         "UAK_SSH_MUX": "off"}  # a long temp path made macOS refuse the ControlPath socket: not what is tested here
    if says is not None:
        e.update({"GIT_SSH_COMMAND": "bash '%s'" % (stand / "fake-ssh.sh").as_posix(), "FAKE_SSH_SAYS": says, "GIT_SSH_VARIANT": "ssh"})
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
             "git@GitHub.com:acme/widgets.git/", "ssh://octo:s3cret@github.com/acme/widgets.git"]
    for says in (REFUSED, "ssh: connect to host github.com port 22: Connection timed out",
                 "ssh: connect to host github.com port 22: Operation timed out"):
        for url in forms:
            rc, code, err = probe(r, f, stand, url, says)
            unchanged(rc, code, err, url)
            error_text(err)
            expect(err.splitlines()[0] == FIRST + says, "the first line is today's, whole: %r" % err.splitlines()[0])
            expect(cmd in err, "%s: the https command with owner and repository is missing:\n%s" % (url, err))
            expect("Hostname ssh.github.com" in err and "Port 443" in err and "User git" in err
                   and "ssh -T -p 443 git@ssh.github.com" in err, "%s: the ssh over 443 block is missing:\n%s" % (url, err))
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
    # An https address with a token: the function alone (a real https remote would reach the real network).
    errfile = Path(r.scratch) / "git-says.txt"
    errfile.write_text("fatal: unable to access 'x': Could not resolve host: github.com\n", encoding="utf-8")
    out = r.run([r.bash, "-c", '. "$1/.uak/bin/lib/net.sh" && net_unreachable_hint "$2" "$3"', "x", str(r.package), errfile.as_posix(),
                 "https://octo:s3cret@github.com/acme/widgets.git"]).stdout
    expect("the network" in out and "s3cret" not in out and "octo" not in out, "a token in an https address was shown:\n" + out)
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


def the_unreachable_error_says_it_is_the_network(r):
    f = r.fixture("n271-network", count=1)
    stand = tools(r.scratch)
    cases = [("ssh://git@127.0.0.1:%d/acme/widgets.git" % free_port(), None),
             ("https://nowhere.invalid/acme/widgets.git", None),
             ("git@github.com:acme/widgets.git", "ssh: Could not resolve hostname github.com: Name or service not known"),
             ("git@github.com:acme/widgets.git", "ssh: connect to host github.com port 22: Network is unreachable"),
             ("git@github.com:acme/widgets.git", "ssh: connect to host github.com port 22: No route to host")]
    if shutil.which("ssh") is None:
        cases = cases[1:]
    for url, says in cases:
        rc, code, err = probe(r, f, stand, url, says)
        unchanged(rc, code, err, url)
        error_text(err)
        expect("the network" in err and "not the kit" in err,
               "%s: it does not say it is the network and not the kit:\n%s" % (url, err))
        expect(OFFLINE in err, "%s: what works offline is not said:\n%s" % (url, err))
        expect("Port 443" not in err or "port 22" in err, "port 22 advice without port 22:\n" + err)
    # Another language: the kit asks git for its own words, so the sentence is the same.
    for env in ({"LC_ALL": "es_ES.UTF-8", "LANGUAGE": "es", "LANG": "es_ES.UTF-8"}, {"LC_ALL": "ja_JP.UTF-8", "LANGUAGE": "ja"}):
        rc, code, err = probe(r, f, stand, "https://nowhere.invalid/acme/widgets.git", None, env)
        unchanged(rc, code, err, "language " + env["LC_ALL"])
        expect("the network" in err, "under %s the sentence is gone:\n%s" % (env["LC_ALL"], err))
    return {"cases": len(cases) + 2}


def the_unreadable_words_leave_the_message(r):
    f = r.fixture("n271-unknown", count=1)
    stand = tools(r.scratch)
    for says in ("ssh: connexion a github.com port 22 : conexion rechazada", "fatal: something nobody knows",
                 "ssh: connect to host x port 22: Weird"):
        rc, code, err = probe(r, f, stand, "git@github.com:acme/widgets.git", says)
        unchanged(rc, code, err, says)
        lines = [line for line in err.splitlines() if line.strip()]
        expect(lines == [FIRST + says], "unknown words changed the message: %r" % err)
    return {"cases": 3}


def credentials_and_addresses_say_so(r):
    f = r.fixture("n271-credentials", count=1)
    stand = tools(r.scratch)
    plain = Path(r.scratch) / "not-a-repository"
    plain.mkdir()
    cases = [("git@github.com:acme/widgets.git", "git@github.com: Permission denied (publickey)."),
             ("git@github.com:acme/widgets.git", "ERROR: Repository not found."),
             ("https://github.com/acme/widgets.git", "remote: Repository not found."),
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


TESTS = [an_ssh_port_22_failure_names_https, the_unreachable_error_says_it_is_the_network,
         the_unreadable_words_leave_the_message, credentials_and_addresses_say_so]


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
