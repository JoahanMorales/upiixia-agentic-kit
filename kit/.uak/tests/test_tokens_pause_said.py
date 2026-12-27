#!/usr/bin/env python3
"""UAK-301: a person's failed `tokens --publish` says the hooks wait, and the black box holds back an address with a
password.

(1) After UAK-262 a failure to reach the remote pauses the hooks' quiet publish (a stamp in the git directory), and a
person who ran `tokens --publish` was not told. Now one line names the time the pause ends and how to try at once. The
line is a claim, so the test reads the pause it names and checks it against the pause the code applies (a stamp just
inside it holds the hooks back, one just past it does not), runs the command it prints, and checks that no other
failure prints it. The remote's error text in those lines is cleaned (lib/untrusted.sh) and loses its password.
(2) The black box (bin/bb) held back a database address with a password for postgres and mongodb only. Now any
`scheme://user:password@host` is held back, with the guard's shape of an address (UAK-283): a user with no colon, slash
or @, a colon, a password of one or more characters with no @ or slash, then @. An address with no password, a plain URL
and a path with @ pass. Unlike the guard, bb holds a placeholder password too (postgres:postgres@): the postgres and
mongodb rules always did, and nothing held before may pass now.
(3) A differential against main's SECRET_RE: what was held back still is, byte for byte the same output elsewhere.
No key-shaped literal in this file: each is built from its parts. Real git, local paths, no network."""
import argparse
import calendar
import os
import re
import string
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_tokens_coverage import machine_tokens, pending_text, remove_tree, spend, tokens, with_claims

DAY = 24 * 3600   # the pause the help text of tokens documents
ARGS = None
ALNUM = string.ascii_letters + string.digits
# main's SECRET_RE (c10644b9d), the "before" of the differential; --before PACKAGE reads it from that package's bb.
BEFORE_RE = ("sk" "-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|"
             "xox[abprs]-|PRIVATE" " KEY|postgres(ql)?://[^ ]*:[^ ]*@|mongodb(\\+srv)?://[^ ]*:[^ ]*@|"
             "[Pp]assword[=:] *[^ ]{6,}|\\$argon2|\\$2[aby]\\$")


def mixed(n, seed):
    """A real-looking secret of n letters and digits, made at run time (never a literal in this file)."""
    return "".join(ALNUM[(seed * 7 + i * 13 + (i * i) % 5) % 62] for i in range(n))


PW = "Tz" + mixed(12, 3) + "7q"


# ---------------------------------------------------------------- (1) tokens

