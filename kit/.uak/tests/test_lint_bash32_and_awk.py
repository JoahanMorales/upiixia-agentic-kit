#!/usr/bin/env python3
"""UAK-487: a pull request has no macOS job, so a shell file that bash 3.2 cannot parse and an awk program that the one-true-awk
reads otherwise both passed review and turned main red later. `check_bash32` of scripts/kit_lint.py parses the shell files with a
bash 3.2 when the machine has one (UAK_BASH32, /bin/bash of a Mac, a docker image already here) and never uses the network;
scripts/awk_tests.py runs the tests of a branch's shell and awk files with `original-awk` as the first `awk` of PATH.

No docker and no network here: bash 3.2, docker and original-awk are stand-in scripts, and PATH holds only them. The lint's other
checks are left out by a driver (they take 13 s a run and are not the subject); main() itself is the real one. The two cases of a
real 3.2 and of the installed kit say so when they skip."""
import argparse
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

REPO = Path(__file__).resolve().parents[3]
SCRIPTS = REPO / "scripts"
WINDOWS = os.name == "nt"
NOT_HERE = "bash 3.2: not here, so the shell files were not parsed by it (docker pull bash:3.2 once, or set UAK_BASH32)"
# bash 5 parses it; 3.2 ends the $( … ) at the first `)` of the case.
SHAPE = "x=$(for l in a; do case $l in a) echo 1;; esac; done)\n"
_n = [0]

DRIVER = r'''
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import kit_lint as k
k.ROOT = Path(sys.argv[2])
k.BIN = k.ROOT / "kit/.uak/bin"
for name in ("check_portability", "check_mkdir_lock", "check_bare_local", "check_structure", "check_garden", "check_banner", "check_dogfood"):
    setattr(k, name, lambda findings: None)
k.windows_shard_report = lambda: "(not computed)"
system, seconds = sys.argv[3], os.environ.get("DRV_SECONDS")
if hasattr(k, "bash32_command"):
    find, check = k.bash32_command, k.check_bash32
    k.bash32_command = lambda: find(system)
    if seconds:
        k.check_bash32 = lambda findings: check(findings, float(seconds))
sys.argv = ["kit_lint.py"]
sys.exit(k.main())
'''


def source_repository():
    return (SCRIPTS / "kit_lint.py").is_file()


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    path.chmod(0o755)
    return path


