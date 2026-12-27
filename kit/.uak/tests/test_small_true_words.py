#!/usr/bin/env python3
"""Small texts that said something untrue, and two places that let something through (follow-ups of UAK-330, 434, 443, 457, 471).

  the_black_box_is_on_claims_box        the installer's closing text and the row of `tokens` in docs/CLI.md name the branch that
                                        bb and tokens push to, and the row does not say that a path is published
  doctor_names_a_way_that_exists        a missing external skill: the text names no `uak start --update` (there is none), and what
                                        it says, done, brings the skill; `uak skill remove` says which names stay in its record
  help_names_every_option_of_adopt      `install.sh --help` and the usage of lib/adopt.sh have every option its parser takes, read from
                                        the arms of its `case`; the two that change nothing are in neither, each with its reason
  a_failed_awk_opens_no_base            pre-commit on the base: with an awk that fails (exit 2, or 1 as BusyBox's), is killed or
                                        says nothing, the commit is refused; the kit's own files still commit with a good one
  a_missing_command_names_no_folder     a green Verify whose missing command is a path of this machine: the published reason has
                                        `~/…`, never the home folder, and "?" for an escape byte or a hidden character
  an_adoption_obeys_no_blackbox_and_solo   `--adopt` with the two options ends as a plain install with them: PROJECT.md, what is said, and
                                        nothing on claims-box after `bb add` and `bb flush` (without them it arrives); --update too.
                                        Each option alone changes its own value and leaves the other's

Real Git, local remotes only. Run: python3 kit/.uak/tests/test_small_true_words.py [--case NAME]."""
import argparse
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import test_review_merge as rm
from test_direct_main import commit_in, with_hook
from test_external_skills import NAME, install, remote, repo, row
from test_hack import Runner, expect, resolve_binary
from test_tokens_coverage import remove_tree
from test_v43 import push_main

WINDOWS = os.name == "nt"
DOCTOR = ("external skills: %s missing (offline or no git at install); landings use landing-story alone. To fetch it, run the kit's "
          "installer again with --update and the same options this project was installed with" % NAME)


def said(out):
    return out.stdout + out.stderr


def the_black_box_is_on_claims_box(r):
    script = (r.package.parent / "install.sh").read_text(encoding="utf-8")
    block = script.split("# uak-region:begin blackbox-text\n", 1)[1].split("# uak-region:end blackbox-text", 1)[0]
    text = " ".join(r.run([r.bash, "-c", "box_is_off() { return 1; }; blackbox=on\n" + block + '\nprintf "%s" "$bb_text"'], cwd=r.scratch).stdout.split())
    expect("are pushed to this repository's claims-box branch, in commits with your Git name and email" in text, "the installer: " + text)
    rows = [l for l in (r.package / ".uak/docs/CLI.md").read_text(encoding="utf-8").splitlines() if l.startswith("| `tokens [")]
    expect(len(rows) == 1 and "to `claims-box:tokens/<machine>.md`" in rows[0], "the row of tokens names the branch: %s" % rows)
    expect("`claims:" not in rows[0] and "absolute path" not in rows[0], "and nothing of before: %s" % rows)
    return "installer and CLI.md"


def doctor_names_a_way_that_exists(r):
    url, commit, tree = remote(r, "words")
    d = repo(r, "words")
    install(r, d, row(url, commit, tree), extra_env={"UAK_EXTERNAL_SKILLS": "off"})
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "kit")
    out = said(r.run([r.bash, ".uak/bin/doctor"], cwd=d, allowed=None))
    line = [l for l in out.splitlines() if "external skills:" in l]
    expect(len(line) == 1 and line[0].endswith(DOCTOR), "doctor: %s" % line)
    expect("start --update" not in out, "no command that does not exist: %s" % line)
    install(r, d, row(url, commit, tree), args=("--mode", "sprint", "--update", "--no-check"))
    expect((d / ".claude/skills" / NAME / "SKILL.md").is_file(), "done as it says, the skill is there")
    # In the same project: a skill that `uak skill add` does not bring back, kept in Git.
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "kit, updated")
    out = said(r.run([r.bash, ".uak/bin/uak", "skill", "remove", "uak-plan"], cwd=d, env={"UAK_AGENT": "", "UAK_KIT_HOME": str(r.package.parent)}))
    expect("If Git stops at .uak/skills-removed (it changed since), leave only the names that stay out." in out, "skill remove: " + out)
    return "fetched by what it says; skill remove"


