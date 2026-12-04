#!/usr/bin/env python3
"""UAK-275: a task worktree keeps its agent's harness and model, and "No identity" says the fix.
  wt_new_records_the_harness_and_model_once       UAK_HARNESS/UAK_MODEL on `wt new` (its claim runs in the new worktree)
                                                  are kept in that worktree's git folder; a later value never replaces them;
                                                  the main checkout gets no file
  a_bare_command_runs_as_the_worktrees_agent      later commands there with no variable run as the agent, with the kept
                                                  harness and model, and hear no "not recorded" line
  the_environment_overrides_the_recorded_values   a variable wins for the command it is set on and changes no kept file; for
                                                  UAK_AGENT the old rule stays: .uak-env beats an inherited export, and
                                                  UAK_ENV_OVERRIDE=1 keeps the export
  two_worktrees_keep_their_own_identity           two worktrees of two agents never mix
  the_main_checkout_is_refused_with_the_fix       no identity in the main checkout, a worktree with no .uak-env and a
                                                  detached review checkout: refused as before (first words, exit 2,
                                                  no-identity), each with the command that fixes it there; the main checkout
                                                  is never written to
  no_file_grants_uak_human                        UAK_HUMAN in .uak-env or in a git folder file grants nothing: allow and
                                                  plan are still refused
  a_planted_value_is_refused_and_shown_cleaned    a kept or planted value passes the same allow-list as a variable: a control
                                                  character or a secret-looking value is not used (nor kept), and is shown
                                                  cleaned (a secret is never echoed)
Why (2026-12-03): agents wrote UAK_AGENT=… UAK_HARNESS=… UAK_MODEL=… on every command and forgot parts of it; the black
boxes of 19 repositories hold dozens of "No identity" refusals. Real Git, local bare remotes.
Run: python3 kit/.uak/tests/test_worktree_identity.py [--case NAME]."""
import argparse
import concurrent.futures
import json
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config

# The caller's own session (an agent running this suite in its task worktree) must not reach the fixtures.
BARE = {"UAK_AGENT": "", "UAK_HUMAN": "", "UAK_HARNESS": "", "UAK_MODEL": "", "UAK_REMOTE": "origin", "UAK_SESSION": "",
        "UAK_TASK": "", "UAK_AGENT_HUMAN": "", "UAK_ENV_OVERRIDE": ""}


def fixture(r, name, **kw):
    f = r.fixture(name, count=1, **kw)
    config(f)
    r.g(f.clones[0], "config", "--unset-all", "uak.agent", allowed=(0, 5))
    return f


def wt_new(f, task, agent, **env):
    """`wt new TASK --agent AGENT` from the main checkout (the fixture's clone); returns the new worktree."""
    out = f.r.run([f.r.bash, ".uak/bin/wt", "new", task, "--agent", agent], cwd=f.clones[0],
                  env={**BARE, "UAK_NOW": "1000100", **env}, allowed=None)
    text = out.stdout + out.stderr
    m = re.search(r"WT_READY: .* worktree (.+)$", out.stdout, re.M)
    expect(out.returncode == 0 and m, "wt new %s: rc %d %s" % (task, out.returncode, text[-1500:]))
    return Path(m.group(1).strip()), out


def uak(f, cwd, *args, now=1000200, json_out=False, **env):
    cmd = [f.r.bash, ".uak/bin/uak"] + (["--json"] if json_out else []) + list(map(str, args))
    return f.r.run(cmd, cwd=cwd, env={**BARE, "UAK_NOW": str(now), **env}, allowed=None)


def gitdir(f, path):
    return Path(f.r.g(path, "rev-parse", "--absolute-git-dir").stdout.strip())


def kept(f, path):
    gd = gitdir(f, path)
    return tuple((gd / n).read_text(encoding="utf-8") if (gd / n).exists() else None for n in ("uak-harness", "uak-model"))


def event(f, task, text):
    """The worklog line of the event whose text is TEXT."""
    lines = [l for l in f.show(f.worklog(task)).splitlines() if "| " + text + " |" in l]
    expect(len(lines) == 1, "one event %r: %s" % (text, f.show(f.worklog(task))[-600:]))
    return lines[0]


def told(res):
    return [l for l in res.stderr.splitlines() if "not recorded: events say unknown" in l]


