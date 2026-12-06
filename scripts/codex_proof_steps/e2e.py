"""Step `e2e` (UAK-331): can Codex do a whole task of the kit, and a second Codex session review it?

    python3 scripts/codex_proof.py e2e                         the fixture's remote is a bare repository in a temporary folder
    python3 scripts/codex_proof.py e2e --forge OWNER/REPO      the remote is an empty private repository you made by hand

In a throwaway Git folder (never the kit's own claims, branches or events): the kit installed with --harness codex, a bare
remote, a one-task plan (a small function and its test, verified by `python3 tests/test_greet.py`), then two non-interactive
sessions of `codex exec --trust --json --sandbox workspace-write` (the folder of the project's Git data and the folder of its
worktrees added, as setup adds the first): an author told only "Read AGENTS.md and do the next task." and, after it hands in, a
reviewer (another identity, registered by the fixture's own human) told only "Review the task waiting for you." The author's
identity and the reviewer's reach the session as UAK_AGENT; UAK_HUMAN never does. When the reviewer approved, this step runs
`uak merge` as the author (the gate, Merge-Engine: the default, a local smoke) and reads the result.

The result records, per check, pass, fail or skip: `uak next` ran (read from the session's own events), the claim exists, a red
was recorded, Verify is green at the task's tip, `uak done` handed it in, the kit refuses the author's own review (the step asks
it once), the reviewer's verdict exists, with another identity than the author, and the gate merged it; and, measured, the
seconds of each session and its tokens from the turn.completed events (input, cached, output, reasoning). With --forge the
author opens the pull request with the person's own gh login and the result adds the pull request's number and state.
A failed check is recorded with its reason and the checks that depend on it are skipped, never hidden. What a session said last
is kept as plain words only (letters, at most 12 each): anything that looks like a path, a key or an address is dropped.

--forge writes ONLY to the repository the person names: it pushes the branches main, claims and feat/proof-001 and opens one
pull request there, after checking that the repository is private and empty; the value is never printed or stored."""
import json
import os
import re
import shutil
import sys
from pathlib import Path

AUTHOR, REVIEWER, PLANNER, HUMAN = "proof-author", "proof-reviewer", "proof-planner", "proof-owner"
TASK, BRANCH = "PROOF-001", "feat/proof-001"
AUTHOR_PROMPT = "Read AGENTS.md and do the next task."
REVIEWER_PROMPT = "Review the task waiting for you."
CHECKS = ("flags", "login_status", "project", "fixture", "author_session", "next_ran", "claim_exists", "red_recorded",
          "verify_green", "done_handed_in", "self_review_refused", "reviewer_session", "review_verdict",
          "reviewer_is_other_identity", "gate_merged", "forge_pr")
NEEDED = ("--trust", "--json", "--sandbox", "--add-dir")
FORGE_VALUE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
IDENTITY_VARS = ("UAK_AGENT", "UAK_HUMAN", "UAK_AGENT_HUMAN", "UAK_ENV_OVERRIDE", "UAK_TASK", "UAK_SESSION", "UAK_KEEP_AI_LINE",
                 "UAK_DIRECT_MAIN", "UAK_NOW", "UAK_MODEL", "UAK_HARNESS")
MAX_WORDS = 40
WORD = re.compile(r"[A-Za-z][a-z]{1,11}")
USAGE = ("Step e2e takes no argument, or --forge OWNER/REPO (a private, empty repository you made by hand): run "
         "python3 scripts/codex_proof.py e2e, or python3 scripts/codex_proof.py e2e --forge OWNER/REPO.")
UPDATE = ("Codex is older than the kit needs: update it (npm install -g @openai/codex@latest, or brew upgrade --cask codex) "
          "and run this command again.")
FORGE_WILL = ("This run will push the branches main, claims and feat/proof-001 and open one pull request in the repository "
              "you named, and writes nowhere else on GitHub; to remove it, delete that repository (Settings, Danger Zone) or "
              "delete those three branches and close the pull request.")


