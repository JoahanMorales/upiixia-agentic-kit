"""UAK-333. Run the commands in the guide, including the terminal equivalent of the first claim.

Use the installed CLI to read the project's MCP configuration. Trust is a fixture in a fresh
CODEX_HOME. Approving hooks in the UI and invoking the interactive skill are human steps.
"""
import json
import re


# Treat the document as data. Check the complete sequence before running any of it. Only plain
# arguments are allowed. No shell eval, expansion of a reader's HOME, or execution of prose.
LINES = (
    ("install", r"bash ~/\.uak-kit/install\.sh --mode marathon --harness codex \."),
    ("doctor", r"bash \.uak/bin/doctor"),
    ("mcp", r"codex mcp list --json"),
    ("next", r"bash \.uak/bin/uak next"),
    ("claim", r"bash \.uak/bin/wt new APP-001"),
)
LABELS = {"main", "origin", "$uak-setup", "$uak-plan", "$uak-start"}
AGENT = "quickstart-author"


def commands(guide):
    begin, end = ("<!-- uak-region:%s codex-quickstart -->" % side for side in ("begin", "end"))
    if guide.count(begin) != 1 or guide.count(end) != 1:
        raise ValueError("region")
    body, sep, _ = guide.split(begin)[1].partition(end)
    if not sep or re.search(r"```|~~~|<!--|^(?: {4}| *\t)|<(?:code|pre)\b", body, re.I | re.M):
        raise ValueError("format")
    spans = re.findall(r"`([^`\n]+)`", body)
    lines = [s for s in spans if s not in LABELS]
    if len(lines) != len(LINES) or body.count("`") != 2 * len(spans):
        raise ValueError("lines")
    result = []
    for (name, syntax), line in zip(LINES, lines):
        if not re.fullmatch(syntax, line):
            raise ValueError(name)
        result.append((name, line))
    return result


def isolated_env(proof, home):
    keys = ("PATH SHELL TERM LANG LC_ALL LC_CTYPE TZ TMPDIR TEMP TMP PYENV_ROOT SYSTEMROOT SYSTEMDRIVE "
            "COMSPEC PATHEXT WINDIR PROGRAMFILES PROGRAMFILES(X86) PROGRAMW6432 PROGRAMDATA OS "
            "PROCESSOR_ARCHITECTURE NUMBER_OF_PROCESSORS").split()
    env = {k: proof.env[k] for k in keys if k in proof.env}
    env.update(HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(home / ".codex"),
               GH_CONFIG_DIR=str(home / "gh"), GIT_CONFIG_GLOBAL=str(home / ".gitconfig"),
               GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="file",
               UAK_KIT_URL=str(home / "offline"), UAK_EXTERNAL_SKILLS="off")
    return env


class FixtureError(Exception):
    """A fixed diagnostic code, safe to include in the report."""


def git(proof, folder, *args):
    ran = proof.git_run(folder, *args)
    if ran.returncode:
        raise FixtureError("git-" + args[0])
    return ran.stdout


def new_project(proof, project, bare):
    git(proof, bare, "init", "-q", "--bare")
    git(proof, bare, "symbolic-ref", "HEAD", "refs/heads/main")
    git(proof, project, "init", "-q")
    git(proof, project, "symbolic-ref", "HEAD", "refs/heads/main")
    git(proof, project, "config", "user.name", "Quick Start")
    git(proof, project, "config", "user.email", "quickstart@example.invalid")
    git(proof, project, "remote", "add", "origin", bare.as_posix())
    git(proof, project, "commit", "-qm", "Initial project", "--allow-empty")
    git(proof, project, "push", "-qu", "origin", "main")


def publish_plan(proof, project):
    """Stand in for the person approving one task in the disposable marathon project."""
    # Publish the install before the first task activates the main-branch guard.
    git(proof, project, "add", "-A")
    git(proof, project, "commit", "-qm", "Install the kit")
    folder = project / ".uak"
    path = folder / "PROJECT.md"
    before = path.read_bytes()
    if b"Backlog-Approved: no" not in before or b"Plan-Channel: main" not in before:
        raise FixtureError("plan-template")
    path.write_bytes(before.replace(b"Backlog-Approved: no", b"Backlog-Approved: yes"))
    (folder / "TASKS.md").write_bytes((
        "## APP-001 · Greet a reader\n- **Priority:** P0\n- **Paths:** src/greet.py, tests/test_greet.py\n"
        "- **Depends on:** None\n- **Tests:** test_greeting\n- **Acceptance:** Say hello to the reader.\n"
        "- **Verify:** `python3 tests/test_greet.py`\n").encode("utf-8"))
    git(proof, project, "add", ".uak/PROJECT.md", ".uak/TASKS.md")
    git(proof, project, "commit", "-qm", "Approve the plan")
    git(proof, project, "push", "-q", "origin", "main")


