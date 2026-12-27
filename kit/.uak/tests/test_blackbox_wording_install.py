#!/usr/bin/env python3
"""UAK-472: the installer's closing text says what the black box publishes, where, and who can read it.

The text is held to what the kit does, not to one fixed sentence: a real install.sh runs in a throwaway repository, the
installed kit publishes a note to a local remote, and each thing found there must be said by the text. Why (2026-12-23):
the text promised "no code, paths or identities"; a note with a name, two paths and a piece of code was published as
written, in a commit with the person's Git name and email. And `--no-blackbox` said off while the box stayed on in a
project whose PROJECT.md did not hold the line `Blackbox: on` exactly: every form is tried, and bin/bb is asked."""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_tokens_coverage import enc, released, remove_tree, transcript

ROOT = Path(__file__).resolve().parents[3]
WINDOWS = os.name == "nt"
PERSON, EMAIL = "Sample Committer", "sample@example.com"
# What a note can hold, by the word the text uses for it.
NOTE = {"names": ["Testina Fakename"], "paths": ["src/screens/plan.ts", "/srv/elsewhere/app"],
        "code": ["const total = price * 2;"]}
PROMISES = ["anonym", "no code", "no names", "no identities", "no paths"]


def expect(cond, message):
    if not cond:
        raise AssertionError(message)