# Taken by the parser and named in no help, as each changes nothing in an adoption. They are taken because the command of a plain
# update (`install.sh --update --mode marathon --terminal TARGET`) also reaches an adopted project.
UNNAMED = {"--mode": "marathon is the only mode adoption installs, with or without it; any other value is refused",
           "--terminal": "it answers the question at the end of a plain install, which an adoption does not ask"}


def arms_of(parser):
    """{option: what its arm does} of the text between `case "$1" in` and its `esac`. An arm goes from one `;;` to the next, a `case`
    inside it apart, wherever its lines begin; what cannot be read as an arm fails."""
    arms, depth, start = {}, 0, 0
    for mark in re.finditer(r"\bcase\s+\S+\s+in\b|\besac\b|;;", parser):
        depth += {"case": 1, "esac": -1}.get(mark.group()[:4], 0)
        if depth or mark.group() != ";;":
            continue
        arm, start = parser[start:mark.end()], mark.end()
        head = re.match(r"(?:\s*#[^\n]*\n)*\s*\(?([^()]*)\)\s*(.*)", arm, re.S)
        names = [n.strip(" \t\"'") for n in head.group(1).split("|")] if head else []
        expect(names and all(re.fullmatch(r"--?[a-z][a-z-]*|--|-\*|\*", n) for n in names), "an arm of the parser that this test cannot read: %r" % arm)
        arms.update({n: head.group(2) for n in names if re.match("--[a-z]", n)})
    expect(depth == 0 and not re.sub(r"(?m)^\s*#.*$", "", parser[start:]).strip(), "the end of the parser cannot be read: %r" % parser[start:])
    return arms


def help_names_every_option_of_adopt(r):
    text = r.run([r.bash, str(r.package.parent / "install.sh"), "--help"], cwd=r.scratch).stdout
    source = (r.package / ".uak/bin/lib/adopt.sh").read_text(encoding="utf-8")
    usage = re.search(r"(?m)^USAGE='(.*)'$", source).group(1)
    loop = source.split("\nad_opts=()\n", 1)[1].split("\n  esac\ndone\n", 1)[0].split('\n  case "$1" in\n')
    expect(len(loop) == 2, "one `case` of the loop is the parser: %d" % (len(loop) - 1))
    parser = loop[1]
    arms = arms_of(parser)
    expect({"--pilot", "--stack", "--solo", "--terminal"} <= set(arms) and len(arms) > 14, "the arms of the parser: %s" % sorted(arms))
    line = [l for l in text.splitlines() if "install.sh --adopt" in l]
    expect(len(line) == 1, "one line of the help is the adoption's: %s" % line)
    for where, shown in (("the help", line[0]), ("USAGE", usage)):
        named = set(re.findall(r"--[a-z-]+", shown))
        expect(named == set(arms) - set(UNNAMED) - {"--help"}, "%s: not named %s; named and not taken, or doing nothing: %s" % (
            where, sorted(set(arms) - set(UNNAMED) - {"--help"} - named), sorted(named - set(arms) | named & set(UNNAMED))))
    # The reasons above, held.
    expect(arms["--terminal"] == "shift;;", "--terminal does nothing: " + arms["--terminal"])
    out = r.run([r.bash, str(r.package.parent / "install.sh"), "--adopt", "--mode", "sprint", str(r.scratch)], cwd=r.scratch, allowed=(2,))
    expect("adoption installs marathon" in said(out), "--mode sprint is refused: " + said(out))
    expect(re.search(r"(?m)^ +marathon\) ;;$", parser), "--mode marathon changes nothing")
    return "%d options" % len(named)