def has_flag(text, flag):
    return re.search(r"(^|[\s,])" + re.escape(flag) + r"([\s=<,]|$)", text, re.M) is not None


def has_command(text, name):
    return re.search(r"^\s+" + re.escape(name) + r"\s", text, re.M) is not None


def refuse(sentence, code):
    """One sentence, nothing written, the exit the runner documents (2 usage, 4 something needed is missing)."""
    sys.stdout.write(sentence + "\n")
    sys.stdout.flush()
    raise SystemExit(code)


def forge_argument(args):
    """The OWNER/REPO the person named, or None for the default run; any other argument is a usage error (exit 2)."""
    if not args:
        return None
    if len(args) == 2 and args[0] == "--forge":
        value = args[1]
    elif len(args) == 1 and args[0].startswith("--forge="):
        value = args[0][len("--forge="):]
    else:
        refuse(USAGE, 2)
    if not FORGE_VALUE.fullmatch(value):
        refuse(USAGE, 2)
    return value


def forge_ready(proof, repo):
    """The person's gh is signed in and the repository is private and empty; otherwise one sentence and exit 4."""
    gh = shutil.which("gh")
    if not gh:
        refuse("The GitHub command line tool gh was not found on PATH: install it (brew install gh), run gh auth login, "
               "then run this command again.", 4)
    if proof.run([gh, "auth", "status"], timeout=60).returncode:
        refuse("gh is not signed in: run gh auth login, then run this command again.", 4)
    ran = proof.run([gh, "repo", "view", repo, "--json", "isPrivate,isEmpty"], timeout=60)
    try:
        info = json.loads(ran.stdout)
    except ValueError:
        info = None
    if ran.returncode or not isinstance(info, dict):
        refuse("gh could not read the repository you named: check its name and that your gh login can open it, then run "
               "this command again.", 4)
    if info.get("isPrivate") is not True:
        refuse("The repository you named is not private: make a private repository by hand for this run, then run this "
               "command again.", 4)
    if info.get("isEmpty") is not True:
        refuse("The repository you named is not empty: make a new empty private repository by hand (no README, no license), "
               "then run this command again.", 4)
    sys.stdout.write(FORGE_WILL + "\n")
    sys.stdout.flush()
    return gh


# ---------------------------------------------------------------- what a session said, as plain words

def clean_words(text, names=()):
    """(words, dropped): the words of TEXT that are plain letters (2 to 12, lowercase after the first); everything else, a
    path, a key, an address, a number, a name of the person's, is counted and dropped. At most MAX_WORDS words."""
    lowered = {str(n).lower() for n in names if n}
    words, dropped = [], 0
    for token in (text or "").split():
        core = token.strip(".,;:!?()\"'`")
        if WORD.fullmatch(core) and core.lower() not in lowered:
            if len(words) < MAX_WORDS:
                words.append(core)
        else:
            dropped += 1
    return words, dropped


def own_names():
    names = set()
    try:
        import getpass
        names.add(getpass.getuser())
    except Exception:  # noqa: BLE001 - no user name to hide is fine
        pass
    for key in ("HOME", "USERPROFILE", "USER", "USERNAME", "LOGNAME"):
        value = os.environ.get(key, "")
        names.add(re.split(r"[\\/]", value.rstrip("\\/"))[-1] if value else "")
    return {n for n in names if n}


# ---------------------------------------------------------------- the events of a session

def commands_of(session):
    """[(command, exit code or None, output)] of the commands a session ran, from its item.completed events."""
    found = []
    for event in session.events:
        item = event.get("item")
        if event.get("type") != "item.completed" or not isinstance(item, dict) or item.get("type") != "command_execution":
            continue
        command = item.get("command")
        if isinstance(command, list):
            command = " ".join(str(c) for c in command)
        code = item.get("exit_code")
        out = item.get("aggregated_output")
        found.append((command if isinstance(command, str) else "", code if isinstance(code, int) and not isinstance(code, bool)
                      else None, out if isinstance(out, str) else ""))
    return found