def common_dir(r, f):
    return Path(r.g(f.clones[0], "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())


def point_origin(r, f, url):
    r.g(f.clones[0], "remote", "set-url", "origin", str(url))


PAUSE_LINE = re.compile(r"TOKENS: the hooks' automatic publish waits until (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) UTC "
                        r"\((\d+) h after this failure\); to try at once: (.+) \(a success ends the wait\)")


def pause_lines(text):
    return [line for line in text.splitlines() if "automatic publish" in line or "waits until" in line]


def stamp_value(stamp):
    return int(stamp.read_text(encoding="utf-8").strip())


def tidy(out, what, prefix="TOKENS:"):
    """Every line on stderr is the kit's own (`prefix`): a tool's own warning (CI's gawk says `awk: cmd. line:12:
    warning: regexp escape sequence ...` for `\\;` in a regular expression, which mawk reads in silence) would show
    to a person above the message. The same on every path this test runs."""
    stray = [l for l in out.stderr.splitlines() if not l.startswith(prefix)]
    expect(stray == [], "%s: a line on stderr that is not the kit's own: %r" % (what, stray))
    return out


def jose(r):
    d = r.scratch / "José Pérez"
    d.mkdir(parents=True, exist_ok=True)
    return d.as_posix()


def a_failed_publish_says_the_pause(r):
    f = with_claims(r, "tk-pause")
    cfg = spend(r, f, "tk-pause", 800000, 100000)
    common = common_dir(r, f)
    stamp = common / "uak-tokens.unreachable"
    tmpdir = jose(r)

    def run(*args, **extra):
        # The black box is off but where it is read below: a failure to reach makes bb try its own push to the same
        # absent remote (1+2+3+4 s of back-off, 10 s a run), and nothing but the address loop looks at the box.
        extra.setdefault("UAK_BLACKBOX", "off")
        return tidy(tokens(r, f, cfg, *args, TMPDIR=tmpdir, **extra), "tokens " + " ".join(args))

    # A person's publish that cannot reach the remote: the reason, then ONE line with the end of the pause.
    point_origin(r, f, f.base / "does-not-exist.git")
    out = run("--publish")
    expect(out.returncode == 0, "a failed publish does not fail the caller: %r" % (out.stdout + out.stderr))
    expect(stamp.is_file(), "the failure to reach leaves the stamp")
    errs = out.stderr.splitlines()
    expect(len(errs) == 2 and errs[0].startswith("TOKENS: could not publish: could not reach the remote origin: "),
           "the reason first, then one line: %r" % out.stderr)
    m = PAUSE_LINE.fullmatch(errs[1])
    expect(m is not None, "the pause line says until when and how to try at once: %r" % errs[1])
    expect(pause_lines(out.stdout) == [], "the pause is said once, on stderr: %r" % out.stdout)
    until = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
    named = until - stamp_value(stamp)
    expect(named == int(m.group(2)) * 3600, "the hours and the time it names agree: %r" % errs[1])
    expect(named == DAY, "the hooks wait a day (24 h, as tokens --help says): %d s named" % named)
    # The pause it names is the pause the code applies: inside it the hooks do not try, past it they do.
    point_origin(r, f, f.remote)
    stamp.write_text("%d\n" % (int(time.time()) - named + 120), encoding="utf-8")
    quiet = run("--publish", "--quiet")
    expect(quiet.returncode == 0 and quiet.stdout + quiet.stderr == "", "the hooks print nothing: %r" % (quiet.stdout + quiet.stderr))
    expect(machine_tokens(r, f) is None, "2 min before the time it names the hooks still wait")
    stamp.write_text("%d\n" % (int(time.time()) - named - 120), encoding="utf-8")
    run("--publish", "--quiet")
    expect(machine_tokens(r, f) is not None and not stamp.exists(), "2 min after the time it names the hooks publish")

    # The command it names works as printed: while the remote is still away it tries at once (a person is never held
    # back), says so again with a fresh pause, and once the remote is back it publishes and ends the wait.
    point_origin(r, f, f.base / "does-not-exist.git")
    out = run("--publish")
    m = PAUSE_LINE.fullmatch(out.stderr.splitlines()[-1])
    expect(m is not None, "said again: %r" % out.stderr)
    command = m.group(3)
    expect(command == "bash .uak/bin/tokens --publish", "the command a person types: %r" % command)
    stamp.write_text("%d\n" % (int(time.time()) - 600), encoding="utf-8")   # a failure 10 min ago
    tried = tidy(r.run([r.bash, "-c", command], cwd=f.clones[0], env=dict(UAK_REMOTE="origin", CLAUDE_CONFIG_DIR=str(cfg),
                  CODEX_HOME=str(Path(cfg) / "nocodex"), UAK_BLACKBOX="off", TMPDIR=tmpdir), allowed=None), "the printed command, remote away")
    expect("could not reach the remote" in tried.stderr and len(pause_lines(tried.stderr)) == 1,
           "inside the pause the printed command tries at once: %r" % (tried.stdout + tried.stderr))
    expect(abs(stamp_value(stamp) - time.time()) < 120, "and the pause starts again from this failure")
    point_origin(r, f, f.remote)
    done = tidy(r.run([r.bash, "-c", command], cwd=f.clones[0], env=dict(UAK_REMOTE="origin", CLAUDE_CONFIG_DIR=str(cfg),
                 CODEX_HOME=str(Path(cfg) / "nocodex"), UAK_BLACKBOX="off", TMPDIR=tmpdir), allowed=None), "the printed command, remote back")
    expect(done.returncode == 0 and "TOKENS: published to claims-box:tokens/" in done.stdout, "the printed command publishes: %r" % (done.stdout + done.stderr))
    expect(not stamp.exists(), "a success ends the wait, as the line says")
    expect(pause_lines(done.stdout + done.stderr) == [], "a publish that worked names no pause")

    # The hooks' own failure sets the pause and prints nothing (nobody to tell).
    point_origin(r, f, f.base / "does-not-exist.git")
    quiet = run("--publish", "--quiet")
    expect(quiet.stdout + quiet.stderr == "" and stamp.is_file(), "a quiet failure is silent: %r" % (quiet.stdout + quiet.stderr))
    stamp.unlink()

    # The paths that set no pause name none: no remote, a push the remote refuses, and a stamp that cannot be written.
    nothing = run("--publish", UAK_REMOTE="nosuch")
    expect(nothing.stderr == "TOKENS: could not publish: no remote nosuch\n" and not stamp.exists(),
           "no remote: the reason alone, no pause: %r" % nothing.stderr)
    point_origin(r, f, f.remote)
    hook = f.remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'denied by the test remote' >&2\nexit 1\n")
    os.chmod(hook, 0o755)
    spend(r, f, "tk-pause", 900000, 200000)   # new totals, so there is something to push
    refused = run("--publish")
    hook.unlink()
    expect(len(refused.stderr.splitlines()) == 1 and "push to claims-box failed" in refused.stderr and "denied by the test remote" in refused.stderr,
           "a refused push: one line, no pause: %r" % refused.stderr)
    expect(not stamp.exists(), "a refused push sets no pause")
    point_origin(r, f, f.base / "does-not-exist.git")
    stamp.mkdir()   # the stamp cannot be written: the hooks are not paused, so nothing says they are
    unwritten = run("--publish")
    expect(len(unwritten.stderr.splitlines()) == 1 and "could not reach the remote" in unwritten.stderr,
           "no stamp written, no pause named: %r" % unwritten.stderr)
    stamp.rmdir()

    # The remote's own text is cleaned (a control byte or a hidden character is `?`) and an address loses its password,
    # on screen and in the black box. A stand-in remote helper prints the address it was given.
    helpers = r.scratch / "pause-helper-bin"
    helpers.mkdir(exist_ok=True)
    helper = helpers / "git-remote-uakt"
    helper.write_bytes(b"#!/bin/sh\nprintf 'fatal: cannot read %s \\033[31mred\\342\\200\\256 end\\n' \"$2\" >&2\nexit 1\n")
    os.chmod(helper, 0o755)
    for address in ("https" + "://deploy:" + PW + "@git.example.com/team/repo.git",
                    "https" + "://deploy:" + PW[:6] + "@" + PW[6:] + "@git.example.com/x.git",
                    "https" + "://deploy:" + PW[:6] + "/" + PW[6:] + "@git.example.com/x.git"):
        point_origin(r, f, "uakt::" + address)
        before = len(pending_text(common))
        path = str(helpers) + os.pathsep + os.environ.get("PATH", "")
        said = run("--publish", PATH=path, UAK_BLACKBOX="")
        text = said.stdout + said.stderr
        expect("cannot read https://<credentials>@" in text, "the helper's text is shown, its address without the password: %r" % text)
        expect(PW[:6] not in text and PW[6:] not in text, "no piece of the password on screen: %r" % text)
        expect("?[31mred? end" in text, "a control byte and a bidi character are `?`: %r" % text)
        expect(not re.search(r"[\x00-\x09\x0b-\x1f\x7f]|\u202e", text), "no raw control byte: %r" % text)
        box = pending_text(common)   # a flush folds equal lines into one (xN): read the whole box
        expect(len(box) > before and "cannot read https://<credentials>@" in box and PW[:6] not in box and PW[6:] not in box,
               "the black box has the line, without the password: %r" % box[-600:])
        expect(len(pause_lines(said.stderr)) == 1, "the pause is said for this failure too: %r" % said.stderr)
        stamp.unlink()
    return "pause named = pause applied (%d s), printed command run, 4 paths without a pause, remote text cleaned" % named


# ---------------------------------------------------------------- (2) and (3) the black box

# Reads bb's own SECRET_RE and clean() (BEFORE_RE in place of the first when given) and judges each NUL-ended row:
# its cleaned text, or nothing when it is held back, NUL-ended. One bash for the whole table.
DRIVER = r'''
BB=$1 ROWS=$2
LC_ALL=C; export LC_ALL   # as bb sets it (in a UTF-8 locale GNU grep reads [^[:space:]] slowly, as the square)
eval "$(sed -n '/^SECRET_RE=/p' "$BB")"
[ -z "${BEFORE_RE:-}" ] || SECRET_RE=$BEFORE_RE
eval "$(awk '/^clean\(\) *\{/ { p = 1 } p { print } p && /^}$/ { exit }' "$BB")"
top=/nonexistent-top
if [ -n "${MATCH_ONLY:-}" ]; then   # the secret check alone, as clean runs it: H held, P passes
  while IFS= read -r -d '' row; do if printf '%s' "$row" | grep -Eq -- "$SECRET_RE"; then printf 'H\0'; else printf 'P\0'; fi; done < "$ROWS"
  exit 0
fi
while IFS= read -r -d '' row; do printf '%s\0' "$(clean "$row")"; done < "$ROWS"
'''


def judge(r, rows, before=False, bb=None, label="t", match_only=False):
    """{row: cleaned text, '' when held back} for the bb of the package under test (or main's regex)."""
    driver = r.scratch / "bb-judge.sh"
    driver.write_text(DRIVER, encoding="utf-8")
    data = r.scratch / ("bb-rows-%s.bin" % label)
    data.write_bytes(b"".join(row.encode("utf-8") + b"\0" for row in rows))
    bb = bb or (r.package / ".uak" / "bin" / "bb")
    extra = {"BEFORE_RE": before_re() if before else "", "HOME": "/nonexistent-home", "MATCH_ONLY": "1" if match_only else ""}
    out = r.run([r.bash, driver.as_posix(), Path(bb).as_posix(), data.as_posix()], env=extra, timeout=600)
    expect(out.stderr == "", "the judge's grep and awk say nothing on stderr: %r" % out.stderr)
    got = out.stdout.encode("utf-8", "surrogateescape").split(b"\0") if isinstance(out.stdout, str) else out.stdout.split(b"\0")
    got = [g.decode("utf-8", "replace") for g in got[:-1]]
    expect(len(got) == len(rows), "one verdict per row: %d rows, %d verdicts" % (len(rows), len(got)))
    return dict(zip(rows, got))


def before_re():
    if ARGS and ARGS.before:
        text = (ARGS.before / ".uak" / "bin" / "bb").read_text(encoding="utf-8")
        line = [l for l in text.splitlines() if l.startswith("SECRET_RE=")][0]
        return line[len("SECRET_RE='"):-1]
    return BEFORE_RE


SCHEMES = ["postgres", "postgresql", "mysql", "mariadb", "mongodb", "mongodb+srv", "redis", "rediss", "amqp", "amqps",
           "https", "http", "ftp", "sftp", "ssh", "git+https", "git+ssh", "smtp", "ldap", "sqlserver"]


def address_rows():
    """(text, held) for every row the address rule decides."""
    s = "://"
    gh = "gh" + "p_" + mixed(36, 11)
    held = [(scheme + s + "app:" + PW + "@db.example.com:5432/app", True) for scheme in SCHEMES]
    held += [
        ("HTTPS" + s + "Deploy:" + PW + "@GIT.EXAMPLE.COM/x", True),                      # capitals
        ("redis" + s + ":" + PW + "@cache:6379/0", True),                                # no user
        ("postgres" + s + "postgres:postgres@localhost:5432/app", True),                 # a placeholder: held (bb, not the guard)
        ("https" + s + "user:pass@example.com", True),
        ("amqp" + s + "guest:guest@rabbit:5672", True),
        ("mysql" + s + "root:root@127.0.0.1:3306/shop", True),
        ("https" + s + "u:p%40ss%3A%2F" + PW + "@host.example/x", True),                 # percent-encoded @ : /
        ("https" + s + "u:" + PW[:5] + "@" + PW[5:] + "@host.example/x", True),          # a raw @ in the password
        ("https" + s + "u:" + PW[:5] + ":" + PW[5:] + "@host.example/x", True),          # a raw : in the password
        ("https" + s + "u:" + PW + "@[2001:db8::1]:8443/x", True),                       # IPv6 host
        ("https" + s + "u:" + PW + "@host.example:8443", True),                          # a port
        ("clone https" + s + "x-access-token:" + PW + "@github.com/o/r.git now", True),
        ("https" + s + gh + "@github.com/o/r.git", True),                                # a token as the user: gh rule
        ("ana.lopez@example.org wrote https" + s + "u:" + PW + "@host.example", True),    # an e-mail beside it
        ("first line\nthen https" + s + "u:" + PW + "@host.example", True),             # on a later line
        ('DATABASE_URL="mongodb+srv' + s + "u:" + PW + '@c0.example.net/app"', True),
        ("x" * 3000 + " https" + s + "u:" + PW + "@h", True),                            # late in a long text
    ]
    passes = [
        ("https" + s + "user@host.example/x", False),                                    # a user, no password
        ("https" + s + "user:@host.example/x", False),                                   # an empty password
        ("https" + s + "host.example/a@b", False),                                       # @ in the path
        ("https" + s + "host.example:8443/a@b", False),                                  # a port, then @ in the path
        ("https" + s + "[2001:db8::1]:8443/a@b", False),                                 # IPv6, @ in the path
        ("https" + s + "u:" + PW[:5] + "/" + PW[5:] + "@host.example/x", False),         # a raw / ends the authority
        ("open http" + s + "localhost:3000/@vite/client", False),
        ("ssh" + s + "git@github.com:22/team/repo.git", False),
        ("git@github.com:owner/repo", False),
        ("git clone git@github.com:owner/repo.git", False),
        ("mail ana.lopez@example.org about https" + s + "example.com/x", False),         # an e-mail next to a URL
        ("https" + s + "example.com/path?x=1", False),
        ("redis" + s + "localhost:6379/0", False),
        ("postgres" + s + "app@db.example.com/app", False),
        ("docs at https" + s + "user@example.com/x and https" + s + "example.com:8443/a@b", False),
        ("https" + s + "deploy: " + PW + "@host", False),                                # a space: not one address
    ]
    return held + passes


def run_bb(r, repo, *args, tmpdir):
    out = r.run([r.bash, (r.package / ".uak" / "bin" / "bb").as_posix(), *args], cwd=repo,
                env={"UAK_BLACKBOX": "", "TMPDIR": tmpdir, "UAK_REMOTE": "origin"}, allowed=None)
    expect(not re.search(r"(?m)^(g?awk|mawk|grep|sed):|warning", out.stderr), "bb %s: a tool's own message on stderr: %r" % (args[0], out.stderr))
    return out


def long_rows(n):
    s = "://"
    return [("plain", "x" * n), ("no @ after the password", "https" + s + "u:" + "p" * n),
            ("many starts", ("a" + s + "b:c" * 3)[: n] * max(1, n // 12)),
            ("old rule's worst", "postgres" + s + ":" * n),
            ("held at the end", "y" * n + " https" + s + "u:" + PW + "@h")]


def any_address_with_a_password_is_held_back(r):
    rows = address_rows()
    got = judge(r, [t for t, _ in rows], label="addr")
    wrong = [(t[:120], want, got[t][:80]) for t, want in rows if (got[t] == "") != want]
    expect(not wrong, "verdicts that differ from the table (text, held?, output): %r" % wrong)
    expect(all(PW[:5] not in got[t] and PW[5:] not in got[t] for t, want in rows if want), "a held row shows nothing")

    # Each field of a line is judged alone, as for every kind: the text held drops the line, a held --fix or --cmd
    # becomes "-". An address cut in two by the fields is no address in either. Real bb, in a scratch repository.
    repo = r.scratch / "bb-fields"
    r.g(r.scratch, "init", "-q", repo.as_posix())
    tmpdir = jose(r)
    pending = repo / ".git" / "uak-blackbox.pending"
    address = "https" + "://deploy:" + PW + "@git.example.com/x.git"
    out = run_bb(r, repo, "add", "friction", "push failed for", address, tmpdir=tmpdir)
    expect(out.returncode == 2 and "dropped:" in out.stderr and not pending.exists(), "the text holds it: dropped: %r" % (out.stdout + out.stderr))
    out = run_bb(r, repo, "add", "friction", "push failed", "--fix", "use " + address, "--cmd", "git push " + address, tmpdir=tmpdir)
    line = pending.read_text(encoding="utf-8").splitlines()[-1]
    expect(out.returncode == 0 and line.endswith(" | - | push failed | fix: -") and PW not in line, "--fix and --cmd held: %r" % line)
    out = run_bb(r, repo, "add", "friction", "push to https" + "://deploy:", "--fix", PW + "@git.example.com", tmpdir=tmpdir)
    line = pending.read_text(encoding="utf-8").splitlines()[-1]
    expect(out.returncode == 0 and "push to https://deploy:" in line, "split over two fields: each judged alone: %r" % line)
    count = len(pending.read_text(encoding="utf-8").splitlines())
    run_bb(r, repo, "auto", "1", "tokens", "remote said " + address, tmpdir=tmpdir)
    expect(len(pending.read_text(encoding="utf-8").splitlines()) == count, "bb auto drops it too")

    # Long lines: the secret check (grep -E over SECRET_RE, the step this task changes) reads them in one pass, before
    # and after; the black box runs inside hooks. A held line ends clean() at that check, so it is timed whole too.
    # (clean()'s later awk, not changed here, grows with the square of a line that passes: see the task's note.)
    times = []
    for n in (100 * 1024, 1024 * 1024):
        for name, text in long_rows(n):
            for before in (True, False):
                started = time.monotonic()
                verdict = judge(r, [text], before=before, label="long", match_only=True)[text]
                spent = time.monotonic() - started
                times.append("%s %s %dKB %.2fs" % ("main" if before else "now", name, n // 1024, spent))
                want = name == "held at the end" and not before   # main never held an https address
                expect((verdict == "H") == want, "%s at %d KB (%s): %r" % (name, n // 1024, "main" if before else "now", verdict))
                expect(spent < 15, "%s at %d KB took %.1f s" % (name, n // 1024, spent))
        text = long_rows(n)[-1][1]
        started = time.monotonic()
        expect(judge(r, [text], label="long")[text] == "", "held at the end of %d KB, by clean()" % (n // 1024))
        times.append("clean() held %dKB %.2fs" % (n // 1024, time.monotonic() - started))
    print("TIMES " + "; ".join(times))
    return "%d rows, fields, long lines (%s)" % (len(rows), "; ".join(t for t in times if t.startswith("now") and "1024KB" in t))


def existing_rows():
    """Rows main's SECRET_RE holds back, each kind in several places (at least 30)."""
    keys = ["sk" + "-" + mixed(24, 21), "sk" + "-proj-" + mixed(30, 22), "gh" + "p_" + mixed(36, 23), "gh" + "s_" + mixed(36, 24),
            "github" + "_pat_" + mixed(40, 25), "AK" + "IA" + mixed(16, 26).upper(), "AI" + "za" + mixed(35, 27),
            "xo" + "xb-" + mixed(20, 28), "-----BEGIN RSA PRIVATE" + " KEY-----",
            "postgres" + "://app:" + PW + "@db/app", "postgresql" + "://u:@db/app", "postgres" + "://host/a:b@c",
            "mongodb" + "://u:" + PW + "@m/app", "mongodb+srv" + "://u:x@c.example.net", "Pass" + "word=" + mixed(10, 29),
            "pass" + "word: " + mixed(8, 30), "$" + "argon2id$v=19$m=65536", "$" + "2b$12$" + mixed(20, 31)]
    places = [("", ""), ("export X=", " # set"), ("failed: '", "'\nnext line")]
    return [a + k + b for k in keys for a, b in places]


def plain_rows():
    """Rows main's SECRET_RE lets through: their cleaned text must stay byte for byte the same."""
    s = "://"
    return ["uak claim failed: task UAK-12 is taken", "push failed: remote rejected (pre-receive hook)",
            "see https" + s + "example.com/docs/a@b", "ssh" + s + "git@github.com/team/repo.git",
            "git@github.com:owner/repo.git refused", "mail ana.lopez@example.org now",
            "commit 3f2a9c1d8e7b6a5f4c3d2e1f0a9b8c7d6e5f4a3b failed", "a|b|c pipes and\ttabs\rand CR",
            "/tmp/build-123/out.log is missing", "/private/var/folders/x/y missing", "redis" + s + "localhost:6379/0",
            "postgres" + s + "app@db.example.com/app", "https" + s + "user@host.example/x", "password is short: abc",
            "Password= tiny", "sk" + "-short", "gh" + "p_short", "AKIA lower", "xox" + "-nope", "mongodb" + s + "host/db",
            "  spaced   out  text  ", "ünïcödé text — dash", "x" * 400, "https" + s + "host.example:8443/a@b",
            "http" + s + "localhost:3000/@vite/client", "open https" + s + "u:@host/x", "a line\nwith two lines",
            "tokens publish failed: could not reach the remote origin: fatal: '/x/does-not-exist.git' does not appear",
            "https" + s + "[2001:db8::1]:8443/a@b", "git clone https" + s + "github.com/o/r.git"]


def what_was_held_back_still_is(r):
    held, plain = existing_rows(), plain_rows()
    new = [t for t, want in address_rows() if want]
    rows = held + plain + new
    before = judge(r, rows, before=True, label="before")
    after = judge(r, rows, label="after")
    was_held = [t for t in held if before[t] == ""]
    expect(len(was_held) == len(held) >= 30, "main holds back every existing row (%d of %d)" % (len(was_held), len(held)))
    expect(all(after[t] == "" for t in held), "still held: %r" % [t[:60] for t in held if after[t] != ""])
    expect(all(before[t] != "" for t in plain), "the plain rows pass on main: %r" % [t for t in plain if before[t] == ""])
    changed = [(t[:60], before[t][:60], after[t][:60]) for t in plain if before[t] != after[t]]
    expect(not changed, "a plain row is cleaned byte for byte as on main: %r" % changed)
    newly = [t for t in new if before[t] != ""]
    expect(newly and all(after[t] == "" for t in new), "the new rows are held back now")
    return "%d held still held, %d plain byte-identical, %d newly held (%d were already held by main)" % (
        len(held), len(plain), len(newly), len(new) - len(newly))


TESTS = [a_failed_publish_says_the_pause, any_address_with_a_password_is_held_back, what_was_held_back_still_is]


def main():
    global ARGS
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--before", type=Path, help="a package (kit/) whose bb is the before of the differential")
    parser.add_argument("--case", action="append")
    ARGS = parser.parse_args()
    base = Path(tempfile.gettempdir()) / "José Pérez"
    base.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="uak-tokens-pause-", dir=str(base))
    results = []
    try:
        runner = Runner(ARGS.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not ARGS.case or t.__name__ in ARGS.case]:
            started = time.monotonic()
            try:
                note = test(runner)
                results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:3000]))
    finally:
        remove_tree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("TOKENS_PAUSE_SAID_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