def code_of(res):
    return res.returncode, json.loads(res.stdout.strip().splitlines()[-1]).get("code")


def main_files(f):
    gd = f.clones[0] / ".git"
    return [n for n in ("uak-harness", "uak-model") if (gd / n).exists()]


def wt_new_records_the_harness_and_model_once(r):
    f = fixture(r, "wi-once")
    wt, out = wt_new(f, "HACK-001", "ana-1", UAK_HARNESS="harness-a", UAK_MODEL="model-a")
    expect(kept(f, wt) == ("harness-a\n", "model-a\n"), "kept in the worktree's git folder: %s" % (kept(f, wt),))
    claim = [l for l in f.show(f.worklog("HACK-001")).splitlines() if "| ana-1 |" in l]
    expect(claim and "Harness: harness-a | Model: model-a" in claim[0], "the claim's event: %s" % claim)
    expect(not told(out), "nothing missing, nothing said: " + out.stderr)
    # a later value is used for its command and never replaces what is kept
    res = uak(f, wt, "log", "HACK-001", "later values", UAK_HARNESS="harness-b", UAK_MODEL="model-b")
    expect(res.returncode == 0, "log: " + res.stdout + res.stderr)
    expect("Harness: harness-b | Model: model-b" in event(f, "HACK-001", "later values"), "the variables, for that command")
    expect(kept(f, wt) == ("harness-a\n", "model-a\n"), "kept values are not replaced: %s" % (kept(f, wt),))
    # the main checkout keeps nothing, even with the variables on a command run there
    expect(main_files(f) == [], "the main checkout got a file: %s" % main_files(f))
    res = uak(f, f.clones[0], "inbox", UAK_AGENT="ana-1", UAK_HARNESS="harness-m", UAK_MODEL="model-m")
    expect(res.returncode == 0 and main_files(f) == [], "nothing written in the main checkout: %s %s" % (main_files(f), res.stderr))
    # only one of the two given: only that one is kept, the other is still free for a later command
    f2 = fixture(r, "wi-half")
    wt2, _ = wt_new(f2, "HACK-001", "bo-2", UAK_HARNESS="harness-h")
    expect(kept(f2, wt2) == ("harness-h\n", None), "harness only: %s" % (kept(f2, wt2),))
    uak(f2, wt2, "log", "HACK-001", "model now", UAK_MODEL="model-h")
    expect(kept(f2, wt2) == ("harness-h\n", "model-h\n"), "the model given later is kept: %s" % (kept(f2, wt2),))
    return "kept once, never replaced, none in the main checkout"


def a_bare_command_runs_as_the_worktrees_agent(r):
    f = fixture(r, "wi-bare")
    wt, _ = wt_new(f, "HACK-001", "ana-1", UAK_HARNESS="harness-a", UAK_MODEL="model-a")
    res = uak(f, wt, "log", "HACK-001", "no prefix")
    expect(res.returncode == 0, "a bare command in the task worktree: " + res.stdout + res.stderr)
    line = event(f, "HACK-001", "no prefix")
    expect("| ana-1 |" in line and "Harness: harness-a | Model: model-a" in line, "as the agent, with what is kept: " + line)
    expect(not told(res), "nothing is missing: " + res.stderr)
    inbox = uak(f, wt, "inbox")
    expect(inbox.returncode == 0, "inbox with no prefix: " + inbox.stdout + inbox.stderr)
    blob = "\n".join(l for l in f.show("tasks/HACK-001.md").splitlines() if l.startswith("Participants: "))
    expect("author ana-1 (model-a)" in blob, "the participant record: " + blob)
    # before this task, a worktree whose session the harness did not start recorded nothing: unknown, and said so
    f2 = fixture(r, "wi-bare-none")
    wt2, _ = wt_new(f2, "HACK-001", "ana-1")
    res = uak(f2, wt2, "log", "HACK-001", "none given")
    expect("Harness: unknown | Model: unknown" in event(f2, "HACK-001", "none given"), "nothing given, nothing kept")
    expect(kept(f2, wt2) == (None, None), "no file without a value: %s" % (kept(f2, wt2),))
    return "ana-1 with harness-a and model-a, no prefix"