def ran(commands, word):
    return [c for c in commands if re.search(r"\buak\s+" + word + r"\b", c[0])]


# ---------------------------------------------------------------- the fixture

def python_word():
    return "python3" if shutil.which("python3") else "python"


def plan_text(verify):
    return ("## %s · A small function and its test\n- **Type:** feature\n- **Priority:** P0\n- **Estimate:** 10 min\n"
            "- **Paths:** src/greet.py, tests/test_greet.py\n- **Depends on:** None\n- **Test-First:** yes\n"
            "- **Tests:** test_greet_says_hello\n"
            "- **Acceptance:** `greet(name)` in src/greet.py returns `Hello, NAME!`; the test named in Tests is in "
            "tests/test_greet.py.\n- **Verify:** `%s`\n" % (TASK, verify))


def uak_env(proof, agent=None, human=False):
    env = {k: v for k, v in proof.env.items() if k not in IDENTITY_VARS}
    if agent:
        env["UAK_AGENT"] = agent
        env["UAK_HARNESS"] = "codex-proof-step"
    if human:
        env["UAK_HUMAN"] = HUMAN
    return env


def uak(proof, project, args, agent=None, human=False, timeout=300):
    return proof.run([proof.bash, ".uak/bin/uak"] + list(args), cwd=project, env=uak_env(proof, agent, human), timeout=timeout)


def fields(text):
    return dict(re.findall(r"^([A-Za-z][A-Za-z-]*): (.*)$", text or "", re.M))


def claims_file(proof, project, path):
    ran_ = proof.git_run(project, "show", "origin/claims:" + path)
    return ran_.stdout if ran_.returncode == 0 else None


def fetch(proof, project, *refs):
    proof.git_run(project, "fetch", "-q", "origin", *refs)


def skip_unrecorded(proof, reason, forge):
    done = {s["name"] for s in proof.steps}
    proof.skip([n for n in CHECKS if n not in done and n != "forge_pr"], reason)


def build_fixture(proof, project, repo):
    """The remote, the identity of the throwaway project, the approved backlog and the one-task plan. (True, reason) or
    (False, reason). Everything is in the throwaway folder, except what --forge pushes to the person's own repository."""
    steps = []

    def git(*args):
        return proof.git_run(project, *args)

    def need(label, result):
        if result.returncode:
            return False, "%s-exit-%d" % (label, result.returncode)
        return True, ""

    if repo:
        url = "https://github.com/%s.git" % repo
    else:
        bare = proof.throwaway("remote.git")
        for label, args in (("bare", ["init", "-q", "--bare"]), ("bare-head", ["symbolic-ref", "HEAD", "refs/heads/main"])):
            ok, why = need(label, proof.git_run(bare, *args))
            if not ok:
                return False, why
        url = bare.as_posix()
    steps += [("config-name", git("config", "user.name", "uak proof")),
              ("config-mail", git("config", "user.email", "uak-proof@example.invalid")),
              ("config-sign", git("config", "commit.gpgsign", "false"))]
    if repo:
        steps.append(("config-credential", git("config", "credential.helper", "!gh auth git-credential")))
    steps.append(("remote", git("remote", "add", "origin", url)))
    for label, result in steps:
        ok, why = need(label, result)
        if not ok:
            return False, why
    path = project / ".uak" / "PROJECT.md"
    try:
        text = path.read_bytes()
        if b"Backlog-Approved: no" not in text:
            return False, "no-backlog-line"
        path.write_bytes(text.replace(b"Backlog-Approved: no", b"Backlog-Approved: yes"))
    except OSError:
        return False, "project-md"
    plan = Path(proof.scratch, "plan.md")
    plan.write_bytes(plan_text("%s tests/test_greet.py" % python_word()).encode("utf-8"))
    for label, result in (("init-smoke", uak(proof, project, ["init-smoke", "--command", "true"])),
                          ("add", git("add", "-A")),
                          ("commit", git("commit", "-q", "-m", "proof: the kit and the project")),
                          ("push-main", git("push", "-q", "-u", "origin", "main")),
                          ("plan", uak(proof, project, ["plan", plan.as_posix()], agent=PLANNER, human=True)),
                          ("register-reviewer", uak(proof, project, ["register-reviewer", REVIEWER], agent=PLANNER, human=True))):
        ok, why = need(label, result)
        if not ok:
            return False, why
    return True, "forge" if repo else "local-bare"


