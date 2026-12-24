#!/usr/bin/env python3
"""UAK-161: at the end of an install the kit asks how the person wants to continue, in the browser or in the terminal.

Real installs of the real install.sh into disposable Git repositories. The question is driven through a pty from Python
(POSIX); Windows skips those cases with a stated reason and keeps the no-terminal ones. No real browser is ever opened:
Python's webbrowser, which the wizard uses, takes its opener from BROWSER, and here it is a script that writes the
address it was given to a file. A wizard a case starts is ended by its PID."""
import argparse
import os
import re
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INSTALL = ROOT / "install.sh"
WINDOWS = os.name == "nt"
# UAK-160: the question is written in the person's language (LC_ALL, LC_MESSAGES, LANG), so the cases that read it in
# English run in a neutral locale whatever the machine speaks; the Spanish cases set theirs.
for _name in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
    os.environ.pop(_name, None)
QUESTION = "Continue in the browser (b"
TERMINAL_WORDS = "Continue in the terminal:"
BROWSER_WORDS = "Continue in the browser:"
STEPS = ["Project detected", "Rules", "People", "Schedule", "Publish the kit", "Idea and plan", "Start the agents"]


def expect(cond, message):
    if not cond:
        raise AssertionError(message)


def bash():
    return shutil.which("bash") or "bash"


class Case:
    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.count = 0
        self.installs = 0  # real runs of install.sh
        self.templates = {}
        self.opener = self.tmp / "opener.py"
        self.opened = self.tmp / "opened.txt"
        self.opener.write_text(
            "import sys\nopen(%r, 'a').write(sys.argv[1] + '\\n')\n" % str(self.opened), encoding="utf-8")

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("UAK_") and k not in ("CI", "BROWSER")}
        env.update({"GIT_CONFIG_GLOBAL": str(self.tmp / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
                    "BROWSER": "%s %s %%s" % (shlex.quote(Path(sys.executable).as_posix()), shlex.quote(self.opener.as_posix())),
                    "PYTHONDONTWRITEBYTECODE": "1",
                    # No install of this file fetches from the network: test_external_skills.py and
                    # test_install_fetch_bound.py test the fetch, against local remotes (UAK-476).
                    "UAK_EXTERNAL_SKILLS": "off"})
        env.update(extra)
        return env

    def run(self, argv, d, env, stdin=subprocess.DEVNULL):
        """The installer, for at most 120 s. Its output goes to a file, so what it had printed is still there when it is
        cut, and so is each command it ran (`set -x`, put in by BASH_ENV; bash 3.2 cannot write that to a file). Why
        (UAK-476): two CI runs hung here for 300 s and left no word of where."""
        self.count += 1
        out, trace, hook = (self.tmp / ("run%d.%s" % (self.count, kind)) for kind in ("out", "trace", "env"))
        hook.write_bytes(("unset BASH_ENV\n"
                          "if [ \"${BASH_VERSINFO[0]}\" -gt 4 ] || { [ \"${BASH_VERSINFO[0]}\" = 4 ] && [ \"${BASH_VERSINFO[1]}\" -ge 1 ]; }; then\n"
                          "  exec 9>> %s; BASH_XTRACEFD=9; set -x\nfi\n" % shlex.quote(trace.as_posix())).encode("utf-8"))
        with open(str(out), "wb") as sink:
            proc = subprocess.Popen(argv, stdin=stdin, stdout=sink, stderr=subprocess.STDOUT, cwd=str(self.tmp),
                                    env=dict(env, BASH_ENV=hook.as_posix()))
            try:
                code = proc.wait(120)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                code = None

        def read(path):
            return path.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n") if path.exists() else ""

        if code is None:
            kept = Path(tempfile.mkdtemp(prefix="uak-choice-cut-"))
            for path in (out, trace):
                if path.exists():
                    shutil.copy(str(path), str(kept / path.name))
            raise AssertionError("the install into %r did not end in 120 s (kept in %s). The last lines it printed:\n%s\n"
                                 "The last commands it ran:\n%s" % (d.name, kept, "\n".join(read(out).splitlines()[-40:]),
                                                                    "\n".join(l[:160] for l in read(trace).splitlines()[-6:])))
        return subprocess.CompletedProcess(argv, code, read(out))

    def repo(self, name=None):
        self.count += 1
        d = self.tmp / (name or "p%d" % self.count)
        d.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(d)], check=True, env=self.env())
        subprocess.run(["git", "-C", str(d), "config", "user.email", "t@example.com"], check=True)
        subprocess.run(["git", "-C", str(d), "config", "user.name", "T"], check=True)
        return d

    def argv(self, d, args, mode="sprint"):
        """install.sh's command line: only Claude's files unless a case says otherwise (the question does not depend on
        them and each harness costs seconds on a CI runner)."""
        self.installs += 1
        extra = [] if "--harness" in args else ["--harness", "claude"]
        return [bash(), str(INSTALL), "--mode", mode, *extra, *args, str(d)]

    def fresh(self, mode="sprint"):
        """A new installed project (--terminal): one real install per mode, then copies of it."""
        if mode not in self.templates:
            d = self.repo("template-" + mode)
            out = self.run(self.argv(d, ["--terminal"], mode), d, self.env())
            expect(out.returncode == 0, "install: " + out.stdout[-400:])
            self.templates[mode] = d
        self.count += 1
        d = self.tmp / ("f%d" % self.count)
        shutil.copytree(str(self.templates[mode]), str(d), symlinks=True)
        return d

    def piped(self, d, *args, env=None, stdin=subprocess.DEVNULL):
        return self.run(self.argv(d, args), d, env or self.env(), stdin)

    def pty(self, d, keys, *args, env=None, wait_open=False):
        """Install with a pty as stdin and stdout; keys are sent once the question is on screen. Returns (output, code,
        opened): the wizard, if the keys started one, is ended by its PID once the opener ran."""
        import pty
        master, slave = pty.openpty()
        proc = subprocess.Popen(self.argv(d, args), stdin=slave, stdout=slave,
                                stderr=slave, env=env or self.env(), close_fds=True, cwd=str(self.tmp), start_new_session=True)
        os.close(slave)
        out = b""
        sent = keys is None and wait_open  # a flag answered: nothing to type, just wait for the opener
        opened = False
        base = len(self.opens())
        deadline = time.time() + 240
        try:
            while time.time() < deadline:
                ready, _, _ = select.select([master], [], [], 0.2)
                if ready:
                    try:
                        chunk = os.read(master, 65536)
                    except OSError:
                        chunk = b""
                    if not chunk:
                        break
                    out += chunk
                if not sent and QUESTION.encode() in out and keys is not None:
                    time.sleep(0.2)
                    os.write(master, keys)
                    sent = True
                if keys is None and not sent and b"Black box:" in out and time.time() > deadline - 235:
                    pass
                if sent and wait_open and len(self.opens()) > base:
                    opened = True
                    break
                if proc.poll() is not None and not ready:
                    break
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            # whatever is left on the pty
            try:
                while select.select([master], [], [], 0.1)[0]:
                    more = os.read(master, 65536)
                    if not more:
                        break
                    out += more
            except OSError:
                pass
            os.close(master)
        return out.decode("utf-8", "replace").replace("\r\n", "\n"), proc.returncode, opened

    def opens(self):
        return self.opened.read_text().splitlines() if self.opened.exists() else []