class Bench:
    """A tree with four shell files (one of them, a git hook, has a space in its folder's path), and a PATH of stand-ins."""

    def __init__(self, r, bad=()):
        _n[0] += 1
        self.r, self.top = r, r.scratch / ("b 32,%d" % _n[0])
        self.root, self.path, self.log = self.top / "tree", self.top / "path", self.top / "calls"
        for rel in ("install.sh", "kit/.uak/bin/tool", "kit/.uak/bin/lib/part.sh", "kit/.githooks/pre-push"):
            script(self.root / rel, "#!/usr/bin/env bash\n" + (SHAPE if rel in bad else "echo hi\n"))
        script(self.root / "kit/.uak/bin/lib/x.py", "print(1)\n")
        self.path.mkdir(parents=True)
        self.driver = script(self.top / "driver.py", DRIVER)

    def calls(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.is_file() else []

    def bash(self, path, says="GNU bash, version 3.2.57(1)-release (stand-in)", bad="NONE"):
        """A bash that says a version, refuses the file whose path ends in `bad`, and runs a -c with the real one."""
        return script(path, """#!%s
case "${1:-}" in
--version) echo '%s';;
-n) printf 'parse %%s\\n' "$2" >> '%s'
  case "$2" in *%s) printf "%%s: line 2: syntax error near unexpected token \\`;;'\\n" "$2" >&2; exit 2;; esac;;
*) exec '%s' "$@";;
esac
""" % (self.r.bash, says, self.log, bad, self.r.bash))

    def docker(self, present, run="ok"):
        """`image inspect` answers for `present`; `run` does as the container would, in the folder the mount names."""
        script(self.path / "timeout", '#!%s\nwhile [ "$1" != bash ]; do shift; done\nexec "$@"\n' % self.r.bash)
        body = {"ok": 'exec "$@"', "fails": "echo 'docker: no such runtime' >&2; exit 125",
                "hangs": "exec '%s' 30" % shutil.which("sleep"), "empty": 'cd / && exec "$@"'}[run]
        script(self.path / "docker", """#!%s
nl=$(printf '\\nx'); nl=${nl%%x}; line="$*"
printf 'docker %%s\\n' "${line//$nl/ }" >> '%s'
[ "$1 $2" != 'image inspect' ] || exit %d
[ "$1" = run ] || exit 9
while [ "$1" != bash:3.2 ]; do
  case "$1" in *source=*) s=${1#*source=}; s=${s%%%%\\"*}; cd "$s" || exit 8;; esac
  shift
done
shift
%s
""" % (self.r.bash, self.log, 0 if present else 1, body))

    def lint(self, system="/no/such/bash", **env):
        if "check_bash32" not in (SCRIPTS / "kit_lint.py").read_text(encoding="utf-8"):
            expect(False, "scripts/kit_lint.py has check_bash32")
        full = {"PATH": str(self.path), "UAK_BASH32": "", "UAK_LINT_NEED_BASH32": "", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
        full.update({k: str(v) for k, v in env.items()})
        if self.log.is_file():
            self.log.unlink()
        out = self.r.run([sys.executable, str(self.driver), str(SCRIPTS), str(self.root), str(system)], env=full, allowed=None, timeout=60)
        expect("KIT_LINT_" in out.stdout and "Traceback" not in out.stderr, "the lint ran: rc %d %s %s" % (out.returncode, out.stdout[-600:], out.stderr[-900:]))
        found = [l[len("KIT_LINT "):] for l in out.stdout.splitlines() if l.startswith("KIT_LINT ")]
        said = [l[len("KIT_LINT_INFO "):] for l in out.stdout.splitlines() if l.startswith("KIT_LINT_INFO bash 3.2:")]
        expect(out.returncode == (1 if found else 0), "rc 1 only with a finding: rc %d %r" % (out.returncode, found))
        return found, said


def a_file_bash32_cannot_parse_is_a_finding(r):
    if WINDOWS:
        return "skipped (a stand-in script is no program that Windows starts; the lint of a pull request runs on Linux)"
    ways = []
    for bad in ("kit/.uak/bin/lib/part.sh", "kit/.uak/bin/tool", "install.sh", "kit/.githooks/pre-push"):
        b = Bench(r, bad=(bad,))
        expect(r.run([r.bash, "-n", str(b.root / bad)], allowed=None).returncode == 0 or sys.platform == "darwin", "bash 5 parses the shape")
        want = "%s · bash32-syntax · %s: line 2: syntax error near unexpected token `;;'" % (bad, bad)
        found, said = b.lint(UAK_BASH32=b.bash(b.top / "my bash", bad=bad))
        expect(found == [want], "UAK_BASH32: the one finding is %r: %r" % (want, found))
        parsed = sorted(c.split(" ", 1)[1] for c in b.calls())
        expect(parsed == ["install.sh", "kit/.githooks/pre-push", "kit/.uak/bin/lib/part.sh", "kit/.uak/bin/tool"], "every shell file, and no Python: %r" % parsed)
        expect(len(said) == 1 and "4 shell files" in said[0] and "my bash" in said[0], "it says how many files and by what: %r" % said)
        found, _ = b.lint(system=b.bash(b.top / "bin-bash", bad=bad))
        expect(found == [want], "the system's bash, when it is 3.2: %r" % found)
        b.docker(True)
        b.bash(b.path / "bash", bad=bad)
        found, said = b.lint()
        expect(found == [want], "the docker image: %r" % found)
        expect(len(said) == 1 and "4 shell files" in said[0] and "docker" in said[0], "said: %r" % said)
        ways.append(bad)
    b = Bench(r)
    b.bash(b.top / "good")
    expect(b.lint(UAK_BASH32=b.top / "good")[0] == [], "files that 3.2 parses: no finding")
    return "%d files, by UAK_BASH32, the system's bash and docker" % len(ways)


def no_bash32_is_said_and_fails_only_when_asked(r):
    b = Bench(r)
    found, said = b.lint()
    expect(found == [] and said == [NOT_HERE], "none: the line and rc 0: %r %r" % (found, said))
    found, said = b.lint(UAK_LINT_NEED_BASH32="1")
    expect(len(found) == 1 and " · bash32-missing · " + NOT_HERE in found[0], "asked for: a finding: %r" % found)
    expect(b.lint(UAK_LINT_NEED_BASH32="0")[0] == [], "0 is not asked for")
    # A bash that is not 3.2 is refused by name, wherever it was found: the real bash of this machine, unless it is a Mac's.
    real = r.run([r.bash, "--version"]).stdout
    if "version 3.2" not in real:
        found, said = b.lint(UAK_BASH32=r.bash)
        expect(found == [] and len(said) == 2 and said[1] == NOT_HERE and "UAK_BASH32" in said[0] and "is not bash 3.2" in said[0]
               and real.splitlines()[0] in said[0], "a bash 5 in UAK_BASH32 is refused as not 3.2: %r %r" % (found, said))
        found, said = b.lint(UAK_BASH32=r.bash, UAK_LINT_NEED_BASH32="1")
        expect(len(found) == 1 and "bash32-missing" in found[0], "and with the need it fails: %r" % found)
        found, said = b.lint(system=r.bash)
        expect(found == [] and said == [NOT_HERE], "a /bin/bash 5 is no 3.2, and no fault of anybody: %r %r" % (found, said))
    found, said = b.lint(UAK_BASH32=b.top / "nothing")
    expect(found == [] and len(said) == 2 and "UAK_BASH32" in said[0] and "cannot be run" in said[0], "a path with no program: %r %r" % (found, said))
    if WINDOWS:
        return "said (the docker stand-in cannot start on Windows)"
    # What is here and does not work is not "not here": the sentence says what happened, and the need makes it a finding.
    # `hangs`: past the bound (2 s here, 60 s in main) the lint goes on.
    for run, word in (("fails", "no such runtime"), ("hangs", "2 s"), ("empty", "did not read 4 of 4")):
        b = Bench(r)
        b.docker(True, run=run)
        b.bash(b.path / "bash")
        extra = {"DRV_SECONDS": "2"} if run == "hangs" else {}
        found, said = b.lint(**extra)
        expect(found == [] and len(said) == 1 and "not parsed" in said[0] and word in said[0] and "not here" not in said[0], "docker %s: %r %r" % (run, found, said))
        found, said = b.lint(UAK_LINT_NEED_BASH32="1", **extra)
        expect(len(found) == 1 and "bash32-missing" in found[0] and word in found[0], "docker %s, needed: %r" % (run, found))
    b = Bench(r, bad=("install.sh",))
    b.docker(True)
    b.bash(b.path / "bash", says="GNU bash, version 5.2.0", bad="install.sh")
    found, said = b.lint()
    expect(found == [] and len(said) == 1 and "5.2.0" in said[0] and "not parsed" in said[0], "an image bash:3.2 that holds another bash proves nothing: %r %r" % (found, said))
    return "said, and a finding only with UAK_LINT_NEED_BASH32=1"


def the_lint_never_uses_the_network(r):
    if WINDOWS:
        return "skipped (a stand-in script is no program that Windows starts)"
    b = Bench(r)
    b.docker(False)
    found, said = b.lint()
    calls = b.calls()
    expect(said == [NOT_HERE] and len(calls) == 1 and calls[0].startswith("docker image inspect "), "no image here: one question to the machine and nothing else: %r %r" % (calls, said))
    b.lint(UAK_LINT_NEED_BASH32="1")
    expect(len(b.calls()) == 1, "not even when it is needed: %r" % b.calls())
    b.docker(True)
    b.bash(b.path / "bash")
    b.lint()
    runs = [c for c in b.calls() if c.startswith("docker run ")]
    expect(len(runs) == 1 and len([c for c in b.calls() if c.startswith("docker ")]) == 2, "one run for all the files: %r" % b.calls())
    options = runs[0].split(" bash:3.2 ")[0] + " "
    for need in (" --rm ", " --pull never ", " --network none "):
        expect(need in options, "docker run has%s: %r" % (need, options))
    expect(re.search(r"--mount type=bind,.*,readonly ", options) and " -v " not in options and "--volume" not in options, "the repository is mounted read-only: %r" % options)
    b.bash(b.top / "mine")
    b.lint(system=b.bash(b.top / "sys"))
    expect(not [c for c in b.calls() if c.startswith("docker")], "a 3.2 of the machine: docker is not asked: %r" % b.calls())
    return "one inspect, one run with --pull never --network none"


def a_real_bash32_refuses_the_shape(r):
    path = next((p for p in (os.environ.get("UAK_BASH32"), "/bin/bash") if p and os.path.isfile(p)
                 and "version 3.2" in r.run([p, "--version"], allowed=None).stdout), None)
    if not path:
        return "skipped (no bash 3.2 on this machine outside docker, and a test starts no container)"
    b = Bench(r, bad=("kit/.uak/bin/tool",))
    found, _ = b.lint(system=path)
    expect(len(found) == 1 and found[0].startswith("kit/.uak/bin/tool · bash32-syntax · ") and "syntax error" in found[0], "%s refuses the shape: %r" % (path, found))
    return "refused by " + path


# ---- awk_tests.py --------------------------------------------------------------------------------------------------------
TOOL = "#!/usr/bin/env bash\nawk 'function f(A, n) { return n } BEGIN { %s; print n }'\n"
# The stand-in reads OTHER otherwise. Not the program of UAK-376 (`f(A, split(s, A))`): this test runs on macOS too, whose own
# awk is the one-true-awk, and there it must pass "with this machine's awk".
OTHER = "other = 1; n = 2"
RIGHT = "n = f(1, 2)"
TEST = '''import subprocess, sys
out = subprocess.run(["bash", %r], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()   # bin/tool
print("read " + out)
sys.exit(0 if out == "2" else 1)
'''


class Awk:
    """A repository with kit/.uak/bin/tool, three tests that name it and one that does not; `original-awk` is a stand-in that
    prints otherwise for OTHER and is this machine's awk for the rest."""

    def __init__(self, r, tests=None):
        expect((SCRIPTS / "awk_tests.py").is_file(), "scripts/awk_tests.py exists")
        _n[0] += 1
        self.r, self.repo, self.path = r, r.scratch / ("awk %d" % _n[0]), r.scratch / ("awk-path-%d" % _n[0])
        for name in ("awk_tests.py", "ci_select.py", "kit_lint.py"):
            script(self.repo / "scripts" / name, (SCRIPTS / name).read_text(encoding="utf-8"))
        # what ci_select.py reads: its selector, and the list of known flaky cases that kit_lint.py loads
        for rel in (".uak/bin/lib/tests.sh", ".uak/bin/lib/commands.tsv", ".uak/tests/test_ci_flaky.py"):
            script(self.repo / "kit" / rel, (REPO / "kit" / rel).read_text(encoding="utf-8"))
        self.tool("n = 2")
        body = TEST % str(self.repo / "kit/.uak/bin/tool")
        self.tests = self.repo / "kit/.uak/tests"
        shutil.copytree(str(REPO / "kit/.uak/tests/timings"), str(self.tests / "timings"))   # ci_select.py's budget counts them
        for name in ("test_one", "test_two", "test_three"):
            script(self.tests / (name + ".py"), (tests or {}).get(name, body))
            script(self.tests / "timings" / (name + ".txt"), "ci 1\nwindows 1\n")
        script(self.tests / "test_other.py", "raise SystemExit(1)\n")
        r.g(self.repo.parent, "init", "-q", "-b", "main", str(self.repo))
        for k, v in (("user.name", "t"), ("user.email", "t@example.invalid")):
            r.g(self.repo, "config", k, v)
        self.commit("base")
        r.g(self.repo, "checkout", "-q", "-b", "work")
        real = r.run([r.bash, "-c", "command -v awk"]).stdout.strip()
        script(self.path / "original-awk", "#!%s\ncase \"$*\" in *'other = 1'*) echo 0; exit 0;; esac\nexec '%s' \"$@\"\n" % (r.bash, real))

    def tool(self, program):
        script(self.repo / "kit/.uak/bin/tool", TOOL % program)

    def commit(self, message):
        self.r.g(self.repo, "add", "-A")
        self.r.g(self.repo, "commit", "-q", "-m", message)

    def run(self, *args, original=True, actions=""):
        path = os.pathsep.join(([str(self.path)] if original else []) + [os.environ["PATH"]])
        out = self.r.run([sys.executable, str(self.repo / "scripts/awk_tests.py")] + list(args), cwd=self.repo,
                         env={"PATH": path, "GITHUB_ACTIONS": actions, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}, allowed=None, timeout=120)
        expect("Traceback" not in out.stderr, "it ran: " + out.stderr[-900:])
        verdicts = {}
        for line in out.stdout.splitlines():
            m = re.match(r"(PASS|FAIL) (test_\w+)(.*)$", line)
            if m:
                expect(m.group(2) not in verdicts, "one line a file: %s" % out.stdout)
                verdicts[m.group(2)] = (m.group(1), m.group(3))
        return out.returncode, verdicts, out.stdout + out.stderr


def a_test_that_fails_on_the_other_awk_is_named(r):
    if WINDOWS:
        return "skipped (original-awk is a Debian package: awk_tests.py runs on the Linux job)"
    a = Awk(r)
    a.tool(OTHER)
    a.commit("another awk reads it otherwise")
    rc, seen, text = a.run("--base", "main")
    expect(rc == 1 and sorted(seen) == ["test_one", "test_three", "test_two"], "the three tests that name the file, not the other and not the portability set: rc %d %s" % (rc, text))
    for name, (verdict, why) in seen.items():
        expect(verdict == "FAIL" and "original-awk" in why and "passes with this machine's awk" in why, "%s is told as the awk's: %s %s" % (name, verdict, why))
    expect("read 0" in text and "kit/.uak/bin/tool" in text, "what the test printed, and the file that chose it: " + text)
    a.tool(RIGHT)
    a.commit("put right")
    rc, seen, text = a.run("--base", "main")
    expect(rc == 0 and len(seen) == 3 and {v for v, _ in seen.values()} == {"PASS"}, "put right: rc %d %s" % (rc, text))
    # A test that fails with both is not blamed on the awk; a test the branch adds or edits runs though no shell file names it.
    r.g(a.repo, "checkout", "-q", "main")
    r.g(a.repo, "checkout", "-q", "-b", "tests")
    script(a.tests / "test_other.py", "import sys\nsys.exit(1)  # edited\n")
    script(a.tests / "test_new.py", "print('new')\n")
    a.commit("tests only")
    rc, seen, text = a.run("--base", "main")
    expect(rc == 1 and sorted(seen) == ["test_new", "test_other"] and seen["test_new"][0] == "PASS", "the added and the edited: rc %d %s" % (rc, text))
    expect(seen["test_other"][0] == "FAIL" and "this machine's awk too" in seen["test_other"][1], "it fails with both: %s" % (seen["test_other"],))
    # Neither a shell file nor a test: nothing to run is said, and passes.
    r.g(a.repo, "checkout", "-q", "main")
    r.g(a.repo, "checkout", "-q", "-b", "other")
    script(a.repo / "kit/.uak/bin/lib/thing.py", "# bin/tool\n")
    a.commit("python only")
    rc, seen, text = a.run("--base", "main")
    expect(rc == 0 and not seen and "nothing to run" in text, "nothing changed that this reads: rc %d %s" % (rc, text))
    return "named, and passes put right"


def files_not_reached_fail_the_run(r):
    if WINDOWS:
        return "skipped (original-awk is a Debian package: awk_tests.py runs on the Linux job)"
    slow = "import time\n# bin/tool\ntime.sleep(40)\n"
    a = Awk(r, tests={"test_one": slow, "test_two": slow, "test_three": slow})
    a.tool(RIGHT)
    a.commit("a change")
    began = time.monotonic()
    rc, seen, text = a.run("--base", "main", "--limit", "4")
    took = time.monotonic() - began
    expect(rc == 1 and took < 30, "the limit bounds the whole run: rc %d in %.0f s %s" % (rc, took, text))
    expect(len(seen) == 1 and list(seen.values())[0][0] == "FAIL" and "4 s" in list(seen.values())[0][1], "the file that was running is a FAIL that says the limit: %s" % text)
    cut = list(seen)[0]
    left = [l for l in text.splitlines() if l.startswith("NOT REACHED")]
    expect(len(left) == 1 and all((n in left[0]) == (n != cut) for n in ("test_one", "test_two", "test_three")), "the two others are named: %s" % text)
    for bad in ("0", "-1", "x"):
        expect(a.run("--base", "main", "--limit", bad)[0] == 2, "--limit %s is refused" % bad)
    return "named (%s was cut)" % cut


def every_kind_of_shell_and_awk_file_chooses_its_tests(r):
    """Known by the folder and by the suffix or the first line, each alone: with one of them lost, a branch that changes only such
    a file runs nothing and passes. The last three are the files ci_select.py withholds: shared by every command."""
    if WINDOWS:
        return "skipped (original-awk is a Debian package: awk_tests.py runs on the Linux job)"
    kinds = (("kit/.githooks/pre-push", "#!/usr/bin/env bash\n", "pre-push", "test_hook", False),
             ("kit/.uak/bin/uak", "#!/usr/bin/env bash\n", "bin/uak", "test_cli", True),
             ("kit/.uak/bin/lib/state.awk", "", "state.awk", "test_state", True),
             ("kit/.uak/bin/lib/tx.sh", "", "tx.sh", "test_tx", True))
    a = Awk(r)
    for rel, first, word, name, _ in kinds:
        script(a.repo / rel, first + "# one\n")
        script(a.tests / (name + ".py"), "print('ran')  # %s\n" % word)
        script(a.tests / "timings" / (name + ".txt"), "ci 1\nwindows 1\n")
    a.commit("the four files and a test of each")
    r.g(a.repo, "branch", "-f", "main", "HEAD")
    for rel, first, _, name, shared in kinds:
        r.g(a.repo, "checkout", "-q", "-b", name, "main")
        script(a.repo / rel, first + "# two\n")
        a.commit("only " + rel)
        rc, seen, text = a.run("--base", "main")
        expect(rc == 0 and sorted(seen) == [name] and seen[name][0] == "PASS", "%s alone runs the test that names it: rc %d %s" % (rel, rc, text))
        told = [l for l in text.splitlines() if "left to the whole matrix" in l and rel in l]
        expect(len(told) == (1 if shared else 0), "%s: only a shared file says that more than its own tests can depend on it: %s" % (rel, text))
    return "%d kinds" % len(kinds)


def what_is_not_run_is_named_and_size_alone_is_no_failure(r):
    if WINDOWS:
        return "skipped (original-awk is a Debian package: awk_tests.py runs on the Linux job)"
    a = Awk(r)

    def timing(name, ci, windows):
        script(a.tests / "timings" / (name + ".txt"), "ci %d\nwindows %d\n" % (ci, windows))

    def left(text, word):
        return [l for l in text.splitlines() if l.startswith("awk_tests: left to the whole matrix: ") and word in l]
    script(a.tests / "test_uses.py", "import test_one\n")
    timing("test_two", 1, 3000)     # over the Windows budget of ci_select.py
    timing("test_three", 800, 1)    # it fits there, and not in this run
    a.commit("timings")
    r.g(a.repo, "branch", "-f", "main", "HEAD")
    a.tool(RIGHT)
    script(a.tests / "test_one.py", (a.tests / "test_one.py").read_text(encoding="utf-8") + "# edited\n")
    a.commit("a change of the tool and of a test that another imports")
    rc, seen, text = a.run("--base", "main")
    expect(rc == 0 and sorted(seen) == ["test_one"], "the one that fits runs, and size alone is no failure: rc %d %s" % (rc, text))
    expect(len(left(text, "kit/.uak/tests/test_one.py")) == 1 and "test helper" in left(text, "kit/.uak/tests/test_one.py")[0], "what ci_select.py withholds is named: " + text)
    expect(len(left(text, "test_two")) == 1 and "test_three" not in left(text, "test_two")[0], "a test over its budget is named: " + text)
    expect(len(left(text, "test_three")) == 1 and "900 s" in left(text, "test_three")[0], "a test that does not fit in --limit is named, with the limit: " + text)
    last = text.strip().splitlines()[-1]
    expect("1 passed" in last and "2 not run" in last, "the last line counts what was not run: " + text)
    rc, seen, text = a.run("--base", "main", "--limit", "1067")
    expect(rc == 0 and sorted(seen) == ["test_one"] and len(left(text, "test_three")) == 1, "800 s fit in 800, and not after the second of another test: rc %d %s" % (rc, text))
    # On GitHub Actions one annotation says how many and what it means; elsewhere there is none.
    expect("::warning" not in text, "no annotation outside GitHub Actions: " + text)
    rc, seen, text = a.run("--base", "main", actions="true")
    notes = [l for l in text.splitlines() if "::warning" in l]
    expect(rc == 0 and len(notes) == 1 and notes[0].startswith("::warning::") and "2 test files" in notes[0] and "not run" in notes[0] and "not checked" in notes[0], "one annotation with the count: rc %d %s" % (rc, text))
    return "named: withheld, over the budget, over the limit"


def an_edited_test_that_does_not_fit_is_named_in_the_warning(r):
    if WINDOWS:
        return "skipped (original-awk is a Debian package: awk_tests.py runs on the Linux job)"
    a = Awk(r)
    script(a.tests / "timings" / "test_three.txt", "ci 800\nwindows 1\n")
    a.commit("timings")
    r.g(a.repo, "branch", "-f", "main", "HEAD")
    a.tool(RIGHT)
    for name in ("test_one", "test_three"):
        script(a.tests / (name + ".py"), (a.tests / (name + ".py")).read_text(encoding="utf-8") + "# edited\n")
    a.commit("the tool, a short test and a long one")

    def warning(text):
        notes = [l for l in text.splitlines() if "::warning" in l]
        expect(len(notes) == 1 and notes[0].startswith("::warning::"), "one annotation: " + text)
        return notes[0]
    rc, seen, text = a.run("--base", "main", actions="true")
    expect(rc == 0 and sorted(seen) == ["test_one", "test_two"], "it does not fail the run (a branch that edits a 1066 s test could never pass) and has no verdict: rc %d %s" % (rc, text))
    note, last = warning(text), text.strip().splitlines()[-1]
    expect("1 test files" in note and "edited or added here: test_three" in note, "the annotation names it as the branch's own: " + text)
    expect("2 passed" in last and "1 not run" in last, "and it is counted: " + text)
    # Two do not fit: the branch's own is named first, though the other one is shorter and comes first by name.
    script(a.tests / "timings" / "test_another.txt", "ci 700\nwindows 1\n")
    script(a.tests / "test_another.py", "print('ran')  # bin/tool\n")
    a.commit("one more")
    r.g(a.repo, "branch", "-f", "side", "HEAD")
    r.g(a.repo, "checkout", "-q", "main")
    r.g(a.repo, "checkout", "-q", "side", "--", "kit/.uak/tests/test_another.py", "kit/.uak/tests/timings/test_another.txt")
    a.commit("main has the other one")
    r.g(a.repo, "checkout", "-q", "-b", "two")
    a.tool(RIGHT)
    script(a.tests / "test_three.py", (a.tests / "test_three.py").read_text(encoding="utf-8") + "# edited\n")
    a.commit("the tool and the long test")
    rc, seen, text = a.run("--base", "main", actions="true")
    note = warning(text)
    expect(rc == 0 and "2 test files" in note and "edited or added here: test_three" in note and 0 < note.find("test_three") < note.find("test_another"), "the branch's own first, then the others: rc %d %s" % (rc, text))
    rc, seen, text = a.run("--base", "main", "--limit", "2200")
    expect(rc == 0 and len(seen) == 4, "with a limit where they fit they run: rc %d %s" % (rc, text))
    # Only edited tests, none fits: nothing ran, said as such.
    r.g(a.repo, "checkout", "-q", "main")
    r.g(a.repo, "checkout", "-q", "-b", "tests")
    script(a.tests / "test_three.py", (a.tests / "test_three.py").read_text(encoding="utf-8") + "# edited\n")
    a.commit("only the long test")
    rc, seen, text = a.run("--base", "main", actions="true")
    last = text.strip().splitlines()[-1]
    expect(rc == 0 and not seen and "NOTHING RAN" in last and "test_three" in last and " passed" not in text and "nothing to run" not in text, "only the long one: rc %d %s" % (rc, text))
    expect("no test ran" in warning(text) and "test_three" in warning(text), "and in the annotation: " + text)
    return "first in the annotation, counted, exit 0"


def nothing_ran_never_looks_like_a_pass(r):
    """The branch changed a shell file and no test ran, for its size or because no test names it: said so, in the last line and in
    an annotation, and never as `N passed` or as nothing to run."""
    if WINDOWS:
        return "skipped (original-awk is a Debian package: awk_tests.py runs on the Linux job)"
    a = Awk(r)
    script(a.repo / "kit/.githooks/no-one-names-it", "#!/usr/bin/env bash\n")
    a.commit("a hook")
    r.g(a.repo, "branch", "-f", "main", "HEAD")
    a.tool(RIGHT)
    a.commit("the tool")
    r.g(a.repo, "checkout", "-q", "-b", "hook", "main")
    script(a.repo / "kit/.githooks/no-one-names-it", "#!/usr/bin/env bash\necho\n")
    a.commit("a hook that no test names")
    for branch, args, name in (("work", ("--limit", "1"), "kit/.uak/bin/tool"), ("hook", (), "kit/.githooks/no-one-names-it")):
        r.g(a.repo, "checkout", "-q", branch)
        for actions in ("true", ""):
            rc, seen, text = a.run("--base", "main", *args, actions=actions)
            last = [l for l in text.strip().splitlines() if not l.startswith("::")][-1]
            expect(rc == 0 and not seen and "NOTHING RAN" in last and name in last, "%s: the last line says that nothing ran, and for which file: rc %d %s" % (branch, rc, text))
            expect(" passed" not in text and "nothing to run" not in text, "%s: no word of a pass: %s" % (branch, text))
            notes = [l for l in text.splitlines() if l.startswith("::warning::")]
            expect(len(notes) == (1 if actions else 0) and all("no test ran" in n for n in notes), "%s: one annotation, on GitHub Actions only: %s" % (branch, text))
    return "for its size, and for want of a test"


def a_planned_file_that_is_not_reached_fails_by_itself(r):
    """No test is cut here, so NOT REACHED alone must fail the run: git takes longer than --limit before the first test."""
    if WINDOWS:
        return "skipped (original-awk is a Debian package: awk_tests.py runs on the Linux job)"
    a = Awk(r)
    a.tool(RIGHT)
    a.commit("a change")
    script(a.path / "git", "#!%s\ncase \"$*\" in *merge-base*) '%s' 5;; esac\nexec '%s' \"$@\"\n" % (r.bash, shutil.which("sleep"), r.git))
    rc, seen, text = a.run("--base", "main", "--limit", "4")
    lines = [l for l in text.splitlines() if l.startswith("NOT REACHED")]
    expect(rc == 1 and not seen and len(lines) == 1 and all(n in lines[0] for n in ("test_one", "test_two", "test_three")), "no PASS, no FAIL, three names, rc 1: rc %d %s" % (rc, text))
    return "rc 1"


def without_original_awk_it_says_so_and_exits_2(r):
    if WINDOWS:
        return "skipped (original-awk is a Debian package: awk_tests.py runs on the Linux job)"
    a = Awk(r)
    empty = r.scratch / "no-original"
    for name in ("git", "bash"):
        script(empty / name, "#!%s\nexec '%s' \"$@\"\n" % (r.bash, r.git if name == "git" else r.bash))
    out = r.run([sys.executable, str(a.repo / "scripts/awk_tests.py"), "--base", "main"], cwd=a.repo, env={"PATH": str(empty)}, allowed=None)
    text = out.stdout + out.stderr
    expect(out.returncode == 2 and "original-awk is not on PATH" in text and "Traceback" not in text, "rc %d %s" % (out.returncode, text))
    rc, _, text = a.run("--base", "no-such-ref")
    expect(rc not in (0, 2) and "no-such-ref" in text, "a base that git does not know fails and is named: rc %d %s" % (rc, text))
    return "exit 2"


TESTS = [a_file_bash32_cannot_parse_is_a_finding, no_bash32_is_said_and_fails_only_when_asked, the_lint_never_uses_the_network,
         a_real_bash32_refuses_the_shape, a_test_that_fails_on_the_other_awk_is_named, files_not_reached_fail_the_run,
         every_kind_of_shell_and_awk_file_chooses_its_tests, what_is_not_run_is_named_and_size_alone_is_no_failure,
         an_edited_test_that_does_not_fit_is_named_in_the_warning, nothing_ran_never_looks_like_a_pass,
         a_planned_file_that_is_not_reached_fails_by_itself, without_original_awk_it_says_so_and_exits_2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-bash32-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner) if source_repository() else "skipped (no kit source repository: scripts/ is not shipped)"
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("LINT_BASH32_AND_AWK_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
