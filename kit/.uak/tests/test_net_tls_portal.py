#!/usr/bin/env python3
"""UAK-392: explain intercepted TLS and interrupted SSH without guessing from a translated error."""
import argparse
import tempfile
from pathlib import Path

from test_hack import Runner, resolve_binary


def expect(condition, detail):
    if not condition:
        raise AssertionError(detail)


def hint(r, error):
    path = r.scratch / "git-error"
    path.write_text(error + "\n", encoding="utf-8")
    return r.run([r.bash, "-c", '. "$1"; net_unreachable_hint "$2" "$3"', "hint",
                  (r.package / ".uak/bin/lib/net.sh").as_posix(), path.as_posix(),
                  "https://example.test/org/app.git"], cwd=r.scratch).stdout


def check_advice(text):
    for term in ("This is the network", "intercept", "captive portal", "proxy", "web page", "another network"):
        expect(term in text, "missing %r in %r" % (term, text))


def tls_interception_is_the_network(r):
    for error in ("fatal: unable to access 'https://example.test': SSL certificate problem: self-signed certificate",
                  "fatal: unable to access 'https://example.test': server certificate verification failed. CAfile: none"):
        check_advice(hint(r, error))
    old = hint(r, "fatal: Could not resolve host: example.test")
    expect("This is the network" in old and "portal" not in old, old)
    auth = hint(r, "fatal: Authentication failed")
    expect("credentials or the address" in auth and "portal" not in auth, auth)


def a_cut_ssh_handshake_is_the_network(r):
    for error in ("kex_exchange_identification: read: Connection reset by peer",
                  "Connection closed by 192.0.2.10 port 22",
                  "Connection closed by 2001:db8::1 port 22"):
        check_advice(hint(r, error))
    expect(not hint(r, "Connection closed by 192.0.2.10 port 2222"), "another port is not port 22")


def git_in_another_language_is_read(r):
    # Exercise the actual retry loop. The stand-in speaks Spanish by default and English under LC_ALL=C.
    # All Git commands are simulated, including the initial calls that normally set up the scratch repository.
    script = r'''
. "$1/net.sh"
. "$1/tx.sh"
TXROOT=$PWD ATTEMPT=1 USER_NAME=test USER_EMAIL=test@example.test
CMD=inbox BASE=main REMOTE=origin REMOTE_URL=https://example.test/org/app.git
unset LC_ALL
LANGUAGE=es
sleep() { :; }
gitfail() { printf '%s\n' "$1"; exit 3; }
git() {
  case " $* " in
    *" fetch "*)
      if [ "$LC_ALL" = C ]; then
        echo "fatal: SSL certificate problem: self-signed certificate" >&2
      else
        echo "fatal: problema con el certificado SSL" >&2
      fi
      return 128;;
  esac
}
git fetch 2>&1
fresh_state
'''
    proc = r.run([r.bash, "-c", script, "probe", (r.package / ".uak/bin/lib").as_posix()],
                 cwd=r.scratch, allowed=(3,))
    lines = proc.stdout.splitlines()
    expect(lines[0] == "fatal: problema con el certificado SSL", lines)
    expect(lines[1].startswith("Remote unreachable (3 tries). fatal: SSL certificate problem:"), lines)
    check_advice(proc.stdout)


CASES = (tls_interception_is_the_network,
         a_cut_ssh_handshake_is_the_network,
         git_in_another_language_is_read)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[case.__name__ for case in CASES])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-net-tls-portal-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for case in CASES:
            if args.case and case.__name__ != args.case:
                continue
            try:
                case(runner)
                print("PASS", case.__name__)
            except Exception as exc:
                failed += 1
                print("FAIL %s (%s: %s)" % (case.__name__, type(exc).__name__, str(exc)[:1600]))
    print("NET_TLS_PORTAL_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