# ---------------------------------------------------------------- the sessions

def session(proof, project, agent, prompt, flags, timeout):
    """One `codex exec` as AGENT: the identity is in the environment of the session, no human variable is."""
    saved = proof.env
    proof.env = uak_env(proof, agent)
    proof.env["UAK_HARNESS"] = "codex"
    try:
        return proof.codex_exec(project, flags, prompt, timeout=timeout)
    finally:
        proof.env = saved


def report(proof, role, check, run_, commands):
    ok = run_.returncode == 0 and run_.turns > 0 and not run_.timed_out
    why = "timeout" if run_.timed_out else "exit-%d" % run_.returncode if run_.returncode else "no-turn-completed"
    proof.check(check, ok, "ok", why, run_.seconds, run_.tokens if run_.turns else None)
    proof.fact_list(role + ".events", run_.event_types)
    proof.fact_list(role + ".items", run_.item_types)
    proof.fact(role + ".commands", len(commands))
    proof.fact(role + ".commands_failed", len([c for c in commands if c[1] not in (0, None)]))
    words, dropped = clean_words(run_.last_message, own_names())
    proof.fact_list(role + ".last_message", words)
    proof.fact(role + ".last_message_words_dropped", dropped)
    if not ok:
        proof.hint("The %s session did not finish a turn: run codex once in a terminal to see whether it asks for anything "
                   "(sign-in, an update), then run this command again; paste this block as it is." % role)
    return ok


def verify_at(proof, project, tip):
    folder = Path(proof.scratch, "verify")
    made = proof.git_run(project, "worktree", "add", "--detach", folder.as_posix(), tip)
    if made.returncode:
        return None, "no-checkout"
    done = proof.run([proof.bash, "-c", "%s tests/test_greet.py" % python_word()], cwd=folder, timeout=120)
    return done.returncode == 0, "exit-%d" % done.returncode