def claimed(proof, bare, task):
    for folder in ("claims", "tasks"):
        record = git(proof, bare, "show", "claims:%s/%s.md" % (folder, task))
        fields = dict(re.findall(r"^([A-Za-z-]+): (.*)$", record, re.M))
        if (fields.get("State") != "CLAIMED" or fields.get("Owner") != AGENT
                or fields.get("ID") != task or fields.get("Branch") != "feat/" + task.lower()):
            return False
    return True


def verify(proof, name, ran, bare, task):
    if ran.returncode or ran.timed_out:
        return False, "timeout" if ran.timed_out else "exit-%d" % ran.returncode
    if name == "doctor":
        good = ("DOCTOR PASS" in ran.stdout and "Codex trusts this project" in ran.stdout
                and not re.search(r"^FAIL\b", ran.stdout, re.M))
        return good, "trusted-no-fail" if good else "doctor-not-ready"
    if name == "mcp":
        servers = json.loads(ran.stdout)
        good = isinstance(servers, list) and any(isinstance(s, dict) and s.get("name") == "uak"
                                                and s.get("enabled") is True for s in servers)
        return good, "uak-enabled" if good else "uak-not-enabled"
    if name == "next":
        good = re.search(r"^%s \| AVAILABLE \|" % re.escape(task), ran.stdout, re.M)
        return bool(good), "first-task" if good else "no-first-task"
    if name == "claim":
        good = claimed(proof, bare, task)
        return good, "claimed-in-origin" if good else "missing-claim"
    return True, "installed"


def run(proof, args):
    if args:
        proof.record("usage", "fail", "unexpected-arguments")
        proof.stop("Run python3 scripts/codex_proof.py quickstart without extra arguments.")
    try:
        lines = commands((proof.repo / "docs/GUIDE.md").read_text(encoding="utf-8"))
    except (ValueError, OSError):
        proof.record("guide", "fail", "unexpected-guide")
        proof.stop("Check the commands under With Codex in docs/GUIDE.md.")
    home, project, bare = (proof.throwaway(p) for p in ("home", "project", "origin.git"))
    original = proof.env
    try:
        proof.env = isolated_env(proof, home)
        exercise(proof, lines, home, project, bare)
    finally:
        proof.env = original


def exercise(proof, lines, home, project, bare):
    task = lines[-1][1].split()[-1]
    proof.fact("hook_approval", "manual")
    proof.fact("first_claim", "terminal")
    try:
        new_project(proof, project, bare)
    except FixtureError as exc:
        proof.record("project", "fail", str(exc))
        proof.skip([name for name, _ in lines], "no-project")
        proof.stop("Check that Git can create a local repository.")
    for i, (name, line) in enumerate(lines):
        argv = line.split()
        argv[0] = proof.codex if argv[0] == "codex" else proof.bash
        seconds = 0.0
        try:
            if name == "install":
                # The clone named in the guide is the checkout whose commit the runner reports.
                argv[1] = (proof.repo / argv[1].split("/")[-1]).as_posix()
            if name == "doctor":
                config = home / ".codex" / "config.toml"
                config.parent.mkdir(exist_ok=True)
                key = json.dumps(str(project), ensure_ascii=False)
                config.write_bytes(('[projects.%s]\ntrust_level = "trusted"\n' % key).encode("utf-8"))
            if name == "next":
                publish_plan(proof, project)
                proof.env.update(UAK_AGENT=AGENT, UAK_HARNESS="codex")
            ran = proof.run(argv, cwd=project, timeout=180)
            seconds = ran.seconds
            ok, reason = verify(proof, name, ran, bare, task)
        except FixtureError as exc:
            ok, reason = False, str(exc)
        except (ValueError, OSError) as exc:
            ok, reason = False, "fixture-" + type(exc).__name__
        proof.record(name, "pass" if ok else "fail", reason, seconds)
        if not ok:
            proof.skip([key for key, _ in lines[i + 1:]], "earlier-failure")
            proof.stop("Check the failed quick start step and run the proof again.")