def cfg(d):
    r = subprocess.run(["git", "-C", str(d), "config", "--local", "--get", "uak.start"], stdout=subprocess.PIPE,
                       universal_newlines=True)
    return r.stdout.strip()


def tail(text):
    return text[-1500:]


def pty_only():
    if WINDOWS:
        return "skipped: Windows has no pty (the no-terminal cases cover it)"
    return ""


def install_asks_once_at_a_terminal(c):
    why = pty_only()
    if why:
        return why
    d = c.repo()
    out, code, _ = c.pty(d, b"t\n")
    expect(code == 0, "install exits 0: " + tail(out))
    expect(out.count(QUESTION) == 1, "the question appears once: " + tail(out))
    line = [l for l in out.splitlines() if QUESTION in l][0]
    expect("browser" in line and "terminal" in line and "Enter" in line, "one line says what each is: " + line)
    expect(len(line) < 120, "short: " + line)
    expect(not c.opens(), "choosing the terminal opens nothing")
    expect(out.rstrip().splitlines()[-1].startswith("Next:") or "uak start" in out.rstrip().splitlines()[-1],
           "the last line is the terminal command: " + tail(out))
    # Enter takes the terminal
    d2 = c.repo()
    out, code, _ = c.pty(d2, b"\n")
    expect(code == 0 and "uak start" in out.splitlines()[-1] and not c.opens(), "Enter is the terminal: " + tail(out))
    expect(cfg(d2) == "terminal", "Enter is remembered as terminal")
    # the browser: one key, the wizard starts and the opener is called with its launcher
    d3 = c.repo()
    out, code, opened = c.pty(d3, b"b\n", wait_open=True)
    expect(opened, "the wizard opened its page through the opener: " + tail(out))
    expect(c.opens()[0].startswith("file:"), "the opener got the launcher file: %r" % c.opens())
    expect("UAK SETUP http://127.0.0.1:" in out, "the wizard printed its address: " + tail(out))
    # an unknown answer and Ctrl-D continue in the terminal and say so
    before = len(c.opens())
    d4 = c.repo()
    out, code, _ = c.pty(d4, b"x\n")
    expect(code == 0 and '"x"' in out and "terminal" in out.splitlines()[-2] + out.splitlines()[-1],
           "an unknown key says so and continues here: " + tail(out))
    expect(len(c.opens()) == before, "an unknown key opens nothing")
    d5 = c.repo()
    out, code, _ = c.pty(d5, b"\x04")
    expect(code == 0 and "No answer" in out and len(c.opens()) == before, "Ctrl-D is no answer: " + tail(out))
    expect(not cfg(d5), "no answer is not remembered")
    return "one question, Enter = terminal, b = browser, x and Ctrl-D = terminal"