def the_environment_overrides_the_recorded_values(r):
    f = fixture(r, "wi-env")
    wt, _ = wt_new(f, "HACK-001", "ana-1", UAK_HARNESS="harness-a", UAK_MODEL="model-a")
    res = uak(f, wt, "log", "HACK-001", "env wins", UAK_HARNESS="harness-x", UAK_MODEL="model-x")
    expect("Harness: harness-x | Model: model-x" in event(f, "HACK-001", "env wins"), "the variables win")
    expect(kept(f, wt) == ("harness-a\n", "model-a\n"), "and change no kept file: %s" % (kept(f, wt),))
    uak(f, wt, "log", "HACK-001", "back to kept")
    expect("Harness: harness-a | Model: model-a" in event(f, "HACK-001", "back to kept"), "the next bare command: the kept ones")
    # the session hook, started by a harness there, still writes its files (its own rule, unchanged)
    payload = f.base / "payload.json"  # on stdin from a file: Windows strips the quotes of a JSON argument
    payload.write_text('{"session_id":"s1","model":"model-hook"}', encoding="utf-8")
    r.run([r.bash, "-c", 'bash .uak/bin/hook session-start < "$1" >/dev/null 2>&1; true', "x", payload.as_posix()],
          cwd=wt, env={**BARE, "UAK_HARNESS": "harness-hook"})
    expect(kept(f, wt) == ("harness-hook\n", "model-hook\n"), "the hook writes as before: %s" % (kept(f, wt),))
    # UAK_AGENT: .uak-env wins over an inherited export (said), and UAK_ENV_OVERRIDE=1 keeps the export
    res = uak(f, wt, "log", "HACK-001", "export ignored", UAK_AGENT="lead-1")
    expect(res.returncode == 0 and "| ana-1 |" in event(f, "HACK-001", "export ignored"), "the worktree's agent: " + res.stderr)
    expect("using UAK_AGENT=ana-1 from .uak-env (the shell had lead-1)" in res.stderr, "said: " + res.stderr)
    res = uak(f, wt, "log", "HACK-001", "export kept", UAK_AGENT="lead-1", UAK_ENV_OVERRIDE="1")
    expect(res.returncode == 3 and "belongs to ana-1" in res.stdout + res.stderr and "from .uak-env" not in res.stderr,
           "the export is kept, and lead-1 owns nothing: " + res.stdout + res.stderr)
    return "variables win per command; .uak-env rule unchanged"


def two_worktrees_keep_their_own_identity(r):
    f = fixture(r, "wi-two", paths={"HACK-001": "src/one.txt", "HACK-002": "src/two.txt"})
    a, _ = wt_new(f, "HACK-001", "ana-1", UAK_HARNESS="harness-a", UAK_MODEL="model-a")
    b, _ = wt_new(f, "HACK-002", "bo-2", UAK_HARNESS="harness-b", UAK_MODEL="model-b")
    expect(gitdir(f, a) != gitdir(f, b), "two git folders")
    uak(f, a, "log", "HACK-001", "from a")
    uak(f, b, "log", "HACK-002", "from b")
    la, lb = event(f, "HACK-001", "from a"), event(f, "HACK-002", "from b")
    expect("| ana-1 |" in la and "Harness: harness-a | Model: model-a" in la, "worktree a: " + la)
    expect("| bo-2 |" in lb and "Harness: harness-b | Model: model-b" in lb, "worktree b: " + lb)
    expect(main_files(f) == [], "the shared main checkout keeps none: %s" % main_files(f))
    res = uak(f, f.clones[0], "inbox")
    expect(res.returncode == 2 and "No identity." in res.stderr, "the main checkout is nobody's: " + res.stderr)
    return "ana-1/harness-a/model-a and bo-2/harness-b/model-b"