def a_failed_awk_opens_no_base(r):
    f = with_hook(r, "stw-awk", count=1)
    clone, shim, real = f.clones[0], f.base / "bin", shutil.which("awk")
    shim.mkdir()
    # The stand-in goes first on PATH inside the hook's bash (BASH_ENV): on Windows git puts its own usr/bin, with its awk,
    # before the PATH it is given.
    first = f.base / "first.bash"
    first.write_text('PATH="$(cd "%s" && pwd):$PATH"\n' % shim.as_posix(), encoding="utf-8", newline="\n")
    head = r.g(clone, "rev-parse", "HEAD").stdout
    for name, end in (("2", "exit 2"), ("1", "exit 1"), ("killed", "kill -9 $$"), ("silent", "exit 0")):
        # Only the program that reads the staged files fails; every other awk of the hook is the real one.
        (shim / "awk").write_text('#!/bin/sh\ncase "$*" in *pull_request_template*) cat > /dev/null; %s;; esac\nexec "%s" "$@"\n' % (end, Path(real).as_posix()),
                                  encoding="utf-8", newline="\n")
        (shim / "awk").chmod(0o755)
        out = commit_in(r, clone, "notes.txt", name + "\n", env={"UAK_DIRECT_MAIN": "", "BASH_ENV": first.as_posix()})
        expect(out.returncode != 0 and "main takes work through tasks" in said(out), "awk %s: refused: rc %d %s" % (name, out.returncode, said(out)[-400:]))
        expect("awk did not say whether" in said(out), "awk %s: it says why: %s" % (name, said(out)[-400:]))
        expect(r.g(clone, "rev-parse", "HEAD").stdout == head, "no commit was made")
    out = commit_in(r, clone, "notes.txt", "product\n", env={"UAK_DIRECT_MAIN": ""})
    expect(out.returncode != 0 and "awk did not say" not in said(out), "a good awk: refused for the file alone: " + said(out)[-400:])
    r.g(clone, "reset", "-q", "HEAD", "--", "notes.txt")
    out = commit_in(r, clone, ".uak/PROJECT.md", (clone / ".uak/PROJECT.md").read_text(encoding="utf-8") + "\n", env={"UAK_DIRECT_MAIN": ""})
    expect(out.returncode == 0, "a good awk: the kit's own file commits: " + said(out)[-400:])
    return "four failures"