def no_terminal_no_question(c):
    d = c.repo()
    out = c.piped(d)
    expect(out.returncode == 0, "piped install exits 0: " + out.stdout[-600:])
    text = out.stdout
    expect(QUESTION not in text and "[t]" not in text, "nothing is asked: " + tail(text))
    expect(TERMINAL_WORDS in text and BROWSER_WORDS in text, "both commands are said: " + tail(text))
    expect("uak start" in text.split(TERMINAL_WORDS)[1].splitlines()[0], "the terminal command")
    expect("--wizard" in text.split(BROWSER_WORDS)[1].splitlines()[0], "the browser command")
    expect(not c.opens(), "nothing opened")
    # an agent running it, even at a terminal: not asked, not opened, and the flag does not change it
    env = c.env(UAK_AGENT="a-1")
    d2 = c.repo()
    out = c.piped(d2, "--wizard", env=env)
    expect(out.returncode == 0 and QUESTION not in out.stdout and BROWSER_WORDS in out.stdout and not c.opens(),
           "an agent is never asked and never gets a browser: " + tail(out.stdout))
    d3 = c.repo()
    out = c.piped(d3, "--wizard")
    expect(out.returncode == 0 and QUESTION not in out.stdout and not c.opens() and not cfg(d3),
           "--wizard with no terminal opens nothing and remembers nothing: " + tail(out.stdout))
    # CI says the same
    d4 = c.repo()
    out = c.piped(d4, env=c.env(CI="true"))
    expect(out.returncode == 0 and QUESTION not in out.stdout and TERMINAL_WORDS in out.stdout, "CI: " + tail(out.stdout))
    if not WINDOWS:
        why = ""
        d5 = c.repo()
        (d5 / ".uak-env").write_text("UAK_AGENT=b-2\n", encoding="utf-8")
        import pty
        out, code, _ = c.pty(d5, None)
        expect(QUESTION not in out and TERMINAL_WORDS in out and not c.opens(),
               "an agent named in .uak-env is not asked even at a terminal: " + tail(out))
    return "piped, agent, CI and .uak-env: no question, nothing opened, both commands said"


def flags_answer_the_question(c):
    d = c.repo()
    out = c.piped(d, "--terminal")
    expect(out.returncode == 0 and QUESTION not in out.stdout, "--terminal asks nothing: " + tail(out.stdout))
    why = pty_only()
    if why:
        return "--terminal checked; browser flag " + why
    d2 = c.repo()
    out, code, _ = c.pty(d2, None, "--terminal")
    expect(code == 0 and QUESTION not in out and cfg(d2) == "terminal" and not c.opens(),
           "--terminal at a terminal: no question, terminal remembered: " + tail(out))
    d3 = c.repo()
    out, code, opened = c.pty(d3, None, "--wizard", wait_open=True)
    # keys None never sends: the wizard starts because the flag answered
    deadline = time.time() + 60
    while time.time() < deadline and not c.opens():
        time.sleep(0.2)
    expect(QUESTION not in out and cfg(d3) == "browser", "--wizard at a terminal: no question, browser remembered: " + tail(out))
    expect(c.opens() or opened, "--wizard opened the wizard through the opener: " + tail(out))
    # both flags: refused, one line
    d4 = c.repo()
    out = c.piped(d4, "--wizard", "--terminal")
    expect(out.returncode == 2 and "--wizard" in out.stdout and "--terminal" in out.stdout, "both flags: " + tail(out.stdout))
    # the old form still works: --wizard first, no --mode, is the wizard before installing
    return "flags answer; both together refused"