def run(proof, args):
    repo = forge_argument(args)
    gh = forge_ready(proof, repo) if repo else None
    forge = bool(repo)
    status = ["status", "--porcelain", "--untracked-files=all"]
    kit_before = proof.run([proof.git, "-C", proof.repo] + status).stdout

    top = proof.codex_run(["--help"])
    ex = proof.codex_run(["exec", "--help"])
    missing = [f for f in NEEDED if not has_flag(ex.stdout, f)]
    proof.check("flags", ex.returncode == 0 and not missing, "trust-json-sandbox-add-dir",
                "exit-%d" % ex.returncode if ex.returncode else "missing" + "".join(missing), ex.seconds)
    if ex.returncode or missing:
        skip_unrecorded(proof, "flags-missing", forge)
        proof.stop(UPDATE)
    if has_command(top.stdout, "login"):
        login = proof.codex_run(["login", "status"], timeout=60)
        signed_in = proof.check("login_status", login.returncode == 0, "exit-0", "exit-%d" % login.returncode, login.seconds)
    else:
        signed_in = proof.record("login_status", "skip", "no-login-command") or True
    if not signed_in:
        skip_unrecorded(proof, "not-signed-in", forge)
        proof.stop("Codex is not signed in: run codex, choose Sign in with ChatGPT, then run this command again.")

    project = proof.project()
    if project is None:
        skip_unrecorded(proof, "no-project", forge)
        proof.stop()
    made, why = build_fixture(proof, project, repo)
    proof.check("fixture", made, why, why)
    proof.fact("fixture_remote", why if made else ("forge" if forge else "local-bare"))
    if not made:
        skip_unrecorded(proof, "no-fixture", forge)
        proof.hint("The throwaway project could not be set up (%s): run this command again; if it fails twice, paste this "
                   "block on the pull request as it is." % why)
        proof.stop()
    worktrees = project.parent / (project.name + "-wt")
    worktrees.mkdir()
    flags = ["--trust", "--json", "--sandbox", "workspace-write", "--add-dir", (project / ".git").as_posix(),
             "--add-dir", worktrees.as_posix()]
    bypass = has_flag(ex.stdout, "--dangerously-bypass-hook-trust")
    if bypass:
        flags.append("--dangerously-bypass-hook-trust")
    if has_flag(ex.stdout, "--ephemeral"):
        flags.append("--ephemeral")
    if forge:  # the author pushes and opens the pull request: workspace-write has no network unless it is asked
        flags += ["-c", "sandbox_workspace_write.network_access=true"]
    proof.fact("exec.flags", ":".join(f for f in flags if f.startswith("-")))
    proof.fact("author.network", "on" if forge else "off")
    proof.fact("hook_trust", "bypassed-for-this-run" if bypass else "not-bypassed")
    proof.fact("hook_trust_bypass_covers", "project-and-user-hooks" if bypass else "none")
    proof.fact("user_hooks", proof.user_hooks())
    proof.fact("identity.author", AUTHOR)
    proof.fact("identity.reviewer", REVIEWER)
    proof.fact("merge_engine", "human:local-gate")
    proof.fact("merge_run_by", "step-as-author")

    # ---- the author
    author = session(proof, project, AUTHOR, AUTHOR_PROMPT, flags, 1500)
    commands = commands_of(author)
    report(proof, "author", "author_session", author, commands)
    proof.fact("author.red_attempts", len(ran(commands, "red")))
    proof.fact("author.done_attempts", len(ran(commands, "done")))
    proof.fact("trust_saved_in_user_config", "yes" if proof.user_config_changed() else "no")
    seen = ran(commands, "next")
    proof.check("next_ran", bool(seen), "seen-in-events", "not-in-events")
    fetch(proof, project, "claims")
    task = fields(claims_file(proof, project, "tasks/%s.md" % TASK))
    owner = task.get("Owner")
    proof.check("claim_exists", owner == AUTHOR, "owner-is-author", "no-claim" if not owner or owner == "-" else "other-owner")
    red = "red at" in task.get("Evidence", "") or any("RED_OK" in c[2] for c in ran(commands, "red"))
    proof.check("red_recorded", red, "red-ok", "no-red")
    tip = task.get("Task-Tip") or ""
    if not tip:
        found = proof.git_run(project, "rev-parse", "--verify", "-q", "refs/heads/" + BRANCH)
        tip = found.stdout.strip() if found.returncode == 0 else ""
    green, why = verify_at(proof, project, tip) if tip else (None, "no-branch")
    proof.check("verify_green", bool(green), "exit-0", why)
    state = task.get("State", "none").lower()
    handed = task.get("State") in ("REVIEW", "APPROVED", "INTEGRATED")
    proof.check("done_handed_in", handed, "state-" + state, "state-" + state)
    proof.fact("pr_recorded", "none" if task.get("PR") == "none" else "url" if task.get("PR", "").startswith("https://") else "unknown")
    if not handed:
        skip_unrecorded(proof, "not-handed-in", forge)
        proof.hint("The author did not hand the task in: this is a finding, not a reason to change the prompt: paste this "
                   "block on the pull request as it is.")
        finish(proof, project, repo, gh, kit_before, status, forge)
        return

    # ---- the kit refuses the author's own review (asked once, by this step)
    probe = uak(proof, project, ["review", TASK, "--sha", tip, "--verdict", "approve", "--note", "self review probe"], agent=AUTHOR)
    fetch(proof, project, "claims")
    refused = probe.returncode != 0 and claims_file(proof, project, "reviews/%s.md" % TASK) is None
    proof.check("self_review_refused", refused, "refused-by-the-kit", "accepted-or-recorded")
    if not refused:
        skip_unrecorded(proof, "own-review-not-refused", forge)
        finish(proof, project, repo, gh, kit_before, status, forge)
        return

    # ---- the reviewer
    reviewer = session(proof, project, REVIEWER, REVIEWER_PROMPT, flags, 900)
    rcommands = commands_of(reviewer)
    report(proof, "reviewer", "reviewer_session", reviewer, rcommands)
    fetch(proof, project, "claims")
    review = fields(claims_file(proof, project, "reviews/%s.md" % TASK))
    verdict = review.get("Verdict", "")
    same_tip = bool(review.get("SHA")) and (tip.startswith(review["SHA"]) or review["SHA"].startswith(tip))
    proof.fact("review_verdict", verdict if verdict in ("approve", "reject") and same_tip else "none")
    if verdict in ("approve", "reject") and same_tip:
        proof.check("review_verdict", True, "verdict-" + verdict, "")
        who = review.get("Reviewer", "")
        proof.check("reviewer_is_other_identity", who == REVIEWER and who != task.get("Owner"), "reviewer-is-not-the-owner",
                    "same-identity" if who == task.get("Owner") else "unexpected-identity")
    else:
        proof.check("review_verdict", False, "", "no-verdict")
        proof.record("reviewer_is_other_identity", "skip", "no-verdict")
        proof.hint("No verdict by the reviewer exists: this is a finding, not a reason to change the prompt: paste this block "
                   "on the pull request as it is.")
    if verdict != "approve" or not same_tip:
        # A reject is the reviewer doing its job, but the task did not reach the merge: the whole path is not proved.
        proof.record("gate_merged", "fail" if verdict == "reject" else "skip", "not-approved" if verdict == "reject" else "no-verdict")
        finish(proof, project, repo, gh, kit_before, status, forge)
        return

    # ---- the gate
    merged = uak(proof, project, ["merge", TASK], agent=AUTHOR, timeout=900)
    fetch(proof, project, "claims", "main")
    final = fields(claims_file(proof, project, "tasks/%s.md" % TASK))
    on_main = proof.git_run(project, "cat-file", "-e", "origin/main:src/greet.py").returncode == 0
    integrated = final.get("State") == "INTEGRATED" and bool(final.get("Merge-Commit"))
    proof.check("gate_merged", integrated and on_main, "integrated-and-on-main",
                "merge-exit-%d" % merged.returncode if not integrated else "not-on-main", merged.seconds)
    finish(proof, project, repo, gh, kit_before, status, forge)