def a_missing_command_names_no_folder(r):
    f = rm.fixture(r, "stw-missing", count=1)
    home = f.base / "home" / "qzxwanda"
    home.mkdir(parents=True)
    tasks = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    was = 'test "$(cat src/value-1.txt)" = ready-HACK-001'
    expect(tasks.count(was) == 1, "the fixture's Verify")
    # What bash writes for a name with a slash is another sentence, so the line comes from a tool of the project. An escape byte
    # and a zero-width space (U+200B) are in the name: the reason is shown on a terminal and published.
    push_main(f, {".uak/TASKS.md": tasks.replace(was, r"""printf 'bash: line 1: %s/bin/uak\033fixture\342\200\213tool: command not found\n' "$HOME" """.strip())}, "A Verify with a tool")
    r.g(f.worktrees[0], "merge", "-q", "--no-edit", "origin/main")
    tip = rm.ready(f, 0, "HACK-001")
    rm.judge(f)
    rm.approve(f, "HACK-001", tip)
    out = r.run([r.bash, ".uak/bin/uak", "merge", "HACK-001"], cwd=f.worktrees[0], allowed=None, env={
        "UAK_AGENT": "agent-1", "UAK_NOW": "1000030", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1"})
    queue = r.g(f.remote, "show", "claims:queue/HACK-001.md").stdout
    reason = re.search(r"(?m)^Reason: (.*)$", queue).group(1)
    want = "Verify passed while NAME was missing on this machine: a negated check (! NAME …) passes for any code. Install NAME, ".replace(
        "NAME", "~/bin/uak?fixture?tool")
    expect(reason.startswith(want), "the reason: %r %s" % (reason, said(out)[-600:]))
    for path in ("queue/HACK-001.md", "inbox/log.md"):
        text = r.g(f.remote, "show", "claims:" + path).stdout
        expect("qzxwanda" not in text, "%s names the home folder" % path)
        expect("\033" not in text and "\u200b" not in text, "%s holds an escape byte or a hidden character" % path)
    return "~/bin/…"


SOLO = "  + .uak/PROJECT.md: Review-Mode: claims (--solo: agents review each other on claims; GitHub never lets you approve your own PR)"
STILL = "--no-blackbox could not change .uak/PROJECT.md, so the black box is still on."
ISON = "Black box: on (what it publishes: .uak/docs/BLACKBOX.md). Turn off: commit 'Blackbox: off' in .uak/PROJECT.md."


def an_adoption_obeys_no_blackbox_and_solo(r):
    def project(name):
        d, bare = r.scratch / name / "proyecto año", r.scratch / name / "remote.git"
        d.mkdir(parents=True)
        r.g(r.scratch, "init", "-q", "--bare", bare)
        r.g(d, "init", "-q", "-b", "main")
        for key, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false")):
            r.g(d, "config", key, value)
        (d / "README.md").write_text("# team\n", encoding="utf-8")
        r.g(d, "add", "-A")
        r.g(d, "commit", "-q", "-m", "first")
        r.g(d, "remote", "add", "origin", bare.as_posix())
        r.g(d, "push", "-q", "origin", "main")
        return d, bare

    def installer(d, *args, env=None, code=0):
        return said(r.run([r.bash, str(r.package.parent / "install.sh"), "--adopt", "--harness", "claude", "--no-mcp", "--no-check", *args, str(d)],
                          cwd=r.scratch, env=dict({"UAK_EXTERNAL_SKILLS": "off", "UAK_BLACKBOX": ""}, **(env or {})), allowed=(code,))).replace("\r\n", "\n").splitlines()

    def box(d, bare):
        """The folders of claims-box on the remote after a refused command, a note and a flush."""
        env = {"UAK_AGENT": "probe-1", "UAK_BLACKBOX": "", "UAK_REMOTE": "origin"}
        r.run([r.bash, ".uak/bin/uak", "status", "--task", "NOPE-1"], cwd=d, env=env, allowed=None)
        r.run([r.bash, ".uak/bin/uak", "bb", "add", "friction", "a note of the fixture"], cwd=d, env=env)
        r.run([r.bash, ".uak/bin/uak", "bb", "flush"], cwd=d, env=env)
        out = r.g(bare, "ls-tree", "--name-only", "claims-box", allowed=(0, 128))
        return set(out.stdout.split()) & {"blackbox", "metrics"}

    shims = r.scratch / "adopt-shims"
    shims.mkdir()

    def shim(name, words):
        """A stand-in first on PATH: NAME fails when its arguments hold WORDS, and is the real one otherwise."""
        (shims / name).write_text('#!/bin/sh\ncase "$*" in *"%s"*) exit 128;; esac\nexec "%s" "$@"\n' % (words, shutil.which(name)), encoding="utf-8")
        (shims / name).chmod(0o755)
        return {"PATH": str(shims) + os.pathsep + r.env.get("PATH", os.environ["PATH"])}

    def boxed(text):
        return text.replace(b"\nBlackbox: on\n", b"\nBlackbox: off\n")

    def soloed(text):
        return text.replace(b"\nReview-Mode: gh\n", b"\nReview-Mode: claims\n")

    on, bare = project("adopt-on")
    out = installer(on)
    settings = (on / ".uak/PROJECT.md").read_bytes()
    expect(b"\nBlackbox: on\n" in settings and b"\nReview-Mode: gh\n" in settings, "without the options: the template's two lines")
    expect(not [l for l in out if "lack box" in l or "--solo" in l], "without the options nothing is said of them: %s" % out)
    expect(box(on, bare) == {"blackbox", "metrics"}, "without the options both folders arrive: %s" % box(on, bare))

    # Each option alone.
    for option, change, tells, other in (("--no-blackbox", boxed, "Black box: off.", "--solo"), ("--solo", soloed, SOLO, "lack box")):
        d, bare = project("adopt" + option)
        out = installer(d, option)
        expect((d / ".uak/PROJECT.md").read_bytes() == change(settings) != settings, "%s alone changes its own line of PROJECT.md and no other" % option)
        expect(out.count(tells) == 1 and not [l for l in out if other in l], "%s alone is said, and nothing of the other: %s" % (option, out))
        got, want = box(d, bare), set() if option == "--no-blackbox" else {"blackbox", "metrics"}
        expect(got == want, "%s alone: on claims-box: %s" % (option, got))
        expect(".uak/PROJECT.md" in (d / ".uak/installed-files.txt").read_text(encoding="utf-8").splitlines(), "PROJECT.md is in the record")

    if WINDOWS:
        return "adoption, each option alone (both at once and --update on Linux and macOS only: file modes and stand-ins on PATH are POSIX here)"

    # Both at once. A value that cannot be written stops the adoption, which says so and leaves no PROJECT.md without it; the same
    # command then finishes it.
    off, bare = project("adopt-off")
    for option, line in (("--no-blackbox", "Blackbox: on"), ("--solo", "Review-Mode: gh")):
        out = installer(off, "--no-blackbox", "--solo", env=shim("sed", "s/^" + line), code=1)
        expect([l for l in out if l.startswith("adopt: stopped: %s could not be written to .uak/PROJECT.md. Nothing of the team's was changed;" % option)],
               "%s, not written: %s" % (option, out))
        expect(not (off / ".uak/PROJECT.md").exists(), "%s, not written: no PROJECT.md without it" % option)
    (shims / "sed").unlink()
    out = installer(off, "--no-blackbox", "--solo")
    expect((off / ".uak/PROJECT.md").read_bytes() == boxed(soloed(settings)), "the two lines of PROJECT.md are the options', and no other changes")
    expect(out.count("Black box: off.") == 1 and out.count(SOLO) == 1 and STILL not in out, "both are said: %s" % out)

    # --adopt --update, on a PROJECT.md the team wrote its own way: only the two values change.
    team = b"# ours\n" + settings.replace(b"\nBlackbox: on\n", b"\n- **Blackbox:** `on`\n") + b"own line\n"

    def update(text, *args, mode=0o600, **how):
        (on / ".uak/PROJECT.md").chmod(0o600)
        (on / ".uak/PROJECT.md").write_bytes(text)
        (on / ".uak/PROJECT.md").chmod(mode)
        r.g(on, "add", "-A")
        r.g(on, "commit", "-q", "--allow-empty", "-m", "kit", "--no-verify")
        return installer(on, "--update", *args, **how), (on / ".uak/PROJECT.md").read_bytes()

    out, now = update(team, "--no-blackbox", "--solo")
    expect(now == team.replace(b"`on`", b"`off`").replace(b"\nReview-Mode: gh\n", b"\nReview-Mode: claims\n"), "update: the two values: %r" % now)
    expect((on / ".uak/PROJECT.md").stat().st_mode & 0o777 == 0o600, "update: its mode is kept")
    expect(out.count("Black box: off.") == 1 and out.count(SOLO) == 1, "update: both are said: %s" % out)
    expect([l for l in out if l.startswith("Updated the kit in ") and "of the team was changed but .uak/PROJECT.md (the options given)" in l], "update: %s" % out)
    expect(".uak/PROJECT.md" in (on / ".uak/adopt/placed.txt").read_text(encoding="utf-8").splitlines(), "update: the setup commit takes it")
    # Each option alone, on the same project: its own value, and the other's stays and is not spoken of. A mode that the usual umask would cut is kept.
    out, now = update(team, "--no-blackbox", mode=0o666)
    expect(now == team.replace(b"`on`", b"`off`") and out.count("Black box: off.") == 1, "update: --no-blackbox alone: %r %s" % (now, out))
    expect(not [l for l in out if "--solo" in l], "update: --no-blackbox alone: nothing of --solo: %s" % out)
    expect((on / ".uak/PROJECT.md").stat().st_mode & 0o777 == 0o666, "update: a mode wider than the umask is kept")
    # With a file of the kit's engine changed here, which the update saves: the closing sentence is another one, and names PROJECT.md too.
    with (on / ".uak/docs/BLACKBOX.md").open("a", encoding="utf-8", newline="\n") as doc:
        doc.write("a line of the team\n")
    out, now = update(team, "--solo")
    expect(now == soloed(team) != team and out.count(SOLO) == 1, "update: --solo alone: %r %s" % (now, out))
    expect(not [l for l in out if "lack box" in l], "update: --solo alone: nothing of the black box: %s" % out)
    expect([l for l in out if l.startswith("Updated the kit in ") and "yours are saved in .uak/local-patches/" in l
            and "); no other file of the team was changed but .uak/PROJECT.md (the options given);" in l], "update: with a local patch: %s" % out)
    # UAK_BLACKBOX=off is one person's switch: the project's box is on all the same. A NUL byte (a file in UTF-16 has them), and a Review-Mode not written as the template does: a plain update leaves both.
    odd = team.replace(b"\nReview-Mode: gh\n", b"\n- **Review-Mode:** gh\n") + b"\0\n"
    out, now = update(odd, "--no-blackbox", "--solo", env={"UAK_BLACKBOX": "off"})
    expect(now == odd and "  ! --solo could not change .uak/PROJECT.md: Review-Mode is gh" in out and SOLO not in out, "update: --solo, and said: %s" % out)
    expect(out.count(ISON) == 1 and out.count(STILL) == 1 and "Black box: off." not in out, "update: not changed, and said: %s" % out)
    expect([l for l in out if l.startswith("Updated the kit in ") and "PROJECT.md" not in l], "update: nothing of the team's changed: %s" % out)
    # The changed file cannot be put in place: the team's stays whole, and that is said.
    out, now = update(team, "--no-blackbox", env=shim("mv", "PROJECT.md.uak-adopt"))
    expect(now == team and out.count(ISON) == 1 and out.count(STILL) == 1 and "Black box: off." not in out, "update: not placed, and said: %s" % out)
    expect(not list((on / ".uak").glob("PROJECT.md.*")), "update: nothing is left beside it")
    (shims / "mv").unlink()
    # --solo changes a read-only file, as in a plain update. Stopped after that: what it says of the team's files names it.
    out, now = update(team, "--solo", mode=0o400, env=shim("git", "check-ignore"), code=1)
    expect(b"\nReview-Mode: claims\n" in now and [l for l in out if "Nothing of the team's was changed but .uak/PROJECT.md (the options given);" in l], "update: stopped: %s" % out)
    return "adoption and update"


TESTS = [the_black_box_is_on_claims_box, doctor_names_a_way_that_exists, help_names_every_option_of_adopt, a_failed_awk_opens_no_base,
         a_missing_command_names_no_folder, an_adoption_obeys_no_blackbox_and_solo]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[t.__name__ for t in TESTS])
    args = parser.parse_args()
    fails, tmp = 0, tempfile.mkdtemp(prefix="uak-true-words-")
    runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        started = time.monotonic()
        try:
            print("PASS %s (%s, %.1fs)" % (test.__name__, test(runner), time.monotonic() - started), flush=True)
        except Exception as exc:  # noqa: BLE001
            fails += 1
            print("FAIL %s (%s)" % (test.__name__, str(exc)[:1800]), flush=True)
    remove_tree(tmp)
    print("SMALL_TRUE_WORDS_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