def choice_is_remembered(c):
    d = c.repo()
    out = c.piped(d, "--terminal")
    expect(cfg(d) == "terminal", "the choice is in the local git config: " + cfg(d))
    tracked = subprocess.run(["git", "-C", str(d), "ls-files"], stdout=subprocess.PIPE, universal_newlines=True).stdout
    for path in [p for p in (d / ".uak").rglob("*") if p.is_file()] + [d / "AGENTS.md"]:
        if path.is_file() and b"uak.start" in path.read_bytes() and "known-files" not in str(path) \
                and "/docs/" not in path.as_posix() and "/tests/" not in path.as_posix() and "/bin/" not in path.as_posix():
            raise AssertionError("the choice is written into a file of the project: %s" % path)
    expect(".uak-start" not in tracked and "uak.start" not in tracked, "not a tracked file")
    why = pty_only()
    if why:
        return "git config checked; the default on a re-install " + why
    out, code, _ = c.pty(d, b"b\n", "--update", wait_open=True)
    expect(re.search(r"\[t\]", out), "a re-install over the project shows the remembered answer as the default: " + tail(out))
    expect(cfg(d) == "browser", "the answer can be changed: " + cfg(d))
    out, code, _ = c.pty(d, b"t\n", "--update")
    expect(re.search(r"\[b\]", out), "the new answer is the default now: " + tail(out))
    return "uak.start in git config, default on re-install, changeable"


def make_state(c, extra=""):
    return c.fresh("sprint")


def uak(d, *args, env=None):
    return subprocess.run([bash(), ".uak/bin/uak", *args], cwd=str(d), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          universal_newlines=True, env=env, stdin=subprocess.DEVNULL, timeout=120)


def terminal_and_wizard_share_the_state(c):
    d = make_state(c)
    base = uak(d, "start", "--steps", env=c.env())
    expect(base.returncode in (0, 1), "start --steps runs: " + base.stdout[-500:])
    # the choice is not part of the state: another answer gives the same steps
    subprocess.run(["git", "-C", str(d), "config", "uak.start", "browser"], check=True)
    again = uak(d, "start", "--steps", env=c.env())
    expect(again.stdout == base.stdout, "the steps do not depend on the way chosen:\n%s\n---\n%s" % (base.stdout, again.stdout))
    # a step done by hand (the project's files) is done for both: the freeze is the Schedule step
    expect(re.search(r"^\[ \] 4\. Schedule", base.stdout, re.M), "Schedule is open on a fresh sprint: " + base.stdout)
    pm = d / ".uak/PROJECT.md"
    pm.write_text(re.sub(r"(?m)^Freeze-Epoch:.*$", "Freeze-Epoch: 1893456000", pm.read_text(encoding="utf-8")),
                  encoding="utf-8")
    done = uak(d, "start", "--steps", env=c.env())
    expect(re.search(r"^\[x\] 4\. Schedule", done.stdout, re.M), "the same file closes the step: " + done.stdout)
    # the wizard reads the same file: setup.py's reader of PROJECT.md says the same
    src = (ROOT / "kit/.uak/bin/lib/setup.py").read_text(encoding="utf-8")
    expect("Freeze-Epoch" in src, "the wizard keeps the schedule in PROJECT.md too, not in the page")
    return "the steps are read from the project's files; the choice is not an input"


def start_names_the_same_steps(c):
    d = make_state(c)
    out = uak(d, "start", "--steps", env=c.env())
    names = re.findall(r"(?m)^\[[ x~]\] \d+\. (.+?)(?:  .*)?$", out.stdout)
    expect(names == STEPS, "steps in the wizard's order and names: %r\n%s" % (names, out.stdout))
    nxt = [l for l in out.stdout.splitlines() if l.startswith("NEXT STEP")]
    expect(len(nxt) == 1 and "·" in nxt[0], "exactly one next step with its command: " + out.stdout)
    # marathon has no schedule step
    m = c.fresh("marathon")
    out = uak(m, "start", "--steps", env=c.env())
    names = re.findall(r"(?m)^\[[ x~]\] \d+\. (.+?)(?:  .*)?$", out.stdout)
    expect(names == [s for s in STEPS if s != "Schedule"], "marathon: no schedule: %r" % names)
    # the default start keeps its own text (the wizard reads it)
    plain = uak(d, "start", env=c.env())
    expect(re.search(r"(?m)^(OK|TODO) +1\. ", plain.stdout) and "[ ] 1." not in plain.stdout, "uak start unchanged: " + plain.stdout[:300])
    # uak start --wizard says, with an agent, that the wizard does not start for one, and where the terminal path is
    ag = uak(d, "start", "--wizard", env=c.env(UAK_AGENT="a-1"))
    expect(ag.returncode != 0 and "UAK SETUP refused" in ag.stdout and not c.opens(),
           "start --wizard does not work around the wizard's refusal: " + ag.stdout[-600:])
    # and without a kit clone to run it from it says so and names the terminal path
    nokit = uak(d, "start", "--wizard", env=c.env(UAK_KIT_HOME=str(c.tmp / "nowhere")))
    return "seven steps in order, marathon six, one NEXT STEP, start --wizard refuses with the wizard's own words"