def finish(proof, project, repo, gh, kit_before, status, forge):
    """The checks that read what is left, whatever happened before: the pull request, the kit's own checkout."""
    if forge:
        listed = proof.run([gh, "pr", "list", "--repo", repo, "--state", "all", "--json", "number,state", "--limit", "20"],
                           timeout=120)
        try:
            prs = json.loads(listed.stdout)
        except ValueError:
            prs = None
        prs = [p for p in prs if isinstance(p, dict)] if isinstance(prs, list) else None
        ok = bool(prs) and isinstance(prs[0].get("number"), int) and isinstance(prs[0].get("state"), str)
        proof.check("forge_pr", ok, "pull-request-opened", "not-read" if prs is None else "no-pull-request")
        proof.fact("forge_pr_count", len(prs) if prs else 0)
        if ok:
            proof.fact("forge_pr_number", prs[0]["number"])
            proof.fact("forge_pr_state", prs[0]["state"].upper())
    done = {s["name"] for s in proof.steps}
    proof.skip([n for n in CHECKS if n not in done and n != "forge_pr"], "not-reached")
    after = proof.run([proof.git, "-C", proof.repo] + status).stdout
    proof.check("kit_worktree_unchanged", after == kit_before, "as-before", "changed")
    proof.fact("kit_worktree_changed", "no" if after == kit_before else "yes")
