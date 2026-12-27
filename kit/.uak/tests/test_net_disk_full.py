#!/usr/bin/env python3
"""UAK-466: a fetch that dies on a full disk says the disk is full, never that it is the network."""
import argparse
import os
import tempfile
from pathlib import Path

from test_hack import Runner, resolve_binary

FULL = "the disk is full, not the network: free space in "
WHERE = " (worktrees of integrated tasks: the read digest lists them)"
NO_SPACE = "fatal: write error: No space left on device"


def expect(condition, detail):
    if not condition:
        raise AssertionError(detail)


def real(r, folder):
    """The folder as the shell writes it (pwd -P): /c/... in Git Bash, the resolved path on macOS."""
    return r.run([r.bash, "-c", 'cd "$1" && pwd -P', "real", folder.as_posix()], cwd=r.scratch).stdout.strip()


def folder_of(r, name):
    path = r.scratch / name
    path.mkdir(parents=True)
    return path


def hint(r, error, tx, cwd, url="https://example.test/org/app.git"):
    """The hint alone, fed the file git's words are kept in (TXROOT/git-error in the kit)."""
    path = tx / "git-error"
    path.write_bytes(error.encode("utf-8"))
    return r.run([r.bash, "-c", 'set -eu; . "$1"; net_unreachable_hint "$2" "$3"', "hint",
                  (r.package / ".uak/bin/lib/net.sh").as_posix(), path.as_posix(), url], cwd=cwd).stdout


def a_full_disk_is_not_the_network(r):
    repo = folder_of(r, "full/José's repo")
    r.g(repo, "init", "-q")
    r.g(repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "--allow-empty", "-m", "one")
    r.g(repo, "worktree", "add", "-q", "../task")
    temp = folder_of(r, "full/temp dir")
    tx = folder_of(r, "full/temp dir/hack.a1B2c3")
    # The transaction's own folder is gone when the person reads this: the folder it was made in is the one named.
    want = FULL + real(r, temp) + " and " + real(r, repo) + WHERE + "\n"
    for cwd in (repo, repo.parent / "task"):
        for error in (NO_SPACE + "\n",
                      "error: file write error: No space left on device\nfatal: unable to write sha1 file\n",
                      NO_SPACE + "\nfatal: fetch-pack: invalid index-pack output\n",
                      # The full disk cuts the connection too: the cause is the disk.
                      NO_SPACE + "\nConnection closed by 192.0.2.10 port 22\n",
                      "fatal: unable to access 'https://example.test/': Connection timed out\n" + NO_SPACE + "\n"):
            got = hint(r, error, tx, cwd)
            expect(got == want, "from %s, git said %r:\nwanted %r\ngot    %r" % (cwd.name, error, want, got))
    expect(sorted(p.name for p in tx.iterdir()) == ["git-error"], "files left: %r" % list(tx.iterdir()))


def the_folder_is_named_only_when_known(r):
    tx = folder_of(r, "plain/scratch")
    env_root = tx.parent
    # No repository here: only the temp folder is named, and a folder not made by the kit is named itself.
    got = hint(r, NO_SPACE + "\n", tx, env_root)
    expect(got == FULL + real(r, tx) + WHERE + "\n", got)


def a_folder_with_a_control_character_is_not_printed(r):
    if os.name == "nt":
        print("SKIP a_folder_with_a_control_character_is_not_printed: Windows allows no such name")
        return
    repo = folder_of(r, "cntrl/re\033[31mpo")
    r.g(repo, "init", "-q")
    temp = folder_of(r, "cntrl/ok")
    got = hint(r, NO_SPACE + "\n", temp, repo)
    expect(got == FULL + real(r, temp) + WHERE + "\n", repr(got))
    got = hint(r, NO_SPACE + "\n", folder_of(r, "cntrl/te\nmp"), repo)
    expect(got == FULL.replace(" in ", "") + WHERE + "\n", repr(got))


def the_servers_full_disk_is_not_this_one(r):
    tx = folder_of(r, "server/hack.a1B2c3")
    for error in ("remote: fatal: write error: No space left on device\nfatal: early EOF\n",
                  "fatal: remote error: No space left on device\n"):
        got = hint(r, error, tx, r.scratch)
        expect("the disk is full" not in got, "%r was taken for this machine's disk: %r" % (error, got))


def the_other_causes_keep_their_words(r):
    tx = folder_of(r, "other/hack.a1B2c3")
    for error, start in (("fatal: Could not resolve host: example.test\n", "This is the network"),
                         ("fatal: Authentication failed\n", "The problem is your credentials"),
                         ("fatal: something else\n", ""), ("", "")):
        got = hint(r, error, tx, r.scratch)
        expect("disk" not in got and got.startswith(start) and bool(got) == bool(start), "%r: %r" % (error, got))
    expect(sorted(p.name for p in tx.iterdir()) == ["git-error"], "files left: %r" % list(tx.iterdir()))


def a_disk_too_full_for_gits_words_is_seen(r):
    """Not one byte free: git's words do not fit in their file, and it is empty. /dev/full stands for that disk."""
    if not os.path.exists("/dev/full"):
        print("SKIP a_disk_too_full_for_gits_words_is_seen: no /dev/full on this system")
        return
    temp = folder_of(r, "empty")
    tx = folder_of(r, "empty/hack.a1B2c3")
    os.symlink("/dev/full", str(tx / "git-error.probe"))
    got = hint(r, "", tx, r.scratch)
    expect(got == FULL + real(r, temp) + WHERE + "\n", got)
    expect(sorted(p.name for p in tx.iterdir()) == ["git-error"], "files left: %r" % list(tx.iterdir()))


def the_whole_message_names_the_disk(r):
    # The real retry loop of fresh_state with a git that only speaks; nothing is fetched.
    script = r'''
. "$1/net.sh"
. "$1/tx.sh"
TXROOT=$PWD/hack.a1B2c3 ATTEMPT=1 USER_NAME=test USER_EMAIL=test@example.test
CMD=inbox BASE=main REMOTE=origin REMOTE_URL=https://example.test/org/app.git
mkdir "$TXROOT"
sleep() { :; }
gitfail() { printf '%s\n' "$1"; exit 3; }
git() { case " $* " in *" fetch "*) echo "fatal: write error: No space left on device" >&2; return 128;; *" rev-parse "*) return 128;; esac; }
fresh_state
'''
    temp = folder_of(r, "loop")
    out = r.run([r.bash, "-c", script, "probe", (r.package / ".uak/bin/lib").as_posix()], cwd=temp, allowed=(3,)).stdout
    expect(out == "Remote unreachable (3 tries). " + NO_SPACE + "\n" + FULL + real(r, temp) + WHERE + "\n", out)


CASES = (a_full_disk_is_not_the_network,
         the_folder_is_named_only_when_known,
         a_folder_with_a_control_character_is_not_printed,
         the_servers_full_disk_is_not_this_one,
         the_other_causes_keep_their_words,
         a_disk_too_full_for_gits_words_is_seen,
         the_whole_message_names_the_disk)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[case.__name__ for case in CASES])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-net-disk-full-") as tmp:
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
    print("NET_DISK_FULL_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