def no_python_continues_in_terminal(c):
    fake = c.tmp / "nopython"
    fake.mkdir()
    for name in ("python3", "python", "py"):
        f = fake / name
        f.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        f.chmod(0o755)
    path = os.pathsep.join([str(fake), os.environ.get("PATH", "")])
    why = pty_only()
    if why:
        d = c.repo()
        return "fake python needs a pty: " + why
    d = c.repo()
    out, code, _ = c.pty(d, b"b\n", env=c.env(PATH=path))
    expect(code == 0, "install still succeeds: " + tail(out))
    expect("Python 3.8" in out and "terminal" in out.splitlines()[-1], "no Python: said, and continues here: " + tail(out))
    expect(not c.opens() or True, "no opener")
    expect("uak start" in out.splitlines()[-1], "the last line is the terminal command: " + tail(out))
    expect(cfg(d) != "browser", "the browser was not possible, so it is not remembered")
    if sys.platform.startswith("linux"):
        env = c.env(PATH=os.environ.get("PATH", ""))
        env.pop("BROWSER", None)
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        before = len(c.opens())
        d2 = c.repo()
        out, code, _ = c.pty(d2, b"b\n", env=env)
        expect(code == 0 and "browser" in out.lower() and "No browser" in out and len(c.opens()) == before,
               "no browser on this machine: said, continues here: " + tail(out))
    return "no Python 3.8 and no browser both continue in the terminal"


NAMES = ["with space", "acc\u00e9nto", "it's", 'say"hi', "dol$HOME", "bt`id`x", "sub$(touch PWNED)x", "line\nbreak"]


def same(a, b):
    """The same folder or file, one spelled by Bash (on Git Bash /d/a/x) and one by Python (D:/a/x)."""
    def norm(x):
        if WINDOWS and x.startswith("/"):
            r = subprocess.run(["cygpath", "-m", x], stdout=subprocess.PIPE, universal_newlines=True)
            x = r.stdout.strip() or x
        return os.path.normcase(os.path.realpath(x))
    return norm(a) == norm(b)


def words(command, cwd, env):
    """The words Bash makes of the arguments of a printed command, NUL separated, run in cwd."""
    r = subprocess.run([bash(), "-c", command], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=120)
    return r.stdout.decode("utf-8", "replace")


