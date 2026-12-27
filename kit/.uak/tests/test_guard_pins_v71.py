#!/usr/bin/env python3
"""UAK-417: pin seven guard decisions on the builtin and awk paths. Commands are data, never run."""
import argparse
import re
import subprocess
import tempfile
from pathlib import Path

from test_guard_ai_trailer import AI
from test_guard_assign_forms import HUMAN, answer as assignment
from test_guard_command_words import BLOCK, GIT, HARD, RESET, answer, guard, repo
from test_hack import Failure, Runner, expect, resolve_binary


def check(r, d, cap, cmd, want):
    result = guard(r, d, cmd, env={"UAK_TEST_SHORT": cap})
    got = assignment(*result) if want == "ask:human" else answer(*result)
    expect(got == want, "%r: expected %s, got %s (%s)" % (cmd[:80], want, got, str(result)[:400]))


def the_escaped_dollar_is_text(r, d, cap):
    cmd = 'git commit -m "a $(%s %s %s) b"' % (GIT, RESET, HARD)
    check(r, d, cap, cmd.replace("$", r"\$"), "allow")
    check(r, d, cap, cmd, "block:reset")


# As in test_guard_command_words, intercept only shell_words' awk. A file counts calls across subshells.
# Return success and some output but no final marker, first on the raw command, then only on its segments.
TRUNCATE = r'''awk() {
  case "$*" in *"function sw_level("*)
    printf . >> calls
    if [ "$(<calls)" = "$STOP_AT" ]; then printf 'incomplete\n'; return 0; fi;;
  esac
  command awk "$@"
}; export -f awk; '''


def shell_words_fails_closed_at_the_end_marker(r, d, cap):
    cmd = r"git st\atus " + "x" * 1100  # past SHORT even on Linux: only the awk emits an end marker
    check(r, d, cap, cmd, "allow")
    for stop in (".", ".."):
        calls = d / "calls"
        calls.write_bytes(b"")
        rc, _, err = guard(r, d, cmd, env={"UAK_TEST_SHORT": cap, "STOP_AT": stop}, prefix=TRUNCATE)
        expect(calls.read_bytes() == stop.encode() and rc == BLOCK and "could not read the words" in err,
               "truncated call %d: saw %r, rc %d: %s" % (len(stop), calls.read_bytes(), rc, err[:300]))


def a_control_character_is_a_blank(r, d, cap):
    # BEL is a control but not whitespace. Only the reader's conversion makes this a word boundary.
    check(r, d, cap, GIT + " " + RESET + r"$'\x07'" + HARD, "block:reset")


def probe(r, d, cap, pattern, script):
    """Run a piece of the real reader whose intermediate result is hidden by the outer hook."""
    bindir = r.package / ".uak" / "bin"
    parts = re.findall(pattern, (bindir / "guard").read_text(encoding="utf-8"), re.M | re.S)
    expect(len(parts) == 1, "expected one reader matching %r, found %d" % (pattern, len(parts)))
    body = "set -u\nexport LC_ALL=C\nhere=$1 SHORT=$UAK_TEST_SHORT NL=$'\\n'\n" + script.replace("@reader@", parts[0])
    # Git Bash failed to parse the nested shell and awk quotes in a -c argument on Windows
    # (run 51878799515). Keep the source out of argv and write LF even on CRLF checkouts.
    probe_file = d / "probe.sh"
    probe_file.write_bytes(body.encode("utf-8"))
    return r.run([r.bash, probe_file.as_posix(), bindir.as_posix()], cwd=d, env={"UAK_TEST_SHORT": cap}, allowed=None)


def a_command_over_two_mib_is_refused(r, d, cap):
    # UAK-485's earlier, smaller input bound can mask this decision. Exercise the actual commit selector alone.
    # Build the string in bash (well past argv limits) and observe whether the selector calls the expensive reader.
    result = probe(r, d, cap, r'^      CT= ctl=\n.*?^      \[ -z "\$ctl" \] \|\| block [^\n]+\n', r'''
fits() { :; }  # UAK-485's clock is independent of the byte limit
block() { printf '%s\n' "$*" >&2; exit 2; }
commit_text() { printf 'read %s\n' "${#1}"; }
for size in 2097152 2097153; do
  printf -v cmd '%-*s' "$size" 'git commit -m note'
  set -- "$cmd"
@reader@
done
''')
    expect(result.returncode == BLOCK and result.stderr.startswith("this command is too long") and
           "over 2 MiB" in result.stderr and result.stdout == "read 2097152\n",
           "at the limit and one over: rc %d, %r, %r" % (result.returncode, result.stdout[:80], result.stderr[:250]))


def a_trailing_newline_is_trimmed(r, d, cap):
    # Print SW directly: a shell command substitution would silently trim it for us.
    result = probe(r, d, cap, r'^shell_words\(\) \{.*?^\}\n', r'''
@reader@
shell_words "git 'status'" 1 || exit 1
printf '%s' "$SW"
''')
    expect(result.returncode == 0 and result.stdout == "git status\ngit status",
           "words: %r, %r" % (result.stdout, result.stderr[:300]))
    (d / "msg").write_bytes((AI + "\n").encode())
    rc, _, err = guard(r, d, "git commit -F msg", env={"UAK_TEST_SHORT": cap})
    expect(rc == BLOCK and AI + "\nRemove the line" in err, "file diagnostic: %r" % err[:450])


def a_path_over_4096_bytes_is_refused(r, d, cap):
    # The reader discards the path, not the whole command. A simulated prior write tests the exact boundary
    # without asking any filesystem to accept a 4096-byte name.
    for size in (4096, 4097):
        name = "m" * size
        cmd = "cat > %s <<'EOF'\n%s\nEOF\ngit commit -F %s" % (name, AI, name)
        rc, out, err = guard(r, d, cmd, env={"UAK_TEST_SHORT": cap})
        ok = (rc == BLOCK and AI in err) if size == 4096 else answer(rc, out, err) == "allow"
        expect(ok, "%d-byte path: rc %d, %r, %r" % (size, rc, out[:100], err[-300:]))


def a_pipe_into_bash_with_a_human_name_is_asked(r, d, cap):
    text = "cat <<'EOF'%s\ngit commit -m 'docs: mention %s=1'\nEOF"
    check(r, d, cap, text % (" | bash", HUMAN), "ask:human")
    check(r, d, cap, text % ("", HUMAN), "allow")


TESTS = [the_escaped_dollar_is_text, shell_words_fails_closed_at_the_end_marker, a_control_character_is_a_blank,
         a_command_over_two_mib_is_refused, a_trailing_newline_is_trimmed, a_path_over_4096_bytes_is_refused,
         a_pipe_into_bash_with_a_human_name_is_asked]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-guard-pins-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for n, test in enumerate(TESTS):
            if args.case and args.case != test.__name__:
                continue
            d = repo(r, "t417-%d" % n)
            r.env["CLAUDE_PROJECT_DIR"] = d.as_posix()
            for cap in ("1024", "0"):  # bash 3.2 defaults to 0, so select the Linux short path explicitly
                try:
                    test(r, d, cap)
                    print("PASS %s (SHORT=%s)" % (test.__name__, cap), flush=True)
                except (Failure, OSError, subprocess.TimeoutExpired) as exc:
                    print("FAIL %s (SHORT=%s): %s" % (test.__name__, cap, str(exc)[:800]), flush=True)
                    failed += 1
    print("GUARD_PINS_V71_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