def the_main_checkout_is_refused_with_the_fix(r):
    f = fixture(r, "wi-main")
    fix = "UAK_AGENT=NAME bash .uak/bin/uak log ..."
    # the main checkout (shared): the prefix, or the same command from the agent's task worktree
    res = uak(f, f.clones[0], "log", "HACK-001", "x")
    text = res.stderr
    expect(res.returncode == 2 and text.startswith("ERROR: No identity."), "first words and exit code: " + text)
    expect(fix in text and "main checkout" in text and "task worktree" in text, "where, and the fix: " + text)
    expect(code_of(uak(f, f.clones[0], "log", "HACK-001", "x", json_out=True)) == (2, "no-identity"), "the code stays")
    # with the variables it runs, and the main checkout keeps no file
    ok = uak(f, f.clones[0], "inbox", UAK_AGENT="ana-1", UAK_HARNESS="harness-m", UAK_MODEL="model-m")
    expect(ok.returncode == 0 and main_files(f) == [], "runs, keeps nothing: %s %s" % (main_files(f), ok.stderr))
    # a worktree with no .uak-env (made by hand): the prefix, and that wt new writes the file
    res = uak(f, f.worktrees[0], "log", "HACK-001", "x")
    text = res.stderr
    expect(res.returncode == 2 and text.startswith("ERROR: No identity.") and fix in text, "plain worktree: " + text)
    expect("no .uak-env" in text and "wt new" in text, "says wt new writes .uak-env: " + text)
    expect(kept(f, f.worktrees[0]) == (None, None), "nothing kept there")
    # a detached review checkout: the prefix or the task worktree
    review = f.base / "review-1"
    r.g(f.clones[0], "worktree", "add", "--detach", review, "main")
    res = uak(f, review, "log", "HACK-001", "x")
    text = res.stderr
    expect(res.returncode == 2 and text.startswith("ERROR: No identity.") and fix in text, "review checkout: " + text)
    expect("review checkout" in text and "task worktree" in text and "wt new" not in text, "review checkout, the fix there: " + text)
    # a review checkout given the variables keeps nothing either
    uak(f, review, "inbox", UAK_AGENT="rev-1", UAK_HARNESS="harness-r", UAK_MODEL="model-r")
    expect(kept(f, review) == (None, None), "a review checkout keeps nothing: %s" % (kept(f, review),))
    return "refused, each with its fix"


def no_file_grants_uak_human(r):
    f = fixture(r, "wi-human")
    wt, _ = wt_new(f, "HACK-001", "ana-1", UAK_HARNESS="harness-a", UAK_MODEL="model-a")
    env_file = wt / ".uak-env"
    env_file.write_text(env_file.read_text(encoding="utf-8") + "UAK_HUMAN=boss\n", encoding="utf-8")
    gd = gitdir(f, wt)
    (gd / "uak-human").write_text("boss\n", encoding="utf-8")
    plan = f.base / "plan.md"
    plan.write_text("## HACK-009 · planted\n\n- **Priority:** P1\n- **Paths:** src/nine.txt\n- **Depends on:** None\n"
                    "- **Acceptance:** x\n- **Verify:** true\n", encoding="utf-8")
    for agent_env in ({}, {"UAK_AGENT": "boss"}):
        res = uak(f, wt, "allow", "HACK-001", "--reason", "planted", **agent_env)
        expect(res.returncode == 3 and "allow is a human decision" in res.stderr, "allow refused: %s %s" % (res.returncode, res.stderr))
        res = uak(f, wt, "plan", str(plan), **agent_env)
        expect(res.returncode == 2 and "needs UAK_HUMAN" in res.stderr, "plan refused: %s %s" % (res.returncode, res.stderr))
    # .uak-env naming the human as its agent: still an agent, not a human
    env_file.write_text("UAK_AGENT=boss\nUAK_HUMAN=boss\nUAK_TASK=HACK-001\n", encoding="utf-8")
    res = uak(f, wt, "allow", "HACK-001", "--reason", "planted")
    expect(res.returncode == 3 and "allow is a human decision" in res.stderr, "a .uak-env agent named like the human: " + res.stderr)
    # a git folder file that tries to set it: not a harness, and grants nothing
    (gd / "uak-harness").write_text("UAK_HUMAN=boss\n", encoding="utf-8")
    res = uak(f, wt, "allow", "HACK-001", "--reason", "planted", UAK_AGENT="ana-1", UAK_ENV_OVERRIDE="1")
    expect(res.returncode == 3 and "allow is a human decision" in res.stderr, "allow with a planted harness: " + res.stderr)
    # the control: an explicit UAK_HUMAN in the shell is what grants it
    ok = uak(f, wt, "allow", "HACK-001", "--reason", "real human", UAK_HUMAN="boss", UAK_AGENT="", UAK_ENV_OVERRIDE="1")
    expect(ok.returncode == 0, "UAK_HUMAN in the shell still works: " + ok.stdout + ok.stderr)
    return "allow and plan refused"