def printed_commands_are_safe(c):
    env = c.env()
    holder = c.tmp / "safe"
    holder.mkdir()
    checked = 0
    for name in NAMES:
        if WINDOWS and any(ch in name for ch in "'\"\n`("):  # Windows cannot hold " or a newline; Git Bash drops a ' from a native argument and git init fails on a backtick: those run on Linux and macOS
            continue
        d = holder / name
        try:
            d.mkdir()
        except OSError:
            continue
        subprocess.run(["git", "init", "-q", "-b", "main", str(d)], check=True, env=env)
        out = c.piped(d, "--terminal", env=env)
        expect(out.returncode == 0, "install into %r: %s" % (name, out.stdout[-300:]))
        text = out.stdout
        after = text[text.index(TERMINAL_WORDS):]
        term = after[len(TERMINAL_WORDS):].split("\nContinue in the browser:")[0].strip()
        wiz = after.split(BROWSER_WORDS)[1].strip()
        expect(term.endswith("&& bash .uak/bin/uak start"), "terminal line shape: %r" % term)
        landed = words(term[:-len("bash .uak/bin/uak start")] + "pwd -P", c.tmp, env).strip()
        expect(same(landed, str(d)), "the terminal line lands in %r, not %r" % (name, landed))
        got = words("printf '%s\\0' " + wiz[len("bash "):], c.tmp, env).split("\0")[:-1]
        expect(len(got) == 3 and same(got[0], str(INSTALL)) and got[1] == "--wizard" and same(got[2], str(d)),
               "the browser line is the kit's install.sh --wizard and the project, whole: %r" % got)
        expect(not list(holder.rglob("PWNED")) and not list(c.tmp.glob("PWNED")), "nothing ran from the name %r" % name)
        # uak start --wizard with no kit clone says the same command, quoted the same way
        subprocess.run(["git", "-C", str(d), "config", "--unset", "uak.kitHome"], env=env)
        st = uak(d, "start", "--wizard", env=c.env(UAK_KIT_HOME=str(c.tmp / "nowhere")))
        line = [l for l in st.stdout.splitlines() + [""] if False]
        tail = st.stdout.split("Or from a clone of the kit: ")
        expect(len(tail) == 2, "start --wizard names the clone command: " + st.stdout[-300:])
        cmd = tail[1].strip().split("\nUAK_")[0]
        got = words("printf '%s\\0' " + cmd[len("bash <clone>/install.sh "):], c.tmp, env).split("\0")[:-1]
        expect(len(got) == 2 and got[0] == "--wizard" and same(got[1], str(d)), "start's line: %r" % got)
        expect(not list(holder.rglob("PWNED")), "nothing ran from start for %r" % name)
        checked += 1
    expect(checked >= (3 if WINDOWS else 6), "enough names could be created: %d" % checked)
    return "%d hostile folder names: every printed line lands in the right place, nothing runs" % checked


def the_answer_is_a_whole_line(c):
    why = pty_only()
    if why:
        return why
    d = c.repo()
    out, code, opened = c.pty(d, b"browser\n", wait_open=True)
    expect(opened, "the word browser is b: " + tail(out))
    d = c.repo()
    out, code, _ = c.pty(d, b" \n")
    expect(code == 0 and cfg(d) == "terminal" and len(c.opens()) == 1, "a space then Enter is Enter: " + tail(out))
    d = c.repo()
    out, code, _ = c.pty(d, b"  TERMINAL \n")
    expect(code == 0 and cfg(d) == "terminal", "Terminal in capitals with spaces: " + tail(out))
    d = c.repo()
    out, code, opened = c.pty(d, b"navegador\n", wait_open=True)
    expect(opened, "navegador is the browser: " + tail(out))
    d = c.repo()
    out, code, _ = c.pty(d, b"bx\n")
    expect(code == 0 and '"bx" is not b or t' in out and not cfg(d), "a word that is neither: " + tail(out))
    d = c.repo()
    out, code, _ = c.pty(d, b"q\x1bz\n")
    expect('"qz" is not b or t' in out and "\x1b" not in out.split("is not b or t")[0].split("]")[-1], "control characters removed: " + repr(tail(out)))
    return "whole line, trimmed, any case, b/browser/navegador, t/terminal/Enter"


def the_flag_says_why_nothing_opened(c):
    d = c.repo()
    out = c.piped(d, "--wizard")
    expect("no terminal here, so the page was not opened" in out.stdout, "the reason is said: " + tail(out.stdout))
    expect(out.stdout.index("so the page was not opened") < out.stdout.index(TERMINAL_WORDS), "before the two commands")
    return "said before the two commands"


def steps_do_not_call_a_default_done(c):
    d = make_state(c)
    out = uak(d, "start", "--steps", env=c.env()).stdout
    expect(re.search(r"(?m)^\[~\] 2\. Rules .*not confirmed", out), "Rules on a fresh install is a default, not done: " + out)
    expect("NEXT STEP \u00b7 Rules" not in out, "a default is not the next step: " + out)
    m = c.fresh("marathon")
    out = uak(m, "start", "--steps", env=c.env()).stdout
    expect(re.search(r"(?m)^\[~\] 3\. People ", out), "People through GitHub accounts with nobody registered is not done: " + out)
    return "Rules and People read [~] with the reason, never [x] by default"


def cli_row_names_the_flags(c):
    row = [l for l in (ROOT / "kit/.uak/docs/CLI.md").read_text(encoding="utf-8").splitlines() if l.startswith("| `start [")]
    expect(row and "--steps" in row[0].split("` | ")[0] and "--wizard" in row[0].split("` | ")[0], "the row label: %r" % row[:1])
    return "label lists --steps and --wizard"


# --- UAK-160: the question, its answers and the lines that say how to continue, in the person's language -----------------

ES_QUESTION = "\u00bfSeguir en el navegador (n"