class Project:
    """A throwaway repository with a local bare remote; HOME, the Git settings and the temporary folder are its own."""

    def __init__(self, tmp, name, install):
        self.base = Path(tmp) / name
        self.dir, self.remote, self.install_sh = self.base / "project", self.base / "remote.git", install
        for d in ("home", "tmp"):
            (self.base / d).mkdir(parents=True)
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("UAK_", "GIT_")) and k not in ("CI", "LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")}
        self.env.update({"HOME": str(self.base / "home"), "TMPDIR": str(self.base / "tmp"), "GIT_CONFIG_NOSYSTEM": "1",
                         "GIT_CONFIG_GLOBAL": str(self.base / "home" / "gitconfig"), "UAK_EXTERNAL_SKILLS": "off",
                         "UAK_AGENT": "probe-agent", "UAK_HARNESS": "claude-code",
                         "CLAUDE_CONFIG_DIR": str(self.base / "claude"), "CODEX_HOME": str(self.base / "nocodex")})
        self.run("git", "init", "-q", "--bare", str(self.remote), cwd=self.base)
        self.run("git", "init", "-q", "-b", "main", str(self.dir), cwd=self.base)
        for key, value in (("user.name", PERSON), ("user.email", EMAIL)):
            self.run("git", "config", key, value)
        self.run("git", "remote", "add", "origin", self.remote.as_posix())

    def run(self, *argv, cwd=None, ok=(0,)):
        r = subprocess.run(argv, cwd=str(cwd or self.dir), env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=120)
        expect(ok is None or r.returncode in ok, "%s exits %d: %s" % (" ".join(argv[:4]), r.returncode, r.stdout[-600:]))
        return r.stdout

    def install(self, *args):
        """The closing text about the black box, as one line: from its line to an empty one or to an update's checks."""
        out = self.run(shutil.which("bash") or "bash", str(self.install_sh), "--mode", "sprint", "--harness", "claude",
                       "--terminal", *args, str(self.dir))
        blocks = [b for b in re.split(r"\n[ \t]*\n|\n(?=UPDATE CHECK)", out.replace("\r\n", "\n")) if "Black box:" in b]
        expect(len(blocks) == 1, "one block of the closing text holds the black box: %d" % len(blocks))
        return " ".join(blocks[0][blocks[0].index("Black box:"):].split())

    def uak(self, *args, ok=(0,)):
        return self.run(shutil.which("bash") or "bash", ".uak/bin/uak", *args, ok=ok)

    def record_and_publish(self, note):
        self.uak("status", "--task", "NOPE-1", ok=None)  # a refused command: the kit records it by itself
        self.uak("bb", "add", "friction", note)
        self.uak("bb", "flush")

    def stop(self):
        """The Stop hook by the command of the installed settings, after a session of Claude Code in this folder. No
        agent identity: with one, Stop also reads the inbox (12 s of retries on a remote with no claims branch)."""
        transcript(self.base / "claude", enc(self.dir.resolve()), "m1", 800000)
        settings = json.loads((self.dir / ".claude/settings.json").read_text(encoding="utf-8"))
        command = settings["hooks"]["Stop"][0]["hooks"][0]["command"]
        expect(command.endswith('/.uak/bin/hook" stop'), "the installed Stop hook: " + command)
        self.env["CLAUDE_PROJECT_DIR"] = self.dir.as_posix()
        self.run(shutil.which("bash") or "bash", "-c", "export UAK_AGENT=; printf '{}' | " + command)

    def box(self):
        """What bin/bb of the installed kit answers: on or off."""
        said = self.run(shutil.which("bash") or "bash", ".uak/bin/bb", "status")
        return re.search(r"BB: (on|off) ", said).group(1)

    def follow(self, text):
        """Does what the text says after "Turn off:", to the letter and each way on its own: bin/bb must answer off."""
        said = re.search(r"Turn off: (.+?)\.(?: |$)", text)
        expect(said, "it says how to turn it off: " + text)
        project = self.dir / ".uak/PROJECT.md"
        on = project.read_bytes()
        for way in re.split(r",? or ", said.group(1)):
            project.write_bytes(on)
            expect(self.box() == "on", "on before: " + way)
            commit = re.fullmatch(r"commit '((\w+): \w+)' in (\S+)", way)
            if commit:
                line, key, name = commit.groups()
                there = self.dir / name
                there.write_bytes(re.sub(rb"(?m)^%s: \w+" % key.encode(), line.encode(), there.read_bytes()))
                self.run("git", "add", name)
                self.run("git", "commit", "-q", "-m", "Turn the black box off", "--", name)
                expect(line in self.run("git", "show", "HEAD:" + name).splitlines(), "committed: " + way)
            else:  # the installer, with the flags it names and no other
                flags = re.findall(r"--[a-z-]+", way)
                expect(flags, "a way out this test can follow: " + way)
                self.run(shutil.which("bash") or "bash", str(self.install_sh), *flags, str(self.dir))
            expect(self.box() == "off", "followed to the letter, it is off: " + way)

    def nothing_from_stop(self):
        """Stop starts no publish of token counts: it writes its stamp before it starts one, and nothing comes later."""
        stamp = self.dir / ".git/uak-tokens.published"
        if stamp.exists():
            stamp.unlink()
        before = self.refs()
        self.stop()
        expect(not stamp.exists(), "off: Stop starts no publish of token counts")
        time.sleep(2)
        expect(self.refs() == before, "off: Stop pushes nothing: %s -> %s" % (before, self.refs()))

    def token_counts(self, seconds=60):
        """The token counts on the remote's claims branch, waited for: the hook publishes them in the background."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if "refs/heads/claims-box" in self.refs():
                text = self.published("tokens/")
                if text:
                    return text
            time.sleep(0.25)
        return ""

    def refs(self):
        return self.run("git", "ls-remote", str(self.remote))

    def published(self, folder):
        names = self.run("git", "--git-dir", str(self.remote), "ls-tree", "-r", "--name-only", "claims-box", folder).split()
        return "\n".join(self.run("git", "--git-dir", str(self.remote), "show", "claims-box:" + n) for n in names)


def the_closing_text_says_who_the_commit_names(tmp, install):
    p = Project(tmp, "on", install)
    # The base branch is on the remote: the kit publishes nothing to a remote with no branch (UAK-443).
    p.run("git", "commit", "-q", "--allow-empty", "-m", "start")
    p.run("git", "push", "-q", "origin", "main")
    text = p.install()
    low = text.lower()
    expect(text.startswith("Black box: on."), "it starts with its state: " + text)
    for promise in PROMISES:
        expect(promise not in low, "it does not promise '%s': %s" % (promise, text))
    p.record_and_publish(" ".join(x for kind in NOTE.values() for x in kind))
    expect("refs/heads/claims" in p.refs(), "the note was pushed to the claims branch: " + p.refs())
    expect("claims-box branch" in low and "pushed" in low, "it says where the notes go: " + text)
    who = p.run("git", "--git-dir", str(p.remote), "log", "-1", "--format=%an <%ae>", "claims-box").strip()
    named = who == "%s <%s>" % (PERSON, EMAIL)
    expect(named == ("commits with your git name and email" in low), "commit by '%s', and it says: %s" % (who, text))
    notes = p.published("blackbox/")
    expect("NOPE-1" in notes, "the kit's own error is there too: " + notes)
    can = re.search(r"notes can contain ([^.]*?), and anyone who can read the repository can read them\.", low)
    expect(can, "it says what a note can contain and who can read it: " + text)
    for kind, samples in NOTE.items():
        expect(all(s in notes for s in samples) == (kind in can.group(1)),
               "%s published as written or not, and it says: %s" % (kind, text))
    expect(bool(re.search(r"(?m)^\d+\tstatus\t", p.published("metrics/"))) == ("uak commands run" in low),
           "the commands run are published or not, and it says: " + text)
    p.stop()
    counts = p.token_counts()
    expect(bool(counts) == ("token counts" in low), "token counts pushed by the Stop hook or not, and it says: " + text)
    # Git Bash writes the same folder its own way (/tmp/..., not D:/...): asked of the shell that writes it.
    here = p.run(shutil.which("bash") or "bash", "-c", "pwd -P").strip()
    back = p.run(shutil.which("bash") or "bash", "-c", 'cd "$1" && { pwd -W 2>/dev/null || pwd -P; }', "sh", here, cwd=p.base).strip()
    expect(Path(back).samefile(p.dir), "%s is the project's folder: %s" % (here, back))
    expect(("Root: %s\n" % here in counts) == ("token counts (with this folder's path)" in low),
           "this folder's path is in them or not (%s), and it says: %s" % (counts[:200], text))
    released(p.dir)
    # The way out it names, taken as written, stops all three: the notes, the commands and the token counts.
    p.follow(text)
    before = p.refs()
    p.record_and_publish("one more note")
    p.nothing_from_stop()
    expect(p.refs() == before, "with Blackbox: off nothing more is pushed: %s -> %s" % (before, p.refs()))
    return "each kind of text, the commands, the token counts and the commit's author"


def no_blackbox_says_only_off(tmp, install):
    p = Project(tmp, "off", install)
    text = p.install("--no-blackbox")
    expect(text == "Black box: off.", "only that it is off: " + text)
    p.record_and_publish("a note")
    p.nothing_from_stop()
    expect(p.refs() == "", "and it is: nothing is pushed, notes, commands or token counts: " + p.refs())
    # An update with no flag keeps the project's choice, and the text says that choice, not the installer's default; "No"
    # turns the black box off as "off" does (bin/bb enabled).
    project = p.dir / ".uak/PROJECT.md"
    project.write_text(re.sub(r"(?m)^Blackbox: off$", "Blackbox: No", project.read_text(encoding="utf-8")), encoding="utf-8")
    p.record_and_publish("a note")
    expect(p.refs() == "", "No is off too: " + p.refs())
    text = p.install("--update", "--no-check")
    expect(text == "Black box: off.", "an update of a project that has it off says off: " + text)
    return "nothing pushed; an update says the same"


# The line of the project's PROJECT.md before (None: no such line) and after `--no-blackbox`. Only the value changes; the
# word after it goes with it, because bin/bb reads all of the line as the value.
FORMS = [("exact", b"Blackbox: on\n", b"Blackbox: off\n"),
         ("CRLF", b"Blackbox: on\r\n", b"Blackbox: off\r\n"),
         ("trailing spaces", b"Blackbox: on  \n", b"Blackbox: off  \n"),
         ("trailing space, CRLF", b"Blackbox: on \r\n", b"Blackbox: off \r\n"),
         ("trailing tab", b"Blackbox: on\t\n", b"Blackbox: off\n"),
         ("yes", b"Blackbox: yes\n", b"Blackbox: off\n"),
         ("ON", b"Blackbox: ON\n", b"Blackbox: off\n"),
         ("no space", b"Blackbox:on\n", b"Blackbox: off\n"),
         ("empty", b"Blackbox:\n", b"Blackbox: off\n"),
         ("empty, CRLF", b"Blackbox: \r\n", b"Blackbox: off\r\n"),
         ("bold value", b"Blackbox: **on**\n", b"Blackbox: off\n"),
         ("bold key in a list", b"- **Blackbox:** on\n", b"- **Blackbox:** off\n"),
         ("backticks", b"- **Blackbox:** `on`\r\n", b"- **Blackbox:** `off`\r\n"),
         ("a comment", b"Blackbox: on  # we want this\n", b"Blackbox: off\n"),
         ("off with a comment, read as on", b"Blackbox: off (later)\n", b"Blackbox: off\n"),
         ("two lines, the first counts", b"Blackbox: on\nBlackbox: on\n", b"Blackbox: off\nBlackbox: on\n"),
         ("a line not read as the setting", b"**Blackbox**: on\n", None),
         ("no such line", None, None)]
HEAD, TAIL = b"# PROJECT \xc3\xa9 \xff\nMode: sprint  \n", b"\n\tPace: auto \\ `x` %s\n\n"


def turn_off(p, install, body, broken="", config=None):
    """PROJECT.md after install.sh's own functions, and what they said. broken: shell text run before them, which
    makes one step fail; config: another text for the kit's reader."""
    script = install.read_text(encoding="utf-8")
    parts = [re.search(r"(?ms)^%s\(\) \{.*?^\}" % name, script) for name in ("uc_python", "uc_own", "box_is_off", "box_turn_off")]
    expect(all(parts), "install.sh has the two functions that turn it off, and the two that start a program")
    project, driver, kit = p.dir / ".uak/PROJECT.md", p.base / "driver.sh", install.parent / "kit"
    if config is not None:
        kit = p.base / "otherkit"
        (kit / ".uak/bin/lib").mkdir(parents=True, exist_ok=True)
        (kit / ".uak/bin/lib/config.sh").write_bytes(config.encode("utf-8"))
    driver.write_bytes(("set -eu\ntarget=$1 keep=$2 kit=$3 uc_py= uc_grp=%s\n%s\n%s\nbox_is_off || box_turn_off || echo 'STILL ON'\n"
                        % ("" if WINDOWS else "yes", "\n".join(m.group(0) for m in parts), broken)).encode("utf-8"))
    project.write_bytes(body)
    said = p.run(shutil.which("bash") or "bash", driver.as_posix(), p.dir.as_posix(), (p.base / "tmp").as_posix(), kit.as_posix())
    return project.read_bytes(), said


