#!/usr/bin/env python3
"""Small texts that said something untrue, and two places that let something through (follow-ups of UAK-330, 434, 443, 457, 471).

  the_black_box_is_on_claims_box        the installer's closing text and the row of `tokens` in docs/CLI.md name the branch that
                                        bb and tokens push to, and the row does not say that a path is published
  doctor_names_a_way_that_exists        a missing external skill: the text names no `uak start --update` (there is none), and what
                                        it says, done, brings the skill; `uak skill remove` says which names stay in its record
  help_names_every_option_of_adopt      `install.sh --help` has every option lib/adopt.sh takes, --pilot too
  a_failed_awk_opens_no_base            pre-commit on the base: with an awk that fails (exit 2, or 1 as BusyBox's), is killed or
                                        says nothing, the commit is refused; the kit's own files still commit with a good one
  a_missing_command_names_no_folder     a green Verify whose missing command is a path of this machine: the published reason has
                                        `~/…`, never the home folder

Real Git, local remotes only. Run: python3 kit/.uak/tests/test_small_true_words.py [--case NAME]."""
import argparse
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


def help_names_every_option_of_adopt(r):
    text = r.run([r.bash, str(r.package.parent / "install.sh"), "--help"], cwd=r.scratch).stdout
    usage = re.search(r"(?m)^USAGE='(.*)'$", (r.package / ".uak/bin/lib/adopt.sh").read_text(encoding="utf-8")).group(1)
    options = sorted(set(re.findall(r"--[a-z-]+", usage)))
    line = [l for l in text.splitlines() if "install.sh --adopt" in l]
    expect("--pilot" in options and len(options) > 6, "the options of lib/adopt.sh: %s" % options)
    expect(len(line) == 1, "one line of the usage is the adoption's: %s" % line)
    lost = [o for o in options if not re.search(re.escape(o) + r"(?![\w-])", line[0])]
    expect(not lost, "the usage does not name %s: %s" % (lost, line))
    return "%d options" % len(options)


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
    # What bash writes for a name with a slash is another sentence, so the line comes from a tool of the project.
    push_main(f, {".uak/TASKS.md": tasks.replace(was, 'echo "bash: line 1: $HOME/bin/uakfixturetool: command not found"')}, "A Verify with a tool")
    r.g(f.worktrees[0], "merge", "-q", "--no-edit", "origin/main")
    tip = rm.ready(f, 0, "HACK-001")
    rm.judge(f)
    rm.approve(f, "HACK-001", tip)
    out = r.run([r.bash, ".uak/bin/uak", "merge", "HACK-001"], cwd=f.worktrees[0], allowed=None, env={
        "UAK_AGENT": "agent-1", "UAK_NOW": "1000030", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1"})
    queue = r.g(f.remote, "show", "claims:queue/HACK-001.md").stdout
    reason = re.search(r"(?m)^Reason: (.*)$", queue).group(1)
    want = "Verify passed while ~/bin/uakfixturetool was missing on this machine: a negated check (! ~/bin/uakfixturetool …) passes for any code. Install ~/bin/uakfixturetool, "
    expect(reason.startswith(want), "the reason: %r %s" % (reason, said(out)[-600:]))
    for path in ("queue/HACK-001.md", "inbox/log.md"):
        expect("qzxwanda" not in r.g(f.remote, "show", "claims:" + path).stdout, "%s names the home folder" % path)
    return "~/bin/…"


TESTS = [the_black_box_is_on_claims_box, doctor_names_a_way_that_exists, help_names_every_option_of_adopt, a_failed_awk_opens_no_base,
         a_missing_command_names_no_folder]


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