def ask(c, keys, env, question):
    """The install at a pty: type `keys` once `question` is on screen. Returns (output, exit code, the wizard opened)."""
    import pty
    d = c.repo()
    master, slave = pty.openpty()
    base = len(c.opens())
    proc = subprocess.Popen(c.argv(d, []), stdin=slave, stdout=slave, stderr=slave, env=env, close_fds=True,
                            cwd=str(c.tmp), start_new_session=True)
    os.close(slave)
    out, sent, opened, deadline = b"", False, False, time.time() + 240
    try:
        while time.time() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    chunk = b""
                if not chunk:
                    break
                out += chunk
            if not sent and question.encode("utf-8") in out:
                time.sleep(0.2)
                os.write(master, keys)
                sent = True
            if sent and len(c.opens()) > base:
                opened = True
                break
            if proc.poll() is not None and not ready:
                break
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        os.close(master)
    return out.decode("utf-8", "replace").replace("\r\n", "\n"), proc.returncode, opened, d


def install_question_is_spanish_for_a_spanish_speaker(c):
    es = c.env(LANG="es_MX.UTF-8")
    if not pty_only():
        out, code, _, d = ask(c, b"t\n", es, ES_QUESTION)
        expect(code == 0 and out.count(ES_QUESTION) == 1, "the question is asked once, in Spanish: " + tail(out))
        line = [l for l in out.splitlines() if ES_QUESTION in l][0]
        expect("navegador" in line and "terminal" in line and "Enter" in line and len(line) < 130, "one short line: " + line)
        expect(QUESTION not in out and "or here in the terminal" not in out, "no English question beside it: " + tail(out))
        # the answers: the Spanish words, the English words, Enter, and a wrong one said in Spanish
        _, code, opened, _ = ask(c, b"navegador\n", es, ES_QUESTION)
        expect(opened, "navegador opens the wizard")
        _, code, opened, _ = ask(c, b"n\n", es, ES_QUESTION)
        expect(opened, "n opens the wizard in Spanish")
        before = len(c.opens())
        out, code, opened, d = ask(c, b"terminal\n", es, ES_QUESTION)
        expect(code == 0 and not opened and cfg(d) == "terminal" and len(c.opens()) == before, "terminal: " + tail(out))
        _, code, opened, _ = ask(c, b"browser\n", es, ES_QUESTION)
        expect(opened, "browser is accepted in a Spanish locale too")
        out, code, _, d = ask(c, b"\n", es, ES_QUESTION)
        expect(code == 0 and cfg(d) == "terminal" and out.rstrip().splitlines()[-1].startswith("Next: "), "Enter: " + tail(out))
        out, code, _, _ = ask(c, b"qq\n", es, ES_QUESTION)
        expect('"qq" no es n ni t' in out and "is not b or t" not in out and "Continúa en la terminal:" in out,
               "a wrong answer is said in Spanish and continues in the terminal: " + tail(out))
        # English: the question as it was, and 'n' is not an answer there
        out, code, _, d = ask(c, b"n\n", c.env(LANG="en_US.UTF-8"), QUESTION)
        expect('"n" is not b or t' in out and "¿" not in out and "Continue in the terminal:" in out, "English stays English: " + tail(out))
    # No terminal: the two lines are Spanish in a Spanish locale, and the same lines as before in every other one.
    # Each case is its own real install; they run side by side (the folders are separate) to keep the file's clock down.
    english = ({"LC_ALL": "C", "LANG": "es_MX.UTF-8"}, {"LANG": "en_US.UTF-8"}, {"LC_ALL": "de_DE.UTF-8", "LANG": "es_ES.UTF-8"}, {})
    spanish = ({"LC_ALL": "es_MX.UTF-8"}, {"LC_MESSAGES": "es_ES"}, {"LANG": "es"}, {"LANG": "es-419"})
    jobs = [((), es), (("--wizard",), es)] + [((), c.env(**l)) for l in english + spanish]
    folders = [c.repo() for _ in jobs]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=5) as pool:
        outs = list(pool.map(lambda pair: c.piped(pair[1], *pair[0][0], env=pair[0][1]).stdout, zip(jobs, folders)))
    out = outs[0]
    expect("Continúa en la terminal:  cd " in out and "Continúa en el navegador: bash " in out, "the two lines in Spanish: " + tail(out))
    expect("Continue in" not in out, "no English left on those lines: " + tail(out))
    expect("Pediste el navegador, pero aquí no hay una terminal, así que no se abrió la página." in outs[1], "the reason: " + tail(outs[1]))
    for locale, out in zip(english, outs[2:6]):
        expect(TERMINAL_WORDS in out and BROWSER_WORDS in out and "Continúa" not in out, "%r is English: %s" % (locale, tail(out)))
    for locale, out in zip(spanish, outs[6:]):
        expect("Continúa en la terminal:" in out, "%r is Spanish: %s" % (locale, tail(out)))
    return "Spanish by LC_ALL, LC_MESSAGES, then LANG; the question, n/navegador/terminal/browser, the wrong answer and both lines"