def no_blackbox_turns_off_every_form_of_on(tmp, install):
    p = Project(tmp, "forms", install)
    p.install()
    project = p.dir / ".uak/PROJECT.md"
    shipped = project.read_bytes()
    # The whole installer: the closing text is what bin/bb answers.
    whole = [("CRLF", shipped.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")), ("no line", shipped.replace(b"Blackbox: on\n", b""))]
    for name, body in whole:
        project.write_bytes(body)
        expect(p.box() == "on", name + ": on before the install")
        text = p.install("--update", "--no-check", "--no-blackbox")
        expect(text == "Black box: off." and p.box() == "off", "%s: %s, and bin/bb says %s" % (name, text, p.box()))

    def turned(body):
        return turn_off(p, install, body)

    for name, line, after in FORMS:
        body = HEAD + (line or b"") + TAIL
        project.write_bytes(body)
        expect(p.box() == "on", name + ": bin/bb reads it as on before")
        got, said = turned(body)
        want = HEAD + after + TAIL if after else body + b"Blackbox: off\n"
        expect(got == want and said == "", "%s: only the value changes: %r, wanted %r %s" % (name, got, want, said))
        expect(p.box() == "off", name + ": bin/bb reads it as off after")
        expect(turned(got) == (got, ""), name + ": a second time changes nothing")
    for name, body, want in (("no line, CRLF", b"Mode: sprint\r\n", b"Mode: sprint\r\nBlackbox: off\r\n"),
                             ("no line, no last line end", b"Mode: sprint", b"Mode: sprint\nBlackbox: off\n"),
                             ("last line, no line end", b"Mode: sprint\nBlackbox: on", b"Mode: sprint\nBlackbox: off"),
                             ("an empty file", b"", b"Blackbox: off\n")):
        got, said = turned(body)
        expect(got == want and p.box() == "off", "%s: %r, wanted %r %s" % (name, got, want, said))
    # A file it cannot change without harm is left as it was, and it says so.
    wide = "Blackbox: on\n".encode("utf-16")
    expect(turned(wide) == (wide, "STILL ON\n"), "a UTF-16 file is not touched")
    # One person's own switch in the installer's shell does not stand for the project's.
    p.env["UAK_BLACKBOX"] = "off"
    got, said = turned(b"Blackbox: on\n")
    del p.env["UAK_BLACKBOX"]
    expect(got == b"Blackbox: off\n" and said == "", "UAK_BLACKBOX=off in the shell: the file is still changed: %r" % got)
    if not WINDOWS:
        project.chmod(0o640)
        turned(b"Blackbox: on\n")
        expect(project.stat().st_mode & 0o777 == 0o640, "the file keeps its mode: %o" % project.stat().st_mode)
        shared = p.base / "shared.md"
        project.rename(shared)
        project.symlink_to(shared)
        got, said = turned(b"Blackbox: on\n")
        expect(project.is_symlink() and got == b"Blackbox: on\n" and said == "STILL ON\n", "a link is left alone: %r %s" % (got, said))
        project.unlink()
        shared.rename(project)
    if WINDOWS or os.geteuid() == 0:
        locked = "a read-only file not tried: Windows, or root, writes it"
    else:
        project.write_bytes(shipped)
        project.chmod(0o444)
        text = p.install("--update", "--no-check", "--no-blackbox")
        project.chmod(0o644)
        expect(project.read_bytes() == shipped and p.box() == "on", "a read-only file stays as it was")
        expect(text.startswith("Black box: on.") and "--no-blackbox could not change .uak/PROJECT.md" in text,
               "still on, and said: " + text)
        p.follow(text)
        locked = "a read-only file: still on, and said"
    left = [x.name for x in (p.dir / ".uak").iterdir() if x.name.startswith("PROJECT.md.")]
    expect(not left, "no temporary file left: %s" % left)
    return "%d forms; %s" % (len(FORMS) + 4, locked)


# One step of the change fails, as on a full disk. The stand-ins call the system's program by its path; `head` cuts the
# copy in the middle, so a write straight into the person's file shows.
HALF = "/usr/bin/head -c 9000"
BROKEN = [("the copy beside it is cut", "cp() { local x= a= b=; for x; do a=$b; b=$x; done; %s \"$a\" > \"$b\"; return 1; }" % HALF),
          ("the new text is cut", "cat() { %s \"$1\"; return 1; }" % HALF),
          ("the new text is cut and nothing says so", "cat() { %s \"$1\"; }" % HALF),
          ("the replacement fails", "mv() { return 1; }"),
          ("the reading stops early", "n=0; read() { n=$((n + 1)); [ $n -ne 20 ] || { line=; return 1; }; builtin read \"$@\"; }"),
          ("a write is lost and nothing says so", "printf() { [ \"${2:-}\" != 'line 200' ] || return 0; builtin printf \"$@\"; }")]


def a_step_that_fails_leaves_the_file_whole(tmp, install):
    """Why (review of 2026-12-24): with the temporary folder's disk full, PROJECT.md went from 18816 to 8192 bytes and
    the function said it had worked."""
    p = Project(tmp, "broken", install)
    p.install()
    project = p.dir / ".uak/PROJECT.md"
    lines = b"".join(b"line %d\n" % n for n in range(1, 2000))
    long = b"# PROJECT\nBlackbox: on\n" + lines
    # A limit of 8 KiB a file stands for the full disk of the temporary folder: the write that passes it fails, what came
    # before stays. The project's own disk has room: cp, the first step there, lifts the limit.
    # Each write that fails is counted by a line of ours, not by bash's: bash 5.3 says one failure twice.
    full = ("trap '' XFSZ; ulimit -S -f 8; cp() { ulimit -S -f unlimited; /bin/cp \"$@\"; }\n"
            "printf() { builtin printf \"$@\" && return 0; /bin/echo 'A WRITE FAILED' >&2; return 1; }")
    cases = [(name, long, broken, None) for name, broken in BROKEN]
    if not WINDOWS:
        cases += [("the disk is full", long, full, None), ("the disk is full at the added line", lines[:8191] + b"\n", full, None)]
    # Bash before 5.1 keeps a here-string in a temporary file: on a full disk the reader gets nothing.
    reader = (install.parent / "kit/.uak/bin/lib/config.sh").read_text(encoding="utf-8")
    deaf = reader.replace("  local line= v=\n", "  [ \"$BASH_SUBSHELL\" = 0 ] || return 1\n  local line= v=\n", 1)
    expect(deaf != reader, "the reader's first line is where the stand-in goes")
    cases.append(("the reader gets nothing", long, "", deaf))
    wrong = []
    for name, body, broken, config in cases:
        got, said = turn_off(p, install, body, broken, config)
        left = [x.name for x in (p.dir / ".uak").iterdir() if x.name.startswith("PROJECT.md.")]
        if got != body or not said.endswith("STILL ON\n") or p.box() != "on" or left:
            wrong.append("%s: %d bytes of %d, box %s, left %s, said %r" % (name, len(got), len(body), p.box(), left, said[-80:]))
        elif said.count("A WRITE FAILED") != (1 if broken == full else 0):
            wrong.append("%s: it stops at the first failed write: %d failed" % (name, said.count("A WRITE FAILED")))
    expect(not wrong, "; ".join(wrong))
    # A new file takes the old one's place: another name of the old file (a hard link) keeps the old text.
    before = "ln \"$target/.uak/PROJECT.md\" \"$keep/second-name\""
    got, said = turn_off(p, install, long, before)
    expect(got == long.replace(b"Blackbox: on", b"Blackbox: off") and said == "", "with no failure it is off: %d %r" % (len(got), said))
    expect((p.base / "tmp/second-name").read_bytes() == long, "the old file is replaced whole, never written in place")
    if not WINDOWS:
        other, beside = p.base / "other.md", p.dir / ".uak/PROJECT.md.uak-tmp"
        other.write_bytes(b"another file\n")
        beside.symlink_to(other)
        got, said = turn_off(p, install, long)
        expect(other.read_bytes() == b"another file\n", "a link with the temporary file's name is not written through")
        expect(b"\nBlackbox: off\n" in got and said == "" and not project.is_symlink(), "and the box is off: %r" % said)
    return "%d failures: the file whole, the box still on, and said" % len(cases)


TESTS = [a_step_that_fails_leaves_the_file_whole, no_blackbox_turns_off_every_form_of_on, the_closing_text_says_who_the_commit_names, no_blackbox_says_only_off]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=ROOT / "kit")
    args = parser.parse_args()
    install = args.package.resolve().parent / "install.sh"
    if not install.is_file():
        print("BLACKBOX_WORDING_INSTALL_RESULT SKIP (installer tests run from the kit source checkout)")
        return 0
    fails = 0
    for test in TESTS:
        started = time.monotonic()
        tmp = Path(tempfile.mkdtemp(prefix="uak-bbtext-")).resolve()
        try:
            print("PASS %s (%s, %.2fs)" % (test.__name__, test(tmp, install), time.monotonic() - started))
        except (AssertionError, OSError, subprocess.SubprocessError) as exc:
            fails += 1
            print("FAIL %s (%s)" % (test.__name__, str(exc)[:1500]))
        finally:
            remove_tree(tmp)
    print("BLACKBOX_WORDING_INSTALL_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
