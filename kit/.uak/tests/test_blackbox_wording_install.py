#!/usr/bin/env python3
"""UAK-472: the installer's closing text says what the black box publishes, where, and who can read it.

The text is held to what the kit does, not to one fixed sentence: a real install.sh runs in a throwaway repository, the
installed kit publishes a note to a local remote, and each thing found there must be said by the text. Why (2026-12-23):
the text promised "no code, paths or identities"; a note with a name, two paths and a piece of code was published as
written, in a commit with the person's Git name and email."""
import argparse
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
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
                         "UAK_AGENT": "probe-agent", "UAK_HARNESS": "claude-code"})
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

    def refs(self):
        return self.run("git", "ls-remote", str(self.remote))

    def published(self, folder):
        names = self.run("git", "--git-dir", str(self.remote), "ls-tree", "-r", "--name-only", "claims", folder).split()
        return "\n".join(self.run("git", "--git-dir", str(self.remote), "show", "claims:" + n) for n in names)


def the_closing_text_says_who_the_commit_names(tmp, install):
    p = Project(tmp, "on", install)
    text = p.install()
    low = text.lower()
    expect(text.startswith("Black box: on."), "it starts with its state: " + text)
    for promise in PROMISES:
        expect(promise not in low, "it does not promise '%s': %s" % (promise, text))
    p.record_and_publish(" ".join(x for kind in NOTE.values() for x in kind))
    expect("refs/heads/claims" in p.refs(), "the note was pushed to the claims branch: " + p.refs())
    expect("claims branch" in low and "pushed" in low, "it says where the notes go: " + text)
    who = p.run("git", "--git-dir", str(p.remote), "log", "-1", "--format=%an <%ae>", "claims").strip()
    named = who == "%s <%s>" % (PERSON, EMAIL)
    expect(named == ("commits with your git name and email" in low), "commit by '%s', and it says: %s" % (who, text))
    notes = p.published("blackbox/")
    expect("NOPE-1" in notes, "the kit's own error is there too: " + notes)
    can = re.search(r"notes can contain ([^.]*?), and anyone who can read the repository can read them\.", low)
    expect(can, "it says what a note can contain and who can read it: " + text)
    for kind, samples in NOTE.items():
        expect(all(s in notes for s in samples) == (kind in can.group(1)),
               "%s published as written or not, and it says: %s" % (kind, text))
    expect(bool(re.search(r"(?m)^\d+\tstatus\t", p.published("metrics/"))) == ("commands run" in low),
           "the commands run are published or not, and it says: " + text)
    # The way out it names, taken as written, stops both: the notes and the commands.
    out = re.search(r"turn off: '(blackbox: off)' in \.uak/project\.md, or install with --no-blackbox\.$", low)
    expect(out, "it ends with the two ways out: " + text)
    project = p.dir / ".uak/PROJECT.md"
    body = project.read_text(encoding="utf-8")
    expect(re.search(r"(?m)^Blackbox: on$", body), "the project's setting is on")
    project.write_text(re.sub(r"(?m)^Blackbox: on$", "Blackbox: off", body), encoding="utf-8")
    before = p.refs()
    p.record_and_publish("one more note")
    expect(p.refs() == before, "with Blackbox: off nothing more is pushed: %s -> %s" % (before, p.refs()))
    return "each kind of text, the commands and the commit's author"


def no_blackbox_says_only_off(tmp, install):
    p = Project(tmp, "off", install)
    text = p.install("--no-blackbox")
    expect(text == "Black box: off.", "only that it is off: " + text)
    p.record_and_publish("a note")
    expect(p.refs() == "", "and it is: nothing is pushed, notes or commands: " + p.refs())
    # An update with no flag keeps the project's choice, and the text says that choice, not the installer's default; "No"
    # turns the black box off as "off" does (bin/bb enabled).
    project = p.dir / ".uak/PROJECT.md"
    project.write_text(re.sub(r"(?m)^Blackbox: off$", "Blackbox: No", project.read_text(encoding="utf-8")), encoding="utf-8")
    p.record_and_publish("a note")
    expect(p.refs() == "", "No is off too: " + p.refs())
    text = p.install("--update", "--no-check")
    expect(text == "Black box: off.", "an update of a project that has it off says off: " + text)
    return "nothing pushed; an update says the same"


TESTS = [the_closing_text_says_who_the_commit_names, no_blackbox_says_only_off]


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
        with tempfile.TemporaryDirectory(prefix="uak-bbtext-") as tmp:
            try:
                print("PASS %s (%s, %.2fs)" % (test.__name__, test(tmp, install), time.monotonic() - started))
            except (AssertionError, OSError, subprocess.SubprocessError) as exc:
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:1500]))
    print("BLACKBOX_WORDING_INSTALL_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