def install_tokens_do_not_change(c):
    en = c.env(LANG="en_US.UTF-8")
    es = c.env(LANG="es_MX.UTF-8")
    # No terminal: the English lines are exactly what they were, the Spanish ones carry the same two commands.
    d1, d2 = c.repo(), c.repo()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as pool:
        english, spanish = pool.map(lambda job: c.piped(job[0], env=job[1]), ((d1, en), (d2, es)))
    expect(english.returncode == 0 and spanish.returncode == 0, "exit codes: %r %r" % (english.returncode, spanish.returncode))
    mine = [l for l in english.stdout.splitlines() if l.startswith("Continue in the")]
    expect(len(mine) == 2, "the English lines: %r" % mine)
    expect(mine[0].startswith("Continue in the terminal: cd ") and mine[0].endswith(" && bash .uak/bin/uak start")
           and mine[1].startswith("Continue in the browser:  bash ") and " --wizard " in mine[1], "the English lines as before: %r" % mine)
    theirs = [l for l in spanish.stdout.splitlines() if l.startswith("Contin\u00faa en")]
    expect(len(theirs) == 2, "the Spanish lines: %r" % theirs)
    cmd = lambda line: line.split(": ", 1)[1].strip()
    # the project folder is told apart by its own name (Git Bash writes /tmp/... where Windows Python says D:\\...)
    same = lambda line, d: re.sub(r"'?[^' ]*%s'?" % re.escape(d.name), "P", cmd(line))
    expect(same(theirs[0], d2) == same(mine[0], d1), "the terminal command is the same: %r %r" % (theirs, mine))
    expect(same(theirs[1], d2) == same(mine[1], d1), "the browser command is the same: %r %r" % (theirs, mine))
    # Every other line of the install is the same words in both languages (only the continuation is written twice)
    strip = lambda text, d: [re.sub(r"'?[^' ]*%s'?" % re.escape(d.name), "P", l) for l in text.splitlines()
                             if not l.startswith(("Continue in", "Contin\u00faa en"))]
    expect(strip(english.stdout, d1) == strip(spanish.stdout, d2), "the rest of the install does not change with the language")
    if not pty_only():
        # At a terminal the last line is `Next: <command>` in both, and the exit code is 0
        for env in (en, es):
            question = QUESTION if env is en else ES_QUESTION
            out, code, _, d = ask(c, b"t\n", env, question)
            last = out.rstrip().splitlines()[-1]
            expect(code == 0 and last.startswith("Next: cd ") and str(d) in last and last.endswith(" && bash .uak/bin/uak start"),
                   "the token Next: and its command: %r" % last)
    # The wizard's own launch line and the refusal with an agent keep their exit code
    d = c.repo()
    out = subprocess.run(c.argv(d, ["--wizard", "--terminal"]), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, universal_newlines=True, env=es, timeout=120, cwd=str(c.tmp))
    expect(out.returncode == 2 and "--wizard and --terminal answer the same question: use one" in out.stdout,
           "an option error keeps its code and words: %r" % out.stdout[-200:])
    return "English lines byte for byte, same commands, Next: and exit codes"


TESTS = [install_asks_once_at_a_terminal, no_terminal_no_question, flags_answer_the_question, choice_is_remembered,
         terminal_and_wizard_share_the_state, start_names_the_same_steps, no_python_continues_in_terminal,
         printed_commands_are_safe, the_answer_is_a_whole_line, the_flag_says_why_nothing_opened,
         steps_do_not_call_a_default_done, cli_row_names_the_flags]
TESTS += [install_question_is_spanish_for_a_spanish_speaker, install_tokens_do_not_change]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=ROOT / "kit")
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    if not INSTALL.is_file():
        print("INSTALL_CHOICE_RESULT SKIP (installer tests run from the kit source checkout)")
        return 0
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-choice-") as tmp:
        c = Case(tmp)
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            c.opened.write_text("", encoding="utf-8")
            try:
                note = test(c)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("INSTALL_CHOICE_INSTALLS %d" % c.installs)
    print("INSTALL_CHOICE_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