def a_planted_value_is_refused_and_shown_cleaned(r):
    f = fixture(r, "wi-planted")
    wt, _ = wt_new(f, "HACK-001", "ana-1")
    gd = gitdir(f, wt)
    # a control character in a kept model: not used, said with the value cleaned and where it came from
    (gd / "uak-harness").write_text("harness-a\n", encoding="utf-8")
    (gd / "uak-model").write_bytes(b"mo\x1b[2Jdel\r\n")  # CRLF, as Windows writes it: the CR is no character of the value
    for told_file in gd.glob("uak-told-*"):  # the claim of wt new (nothing given) already said it once
        told_file.unlink()
    res = uak(f, wt, "log", "HACK-001", "planted escape")
    expect(res.returncode == 0, "nothing refused: " + res.stderr)
    expect("Harness: harness-a | Model: unknown" in event(f, "HACK-001", "planted escape"), "the planted model is not used")
    line = told(res)
    expect(len(line) == 1 and '"mo??2Jdel"' in line[0] and "uak-model" in line[0], "shown cleaned, with its file: " + res.stderr)
    expect("\x1b" not in res.stderr + res.stdout, "the control character is never printed")
    # a secret-looking kept value: not used, never echoed
    token = "sk" + "-" + "Ab3" * 9
    (gd / "uak-model").write_text(token + "\n", encoding="utf-8")
    for told_file in gd.glob("uak-told-*"):
        told_file.unlink()
    res = uak(f, wt, "log", "HACK-001", "planted secret")
    expect(res.returncode == 0, "the event is written without it: " + res.stdout + res.stderr)
    expect("Harness: harness-a | Model: unknown" in event(f, "HACK-001", "planted secret"), "the secret is not used")
    expect(token not in res.stdout + res.stderr and token not in f.show(f.worklog("HACK-001")), "never echoed")
    expect(told(res) and "looks like a secret" in told(res)[0] and "uak-model" in told(res)[0], "said: " + res.stderr)
    # a variable with such a value is not kept (the claims scan refuses it for that command, as before)
    f2 = fixture(r, "wi-planted-env")
    wt2, _ = wt_new(f2, "HACK-001", "ana-1", UAK_HARNESS="harness-a")
    res = uak(f2, wt2, "log", "HACK-001", "secret on the command", UAK_MODEL=token)
    expect(kept(f2, wt2) == ("harness-a\n", None), "a secret-looking variable is not kept: %s" % (kept(f2, wt2),))
    expect(token not in res.stdout + res.stderr, "and not echoed: " + res.stderr)
    for told_file in gitdir(f2, wt2).glob("uak-told-*"):
        told_file.unlink()
    res = uak(f2, wt2, "log", "HACK-001", "bad chars", UAK_MODEL="two words")
    expect(kept(f2, wt2) == ("harness-a\n", None), "a value outside the allowed set is not kept: %s" % (kept(f2, wt2),))
    expect(told(res) and "model (given, not accepted: only letters, digits and . _ : / - are allowed)" in told(res)[0], "said as before: " + res.stderr)
    # a .uak-env whose agent has a control character: no identity, and the refusal shows it cleaned
    (wt2 / ".uak-env").write_text("UAK_AGENT=ev\x07il\nUAK_TASK=HACK-001\n", encoding="utf-8")
    res = uak(f2, wt2, "log", "HACK-001", "x")
    expect(res.returncode == 2 and res.stderr.startswith("ERROR: No identity."), "no identity: " + res.stderr)
    expect('"ev?il"' in res.stderr and ".uak-env" in res.stderr and "\x07" not in res.stderr, "shown cleaned: " + res.stderr)
    return "not used, shown cleaned, never echoed"


TESTS = [wt_new_records_the_harness_and_model_once, a_bare_command_runs_as_the_worktrees_agent,
         the_environment_overrides_the_recorded_values, two_worktrees_keep_their_own_identity,
         the_main_checkout_is_refused_with_the_fix, no_file_grants_uak_human, a_planted_value_is_refused_and_shown_cleaned]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-wtid-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, selected))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("WORKTREE_IDENTITY_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
