#!/usr/bin/env python3
"""UAK-332: a Codex session is recorded as Codex with its model, and its spend reaches tokens, pace and the dashboard,
without the agent doing anything.

  codex_is_told_by_its_session_variables  each of the six hook events Codex sends (the payload shapes recorded on the
                                           owner's Mac by step `config`, values invented) runs through the commands of
                                           .codex/hooks.json; with no variable at all the session start records harness
                                           codex and the session's model (an older session's file in that worktree does
                                           not win over a Codex payload); a subagent's events on another model leave the
                                           lead's model; a person's UAK_HARNESS wins; hostile model text (control bytes,
                                           a newline, markdown, 5 kB, a forged line) is never written; two sessions at
                                           once keep their own model
  the_four_places_answer_alike             bin/bb `harness`, the hook's session start, ledger_end and ledger_py._harness
                                           read one rule in one order: each of CODEX_SESSION_ID, CODEX_VERSION,
                                           CODEX_SANDBOX, CODEX_THREAD_ID, CODEX_HOME alone answers codex in all four,
                                           CLAUDECODE still wins, UAK_HARNESS wins over both
  tokens_count_a_codex_session_on_its_task a rollout file (key names of codex-rs/protocol at 4a7cc49a, values invented)
                                           counts on its task by `uak tokens --by harness`: once when scanned twice or
                                           copied, both of two sessions at once, CRLF the same, a line cut mid-way never
                                           read as a smaller number, a hostile model name never shown, a Windows path
                                           read on Windows, a huge file timed
  pace_reads_a_weekly_only_window          a rollout whose only window is weekly (Pro: no five-hour window) is one window,
                                           named so; a 5 h + 7 d rollout stays two; a null window and a cut last line
                                           are not read as data
  missing_codex_data_is_said               a rollout of this project with no token_count gives one line that says the
                                           Codex data was not found and no zero row (stderr under --json); a missing,
                                           empty or unrecognised file never crashes
  the_dashboard_shows_codex_and_its_model  a Codex session start, then a claim with no UAK_HARNESS/UAK_MODEL: the
                                           dashboard's `harnesses` reads codex and the model; a person's UAK_MODEL wins;
                                           `uak stats` shows the Codex spend by harness
  claude_code_payloads_are_unchanged       Claude Code's session start records what it recorded before UAK-332
  the_measure_step_runs_against_a_stand_in step `measure` of scripts/codex_proof.py, end to end, against a stand-in
                                           codex (STAND_IN below, readable) that runs the kit's hooks and the prompt's
                                           commands the way Codex 0.174 does, and writes a rollout file
Codex is never on the kit's machines nor in CI: what only the Codex computer proves is step `measure`
(python3 scripts/codex_proof.py measure). Run: python3 kit/.uak/tests/test_codex_identity_measure.py [--case NAME]."""
import argparse
import concurrent.futures
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config

# Every variable a harness is told by; the fixtures start with none of them (a suite run inside Codex or Claude Code
# must not decide what these cases see).
MARKERS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_SESSION_ID", "CODEX_VERSION", "CODEX_SANDBOX", "CODEX_THREAD_ID",
           "CODEX_HOME", "CODEX_CI", "CURSOR_TRACE_ID", "CURSOR_AGENT", "CURSOR_VERSION", "GEMINI_CLI")
CODEX_VARS = ("CODEX_SESSION_ID", "CODEX_VERSION", "CODEX_SANDBOX", "CODEX_THREAD_ID", "CODEX_HOME")
LEAD, SCOUT = "gpt-6.2-sol", "gpt-6-luna"   # balanced and fast tiers of scripts/gen_harness.py TIERS (the Mac's record)
SID = "019b1c2d-3e4f-7a5b-8c6d-0000000a0001"
EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "SubagentStart", "Stop")


def quiet_env(**extra):
    env = {k: "" for k in MARKERS}
    env.update(UAK_HARNESS="", UAK_MODEL="", UAK_AGENT="", UAK_HUMAN="", UAK_REMOTE="origin", UAK_TASK="")
    env.update(extra)
    return env


def mini(r, name):
    """A Git folder with the kit's engine (no remote, no claims): the hooks run their offline path."""
    top = r.scratch / name
    (top / ".uak").mkdir(parents=True)
    for part in ("bin", "templates", "settings"):
        src = r.package / ".uak" / part
        if src.is_dir():
            shutil.copytree(str(src), str(top / ".uak" / part), ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if (r.package / ".uak/reminders.md").is_file():
        shutil.copy2(str(r.package / ".uak/reminders.md"), str(top / ".uak/reminders.md"))
    (top / ".uak/PROJECT.md").write_text("Mode: sprint\n", encoding="utf-8")
    (top / ".codex").mkdir()
    shutil.copy2(str(r.package / ".codex/hooks.json"), str(top / ".codex/hooks.json"))
    r.g(top, "init", "-q")
    r.g(top, "symbolic-ref", "HEAD", "refs/heads/main")
    stamp_tokens(top / ".git")
    return Path(os.path.realpath(str(top)))


def stamp_tokens(gd):
    # The hooks publish this machine's tokens at most every 30 min, in background: stamped, so no case leaves a job.
    (gd / "uak-tokens.published").write_text("%d\n" % int(time.time()), encoding="utf-8")


def payload(event, cwd, model=LEAD, **extra):
    """A Codex hook payload: the key names and JSON types step `config` recorded on the owner's Mac (PR #277), values
    invented. Every event carries the model; SubagentStart is the subagent's (another model)."""
    p = {"session_id": SID, "transcript_path": "/Users/ana/.codex/sessions/2026/12/06/rollout-2026-12-06T10-00-00-%s.jsonl" % SID,
         "cwd": str(cwd), "hook_event_name": event, "model": model, "permission_mode": "default"}
    turn = {"turn_id": "019b-turn-1"}
    shapes = {"SessionStart": {"source": "startup"},
              "UserPromptSubmit": dict(turn, prompt="read AGENTS.md and do the next task"),
              "PreToolUse": dict(turn, tool_name="Bash", tool_use_id="call_1", tool_input={"command": "git status"}),
              "PostToolUse": dict(turn, tool_name="Bash", tool_use_id="call_1", tool_input={"command": "git status"},
                                  tool_response="On branch main\nnothing to commit, working tree clean\n"),
              "SubagentStart": dict(turn, agent_id="019b-agent-1", agent_type="uak-scout"),
              "Stop": dict(turn, stop_hook_active=False, last_assistant_message="done")}
    p.update(shapes[event])
    if event == "SubagentStart" and model == LEAD:
        p["model"] = SCOUT
    p.update(extra)
    return json.dumps(p)


def hooks_of(top, event, tool=""):
    data = json.loads((top / ".codex/hooks.json").read_text(encoding="utf-8"))
    out = []
    for group in data["hooks"].get(event, []):
        if group.get("matcher") and not re.fullmatch(group["matcher"], tool):
            continue
        out += [h["command"] for h in group["hooks"]]
    return out


def payload_file(r, text):
    """The payload's bytes in a file of the scratch folder, piped to the hook from there: as an argument it would not
    reach bash whole on Windows (Python joins the arguments into one command line; Git Bash's runtime splits it again
    and drops the quotes of an argument with no space in it: a payload with no space lost its "model" key in CI)."""
    fd, name = tempfile.mkstemp(prefix="payload-", suffix=".json", dir=str(r.scratch))
    with os.fdopen(fd, "wb") as f:
        f.write(text.encode("utf-8"))
    return Path(name).as_posix()


def run_event(r, top, event, text, env=None):
    """Every command .codex/hooks.json runs for EVENT, as Codex runs it (the session cwd, the payload on stdin)."""
    tool = json.loads(text).get("tool_name", "") if text.startswith("{") else ""
    results = []
    for command in hooks_of(top, event, tool):
        res = r.run([r.bash, "-c", 'cat -- "$1" | ' + command, "_", payload_file(r, text)], cwd=top,
                    env=quiet_env(**(env or {})), allowed=None, timeout=120)
        results.append((command, res))
    return results


def start(r, top, text, **env):
    return r.run([r.bash, "-c", 'cat -- "$1" | bash .uak/bin/hook session-start', "_", payload_file(r, text)], cwd=top,
                 env=quiet_env(**env), allowed=None, timeout=120)


def state(top, name):
    f = top / ".git" / name
    return f.read_bytes().decode("utf-8", "replace") if f.is_file() else None


def codex_is_told_by_its_session_variables(r):
    top = mini(r, "told")
    for event in EVENTS:
        for command, res in run_event(r, top, event, payload(event, top)):
            expect(res.returncode == 0, "%s through %s: expected exit 0, found %d %s"
                   % (event, command.split("exec ")[-1].split('"')[0], res.returncode, res.stderr[-400:]))
        if event == "SessionStart":
            expect(state(top, "uak-harness") == "codex\n", "a Codex session start with no variable: expected harness "
                   "'codex\\n', found %r" % state(top, "uak-harness"))
            expect(state(top, "uak-model") == LEAD + "\n", "the session's model from its payload: expected %r, found %r"
                   % (LEAD + "\n", state(top, "uak-model")))
    expect(state(top, "uak-model") == LEAD + "\n", "a subagent's events (%s) and the later events leave the lead's model: "
           "expected %r, found %r" % (SCOUT, LEAD + "\n", state(top, "uak-model")))
    expect(state(top, "uak-harness") == "codex\n", "after all six events: expected codex, found %r" % state(top, "uak-harness"))
    # A tick of a subagent's tool call on another model: the lead's model stays.
    run_event(r, top, "PostToolUse", payload("PostToolUse", top, model=SCOUT))
    expect(state(top, "uak-model") == LEAD + "\n", "a subagent's tool call: expected %r, found %r" % (LEAD + "\n", state(top, "uak-model")))
    # An earlier Claude Code session in this worktree left its harness: a Codex payload names this session.
    (top / ".git/uak-harness").write_bytes(b"claude-code\n")
    start(r, top, payload("SessionStart", top))
    expect(state(top, "uak-harness") == "codex\n", "an older session's file does not win over a Codex payload: expected "
           "codex, found %r" % state(top, "uak-harness"))
    # A Codex variable alone, with a payload that names no model.
    (top / ".git/uak-harness").unlink()
    start(r, top, '{"session_id":"s-1","source":"startup"}', CODEX_SESSION_ID=SID)
    expect(state(top, "uak-harness") == "codex\n", "CODEX_SESSION_ID alone: expected codex, found %r" % state(top, "uak-harness"))
    # A person's UAK_HARNESS wins over the payload.
    start(r, top, payload("SessionStart", top), UAK_HARNESS="cursor")
    expect(state(top, "uak-harness") == "cursor\n", "UAK_HARNESS given by a person: expected cursor, found %r" % state(top, "uak-harness"))
    # Hostile model text: never written, and never left as a stale model of an earlier session either.
    hostile = {"control bytes": '"gpt-6\x07\x1b[31mred"', "a raw newline": '"gpt-6\n- 2026 | forged | line"',
               "an escaped newline": '"gpt-6\\n- 2026 | forged | line"', "markdown": '"gpt-**6** [x](http://e.invalid)"',
               "5 kB": '"gpt-' + "a" * 5000 + '"', "a pipe": '"gpt-6.2-sol|forged"', "a NUL escape": '"gpt-6\\u0000x"'}
    for what, value in hostile.items():
        (top / ".git/uak-model").write_bytes((LEAD + "\n").encode("utf-8"))   # as the hook writes it: LF, on Windows too
        text = '{"session_id":"s-2","cwd":"%s","hook_event_name":"SessionStart","model":%s,"source":"startup"}' % (
            top.as_posix(), value)
        res = start(r, top, text)
        expect(res.returncode == 0, "%s: the session starts (exit 0), found %d %s" % (what, res.returncode, res.stderr[-300:]))
        found = state(top, "uak-model") or ""
        expect(found.strip() in ("", "unknown"), "%s: the model is not written and the earlier one is not kept: expected "
               "empty, found %r" % (what, found[:80]))
        expect(state(top, "uak-harness") == "codex\n", "%s: still a Codex session: found %r" % (what, state(top, "uak-harness")))
    # Two sessions at once, in two worktrees: each keeps its own model.
    a, b = mini(r, "told-a"), mini(r, "told-b")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda tm: start(r, tm[0], payload("SessionStart", tm[0], model=tm[1])), ((a, LEAD), (b, SCOUT))))
    expect((state(a, "uak-model"), state(b, "uak-model")) == (LEAD + "\n", SCOUT + "\n"),
           "two sessions at once: expected %r and %r, found %r and %r" % (LEAD, SCOUT, state(a, "uak-model"), state(b, "uak-model")))
    return "six events, the payload alone, %d hostile models" % len(hostile)


# ---------------------------------------------------------------- one rule in four places

def detection_order(text):
    """The CODEX_ names of the code line (not a comment) that tells Codex by its variables, in their order."""
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        names = [n for n in re.findall(r"CODEX_[A-Z_]+", line) if n in CODEX_VARS]
        if len(names) >= 3:
            return names
    return []


def four_answers(r, top, env):
    bin_dir = top / ".uak/bin"
    for f in (top / ".git/uak-harness", top / ".git/uak-ledger.pending"):
        if f.exists():
            f.unlink()
    bb = r.run([r.bash, ".uak/bin/bb", "harness"], cwd=top, env=quiet_env(**env)).stdout.strip()
    start(r, top, '{"session_id":"s-4","source":"startup"}', **env)
    hook = (state(top, "uak-harness") or "(nothing written)").strip()
    r.run([r.bash, "-c", '. .uak/bin/lib/ledger.sh && ledger_start "$1" && CMD=next && ledger_end 0 UAK-1', "_",
           (top / ".git").as_posix()], cwd=top, env=quiet_env(**env))
    line = (state(top, "uak-ledger.pending") or "").rstrip("\n").split("\t")
    ledger = line[7] if len(line) >= 8 else "(no line)"
    py = r.run([sys.executable, "-I", "-B", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import ledger_py; "
                "print(ledger_py._harness())", (bin_dir / "lib").as_posix()], cwd=top, env=quiet_env(**env)).stdout.strip()
    return {"bb harness": bb, "hook session-start": hook, "ledger_end": ledger, "ledger_py": py}


def the_four_places_answer_alike(r):
    top = mini(r, "four")
    files = {"bin/bb": r.package / ".uak/bin/bb", "bin/hook": r.package / ".uak/bin/hook",
             "lib/ledger.sh": r.package / ".uak/bin/lib/ledger.sh", "lib/ledger_py.py": r.package / ".uak/bin/lib/ledger_py.py"}
    orders = {name: detection_order(f.read_text(encoding="utf-8")) for name, f in files.items()}
    for name, order in orders.items():
        expect(order[:2] == ["CODEX_SESSION_ID", "CODEX_VERSION"] and set(order) == set(CODEX_VARS),
               "%s reads CODEX_SESSION_ID and CODEX_VERSION first, then today's names: expected %s, found %s"
               % (name, list(CODEX_VARS), order))
    expect(len({tuple(o) for o in orders.values()}) == 1, "the same order in the four places: found %s" % orders)
    home = r.scratch / "four-codex-home"
    rows = [({v: (str(home) if v == "CODEX_HOME" else "x")}, "codex") for v in CODEX_VARS]
    rows += [(dict(env, CLAUDECODE="1"), "claude-code") for env, _ in rows[:2] + rows[-1:]]
    rows += [({"CODEX_SESSION_ID": "x", "UAK_HARNESS": "gemini-cli"}, "gemini-cli"), ({"CLAUDECODE": "1", "UAK_HARNESS": "cursor"}, "cursor")]
    for env, want in rows:
        got = four_answers(r, top, env)
        wrong = {k: v for k, v in got.items() if v != want}
        expect(not wrong, "%s: expected all four to answer %s, found %s" % (sorted(env), want, got))
    got = four_answers(r, top, {})
    expect(got["bb harness"] == "other" and got["ledger_end"] == "other" and got["ledger_py"] == "other",
           "no variable and no payload model: expected other, found %s" % got)
    return "%d rows, one order" % len(rows)


# ---------------------------------------------------------------- rollout files (key names of openai/codex 4a7cc49a)

def ts(day=6, sec=0):
    return "2026-12-%02dT10:00:%02d.000Z" % (day, sec)


def rollout(cwd, sid, totals, model=LEAD, rate=None, extra=None):
    """Lines of a rollout file as codex-rs writes them (RolloutLine: timestamp + a tagged item; EventMsg TokenCount with
    info.total_token_usage and rate_limits), the cumulative TOTALS one token_count line each (input, cached, output)."""
    lines = [json.dumps({"timestamp": ts(), "type": "session_meta", "payload": {
        "id": sid, "session_id": sid, "timestamp": ts(), "cwd": str(cwd), "originator": "codex_exec", "cli_version": "0.174.0",
        "source": "exec", "model_provider": "openai"}}, ensure_ascii=False),
        json.dumps({"timestamp": ts(sec=1), "type": "turn_context", "payload": {"turn_id": "t1", "cwd": str(cwd), "model": model,
                                                                              "approval_policy": "never"}}, ensure_ascii=False),
        json.dumps({"timestamp": ts(sec=2), "type": "response_item", "payload": {"type": "function_call", "name": "exec_command",
                    "arguments": json.dumps({"cmd": "echo \"total_token_usage\":{\"input_tokens\":999999}", "workdir": str(cwd)})}})]
    for n, (i, c, o) in enumerate(totals):
        usage = {"input_tokens": i, "cached_input_tokens": c, "cache_write_input_tokens": 0, "output_tokens": o,
                 "reasoning_output_tokens": o // 3, "total_tokens": i + o}
        lines.append(json.dumps({"timestamp": ts(sec=3 + n), "type": "event_msg", "payload": {
            "type": "token_count", "info": {"total_token_usage": usage, "last_token_usage": usage, "model_context_window": 400000},
            "rate_limits": rate}}))
    return lines + list(extra or [])


def codex_home(r, name):
    home = r.scratch / (name + "-home")
    sessions = home / ".codex" / "sessions" / "2026" / "12" / "06"
    sessions.mkdir(parents=True)
    (home / ".claude" / "projects").mkdir(parents=True)
    return home, sessions


def tokens(r, top, home, *args, allowed=(0,)):
    env = quiet_env(HOME=str(home), CODEX_HOME=str(home / ".codex"), CLAUDE_CONFIG_DIR=str(home / ".claude"))
    return r.run([r.bash, ".uak/bin/tokens"] + list(args), cwd=top, env=env, allowed=allowed, timeout=300)


def rows_by(res):
    return {row["key"]: row for row in json.loads(res.stdout)}


def wt_of(top, name):
    """The folder `wt new` gives a task, as the OS writes it: backslashes on Windows (rollouts hold native paths)."""
    return Path(str(top) + "-wt") / name


def tokens_count_a_codex_session_on_its_task(r):
    top = mini(r, "tok")
    home, sessions = codex_home(r, "tok")
    one = rollout(wt_of(top, "hack-001"), "019b0000-0000-7000-8000-000000000001", [(1000, 600, 50), (3000, 2000, 120)])
    (sessions / "rollout-2026-12-06T10-00-00-019b0000-0000-7000-8000-000000000001.jsonl").write_text(
        "\n".join(one) + "\n", encoding="utf-8")
    by = rows_by(tokens(r, top, home, "--json", "--by", "harness"))
    expect(set(by) == {"codex"}, "--by harness: expected one row codex, found %s" % by)
    want = {"input": 1000, "cache_read": 2000, "output": 120, "sessions": 1}
    got = {k: by["codex"][k] for k in want}
    expect(got == want, "the last cumulative count, uncached = input - cached: expected %s, found %s" % (want, got))
    task = rows_by(tokens(r, top, home, "--json", "--by", "task"))
    expect(set(task) == {"HACK-001"} and task["HACK-001"]["output"] == 120, "on its task: expected HACK-001, found %s" % task)
    text = tokens(r, top, home, "--by", "harness").stdout
    expect(re.search(r"^codex\s", text, re.M), "the table names the harness codex: %s" % text)
    # Scanned twice: the same numbers (a scan is a snapshot, never added to the last one).
    again = rows_by(tokens(r, top, home, "--json", "--by", "harness"))
    expect(again == by, "a second scan: expected %s, found %s" % (by, again))
    # The same session in a second file (a copy, a restored backup): counted once.
    shutil.copy2(str(next(sessions.glob("rollout-*.jsonl"))), str(sessions / "rollout-copy-of-the-same-session.jsonl"))
    copied = rows_by(tokens(r, top, home, "--json", "--by", "harness"))
    expect({k: copied["codex"][k] for k in want} == want, "one session in two files counts once: expected %s, found %s"
           % (want, copied["codex"]))
    # Two sessions at once on the same task: both count.
    two = rollout(wt_of(top, "hack-001"), "019b0000-0000-7000-8000-000000000002", [(500, 100, 30)], model=SCOUT)
    (sessions / "rollout-2026-12-06T10-00-05-019b0000-0000-7000-8000-000000000002.jsonl").write_text("\n".join(two) + "\n", encoding="utf-8")
    both = rows_by(tokens(r, top, home, "--json", "--by", "harness"))["codex"]
    expect((both["input"], both["cache_read"], both["output"], both["sessions"]) == (1400, 2100, 150, 2),
           "two sessions: expected input 1400, cache_read 2100, output 150, sessions 2, found %s" % both)
    models = rows_by(tokens(r, top, home, "--json", "--by", "model"))
    expect(set(models) == {LEAD, SCOUT}, "each session's model: expected %s, found %s" % ({LEAD, SCOUT}, set(models)))
    # CRLF: the same numbers.
    crlf = rollout(wt_of(top, "hack-002"), "019b0000-0000-7000-8000-000000000003", [(800, 300, 40)])
    (sessions / "rollout-crlf.jsonl").write_bytes(("\r\n".join(crlf) + "\r\n").encode("utf-8"))
    t = rows_by(tokens(r, top, home, "--json", "--by", "task"))
    expect(t.get("HACK-002", {}).get("input") == 500 and t["HACK-002"]["output"] == 40,
           "a CRLF rollout: expected input 500, output 40 on HACK-002, found %s" % t.get("HACK-002"))
    # A line cut mid-way (Codex writing while the scan reads): the last whole count, never a cut number.
    cut = rollout(wt_of(top, "hack-003"), "019b0000-0000-7000-8000-000000000004", [(700, 200, 60), (7000, 2000, 600)])
    last = cut[-1]
    torn = last[:last.index('"input_tokens": 7000') + len('"input_tokens": 70')]
    (sessions / "rollout-torn.jsonl").write_text("\n".join(cut[:-1] + [torn]), encoding="utf-8")
    t = rows_by(tokens(r, top, home, "--json", "--by", "task"))
    expect(t.get("HACK-003", {}).get("input") == 500 and t["HACK-003"]["output"] == 60,
           "a cut last line: expected the last whole count (input 500, output 60), found %s" % t.get("HACK-003"))
    # Cut later, inside output_tokens (every key there, the object not closed): still the last whole count.
    torn = last[:last.index('"output_tokens": 600') + len('"output_tokens": 6')]
    (sessions / "rollout-torn.jsonl").write_text("\n".join(cut[:-1] + [torn]), encoding="utf-8")
    t = rows_by(tokens(r, top, home, "--json", "--by", "task"))
    expect(t.get("HACK-003", {}).get("input") == 500 and t["HACK-003"]["output"] == 60,
           "a line cut after output_tokens: expected the last whole count (input 500, output 60), found %s" % t.get("HACK-003"))
    # A hostile model name: never shown, never breaks a row.
    for n, bad in enumerate(("gpt-6|x|y", "gpt **bold** [l](http://e.invalid)", "gpt-" + "z" * 300, "gpt-6\u0007")):
        sid = "019b0000-0000-7000-8000-00000000010%d" % n
        lines = rollout(wt_of(top, "hack-004"), sid, [(10, 0, 1)], model=bad)
        (sessions / ("rollout-bad-%d.jsonl" % n)).write_text("\n".join(lines) + "\n", encoding="utf-8")
    shown = tokens(r, top, home, "--by", "model").stdout
    m = rows_by(tokens(r, top, home, "--json", "--by", "model"))
    for key in m:
        expect(re.fullmatch(r"[A-Za-z0-9._:/?-]{1,64}", key), "a model name as shown: letters, digits, . _ : / - only, at "
               "most 64: found %r" % key)
    expect("**" not in shown and "zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz" not in shown,
           "hostile names are not shown: %s" % shown[-600:])
    # Windows paths: a cwd with backslashes of another place is not this project, and nothing breaks.
    win = rollout("C:\\Users\\Ana\\other-project-wt\\hack-001", "019b0000-0000-7000-8000-000000000005", [(99, 0, 9)])
    (sessions / "rollout-win.jsonl").write_text("\n".join(win) + "\n", encoding="utf-8")
    before = rows_by(tokens(r, top, home, "--json", "--by", "task"))
    expect("HACK-001" in before and before["HACK-001"]["input"] == 1400, "another place's Windows path is not counted: %s" % before)
    # A huge rollout (a long session: 30 MB, one 8 MB line of tool output): read within the bound, counted.
    big = rollout(wt_of(top, "hack-005"), "019b0000-0000-7000-8000-000000000006", [(100, 0, 10)])
    filler = json.dumps({"timestamp": ts(sec=9), "type": "response_item", "payload": {"type": "function_call_output",
                         "output": "x" * (8 * 1024 * 1024)}})
    with open(str(sessions / "rollout-huge.jsonl"), "w", encoding="utf-8") as f:
        f.write("\n".join(big[:3]) + "\n")
        for _ in range(3):
            f.write(filler + "\n")
        small = json.dumps({"timestamp": ts(sec=9), "type": "response_item", "payload": {"type": "message", "content": "y" * 200}})
        f.write((small + "\n") * 25000)
        f.write("\n".join(rollout(wt_of(top, "hack-005"), "019b0000-0000-7000-8000-000000000006", [(5100, 100, 510)])[3:]) + "\n")
    began = time.monotonic()
    t = rows_by(tokens(r, top, home, "--json", "--by", "task"))
    took = time.monotonic() - began
    expect(t.get("HACK-005", {}).get("input") == 5000 and t["HACK-005"]["output"] == 510,
           "a huge rollout: expected input 5000, output 510 on HACK-005, found %s" % t.get("HACK-005"))
    expect(took < 60, "a 30 MB rollout read in under 60 s: found %.1f s" % took)
    # A project under a folder with a space, and one with letters outside ASCII (a home named "José Pérez"; GitHub's
    # Linux runner temp folder is one): codex-rs writes the cwd as raw UTF-8 (serde_json); the session counts on its task.
    missed = []
    for n, folder in enumerate(("tok spaced", "José-tok")):
        top_n = mini(r, folder)
        home_n, sessions_n = codex_home(r, "named-%d" % n)
        lines = rollout(wt_of(top_n, "hack-001"), "019b0000-0000-7000-8000-00000000070%d" % n, [(900, 400, 70)])
        (sessions_n / "rollout-named.jsonl").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
        res = tokens(r, top_n, home_n, "--json", "--by", "task")
        t = rows_by(res)
        if t.get("HACK-001", {}).get("input") == 500 and t["HACK-001"]["output"] == 70:
            continue
        # What tokens compares, as it computes it (top, the common dir, main, its Windows form), and the rollout's cwd.
        seen = r.run([r.bash, "-c", 'top=$(git rev-parse --show-toplevel); c=$(git -C "$top" rev-parse --path-format=absolute '
                      '--git-common-dir); m=$(cd "$c/.." && pwd -P); printf "%s|" "$top" "$c" "$m" "$(cygpath -m "$m" 2>/dev/null)" '
                      '"${LANG-}" "${LC_ALL-}" "$(locale charmap 2>/dev/null)"; ' "grep -o '\"cwd\": \"[^\"]*\"' \"$1\" | head -n 1",
                      "_", (sessions_n / "rollout-named.jsonl").as_posix()], cwd=top_n, env=quiet_env(), allowed=None)
        missed.append("%r: found %s, stderr %r, tokens sees %s" % (folder, t, res.stderr[-300:], ascii(seen.stdout + seen.stderr)))
    expect(not missed, "a project path with a space or accents: expected input 500, output 70 on HACK-001; %s" % "; ".join(missed))
    return "once, twice, CRLF, cut, hostile, huge %.1f s, a space, accents" % took


# ---------------------------------------------------------------- pace

def pace_json(r, top, home, now):
    env = quiet_env(HOME=str(home), CODEX_HOME=str(home / ".codex"), UAK_NOW=str(now))
    res = r.run([r.bash, ".uak/bin/pace", "--json"], cwd=top, env=env, timeout=120)
    return json.loads(res.stdout)


def window(minutes, used, resets):
    return {"used_percent": used, "window_minutes": minutes, "resets_at": resets}


def pace_reads_a_weekly_only_window(r):
    top = mini(r, "pace")
    home, sessions = codex_home(r, "pace")
    now = int(time.time())
    f = sessions / "rollout-pace.jsonl"
    weekly = {"limit_id": "codex", "primary": window(10080, 30.0, now + 3 * 86400), "secondary": None}
    f.write_text("\n".join(rollout(top, "019b0000-0000-7000-8000-0000000000p1", [(10, 0, 1)], rate=weekly)) + "\n", encoding="utf-8")
    data = pace_json(r, top, home, now)
    labels = re.findall(r"(codex-[A-Za-z0-9-]+) \d+% used", data["windows"])
    expect(labels == ["codex-7d-only"], "a weekly-only window is one window, named so: expected ['codex-7d-only'], found "
           "%s (%s)" % (labels, data["windows"]))
    expect(data["level"] != "unknown", "the weekly window is read: found level %s" % data["level"])
    show = r.run([r.bash, ".uak/bin/pace"], cwd=top, env=quiet_env(HOME=str(home), CODEX_HOME=str(home / ".codex"),
                                                                    UAK_NOW=str(now))).stdout
    expect("codex-7d-only 30% used" in show, "the line says it: %s" % show)
    # The same window as secondary with a null primary: still one window, never read twice.
    weekly2 = {"limit_id": "codex", "primary": None, "secondary": window(10080, 30.0, now + 3 * 86400)}
    f.write_text("\n".join(rollout(top, "019b0000-0000-7000-8000-0000000000p1", [(10, 0, 1)], rate=weekly2)) + "\n", encoding="utf-8")
    labels = re.findall(r"(codex-[A-Za-z0-9-]+) \d+% used", pace_json(r, top, home, now)["windows"])
    expect(labels == ["codex-7d-only"], "a null primary and a weekly secondary: expected ['codex-7d-only'], found %s" % labels)
    # Plus (5 h and 7 d): two windows, as before.
    both = {"primary": window(300, 20.0, now + 3600), "secondary": window(10080, 50.0, now + 2 * 86400)}
    f.write_text("\n".join(rollout(top, "019b0000-0000-7000-8000-0000000000p1", [(10, 0, 1)], rate=both)) + "\n", encoding="utf-8")
    labels = re.findall(r"(codex-[A-Za-z0-9-]+) \d+% used", pace_json(r, top, home, now)["windows"])
    expect(labels == ["codex-5h", "codex-7d"], "5 h and 7 d: expected ['codex-5h', 'codex-7d'], found %s" % labels)
    # A last line cut inside a window, and a last event with no rate limits: the last whole reading.
    cut = rollout(top, "019b0000-0000-7000-8000-0000000000p1", [(10, 0, 1)], rate=weekly)
    cut += rollout(top, "x", [(20, 0, 2)], rate=None)[3:]
    late = json.dumps({"timestamp": ts(sec=50), "type": "event_msg", "payload": {"type": "token_count", "info": None,
                       "rate_limits": {"primary": window(10080, 95.0, now + 3 * 86400)}}})
    f.write_text("\n".join(cut) + "\n" + late[:late.index('"used_percent": 95') + len('"used_percent": 9')], encoding="utf-8")
    data = pace_json(r, top, home, now)
    expect("codex-7d-only 30% used" in data["windows"], "a cut last line and a null reading are not data: expected the "
           "last whole reading (30%%), found %s" % data["windows"])
    # Cut just before the window closes (every number there): not data either.
    at = late.index('"resets_at"')
    f.write_text("\n".join(cut) + "\n" + late[:late.index("}", at)], encoding="utf-8")
    data = pace_json(r, top, home, now)
    expect("codex-7d-only 30% used" in data["windows"], "a window cut before its closing brace is not data: expected the "
           "last whole reading (30%%), found %s" % data["windows"])
    return "weekly alone is one window"


def missing_codex_data_is_said(r):
    top = mini(r, "miss")
    home, sessions = codex_home(r, "miss")
    # No session folder at all, then an empty file, then a file with no session record: no crash, no Codex row.
    shutil.rmtree(str(home / ".codex"))
    res = tokens(r, top, home, "--json", "--by", "harness")
    expect(json.loads(res.stdout) == [], "no Codex folder: expected [], found %s" % res.stdout)
    sessions.mkdir(parents=True)
    (sessions / "rollout-empty.jsonl").write_text("", encoding="utf-8")
    (sessions / "rollout-unknown.jsonl").write_text('{"some":"other format"}\nnot json at all\n', encoding="utf-8")
    res = tokens(r, top, home, "--json", "--by", "harness")
    expect(json.loads(res.stdout) == [], "empty and unrecognised files: expected [], found %s" % res.stdout)
    # A rollout of this project without any token_count: one line says so, and no zero spend.
    lines = rollout(wt_of(top, "hack-007"), "019b0000-0000-7000-8000-000000000m01", [])
    (sessions / "rollout-no-count.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = tokens(r, top, home, "--by", "harness")
    said = [l for l in (res.stdout + res.stderr).splitlines() if "Codex data was not found" in l]
    expect(len(said) == 1, "one line says the Codex data was not found: expected 1, found %d in %s" % (len(said), res.stdout + res.stderr))
    expect("1 Codex session" in said[0] and "not counted" in said[0], "the line counts the session and says its spend is "
           "not counted: %s" % said[0])
    expect(not re.search(r"^codex\s", res.stdout, re.M), "no zero row for codex: %s" % res.stdout)
    js = tokens(r, top, home, "--json", "--by", "harness")
    expect(json.loads(js.stdout) == [] and "Codex data was not found" in js.stderr, "--json: valid JSON on stdout, the "
           "line on stderr: stdout %s stderr %s" % (js.stdout, js.stderr))
    quiet = tokens(r, top, home, "--budget-check", "HACK-007", "--local")
    expect("Codex data" not in quiet.stdout + quiet.stderr, "the budget check stays quiet: %s" % (quiet.stdout + quiet.stderr))
    return "said once, no zero"


# ---------------------------------------------------------------- the board, the dashboard, stats

def load_dash(package):
    import importlib.util
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("uak_dash_332", str(package / ".uak/bin/lib/dash.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def claims_copy(r, f, name):
    out = r.scratch / name
    r.g(r.scratch, "clone", "-q", "-b", "claims", f.remote, out)
    return out


def the_dashboard_shows_codex_and_its_model(r):
    f = r.fixture("dash332", count=2)
    config(f)
    w = f.worktrees[0]
    gd = Path(r.g(w, "rev-parse", "--absolute-git-dir").stdout.strip())
    stamp_tokens(Path(r.g(w, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()))
    res = start(r, w, payload("SessionStart", w), UAK_AGENT="agent-1")
    expect(res.returncode == 0, "the session start: expected exit 0, found %d %s" % (res.returncode, res.stderr[-300:]))
    expect((gd / "uak-harness").read_text(encoding="utf-8") == "codex\n", "the worktree's harness: found %r"
           % (gd / "uak-harness").read_text(encoding="utf-8"))
    env = quiet_env(UAK_AGENT="agent-1", UAK_NOW="1000000")
    r.run([r.bash, ".uak/bin/uak", "claim", "HACK-001", "--branch", f.branches[0], "--worktree", w.as_posix()], cwd=w, env=env)
    # A second agent whose person gave UAK_HARNESS and UAK_MODEL: those win over its session's file.
    w2 = f.worktrees[1]
    stamp_tokens(Path(r.g(w2, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()))
    start(r, w2, payload("SessionStart", w2), UAK_AGENT="agent-2")
    r.run([r.bash, ".uak/bin/uak", "claim", "HACK-002", "--branch", f.branches[1], "--worktree", w2.as_posix()], cwd=w2,
          env=quiet_env(UAK_AGENT="agent-2", UAK_NOW="1000000", UAK_HARNESS="codex", UAK_MODEL="gpt-6.2-astra"))
    c = claims_copy(r, f, "dash332-claims")
    dash = load_dash(r.package)
    one = dash.harnesses(c, "HACK-001")
    expect(one == [{"agent": "agent-1", "harness": "codex", "model": LEAD}], "the dashboard's data for a Codex session with "
           "no variable: expected agent-1 codex %s, found %s" % (LEAD, one))
    two = dash.harnesses(c, "HACK-002")
    expect(two == [{"agent": "agent-2", "harness": "codex", "model": "gpt-6.2-astra"}], "a person's UAK_MODEL wins: "
           "expected gpt-6.2-astra, found %s" % two)
    # uak stats: the Codex spend, by harness, from the tokens this machine published.
    home, sessions = codex_home(r, "dash332")
    lines = rollout(str(f.clones[0].resolve()) + "-wt/hack-001", "019b0000-0000-7000-8000-0000000000d1", [(4000, 1000, 300)])
    (sessions / "rollout-d1.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    tenv = quiet_env(HOME=str(home), CODEX_HOME=str(home / ".codex"), CLAUDE_CONFIG_DIR=str(home / ".claude"), UAK_AGENT="agent-1")
    pub = r.run([r.bash, ".uak/bin/tokens", "--publish"], cwd=f.clones[0], env=tenv)
    expect("published" in pub.stdout, "the Codex spend is published: %s %s" % (pub.stdout, pub.stderr))
    stats = r.run([r.bash, ".uak/bin/stats"], cwd=f.clones[0], env=tenv).stdout
    expect(re.search(r"by harness:.* codex 4k", stats), "uak stats shows the Codex spend by harness: expected 'codex 4k', "
           "found %s" % stats)
    return "codex %s on the board, the dashboard and stats" % LEAD


def claude_code_payloads_are_unchanged(r):
    top = mini(r, "claude")
    cc = '{"session_id":"cc-1","transcript_path":"/home/ana/.claude/projects/p/cc-1.jsonl","cwd":"%s","hook_event_name":' \
         '"SessionStart","source":"startup","model":"claude-opus-5-5[1m]"}' % top.as_posix()
    start(r, top, cc, CLAUDECODE="1")
    expect((state(top, "uak-harness"), state(top, "uak-model")) == ("claude-code\n", "claude-opus-5-5\n"),
           "Claude Code: expected claude-code and claude-opus-5-5, found %r %r" % (state(top, "uak-harness"), state(top, "uak-model")))
    # Without CLAUDECODE an older file still wins (as before), and with none the payload's claude model decides.
    (top / ".git/uak-harness").write_bytes(b"cursor\n")
    start(r, top, cc)
    expect(state(top, "uak-harness") == "cursor\n", "a Claude payload keeps the older file: expected cursor, found %r" % state(top, "uak-harness"))
    (top / ".git/uak-harness").unlink()
    start(r, top, cc)
    expect(state(top, "uak-harness") == "claude-code\n", "the payload's claude model: found %r" % state(top, "uak-harness"))
    # A Claude model the allow-list refuses leaves the earlier model, as before.
    start(r, top, cc.replace("claude-opus-5-5[1m]", "claude opus"), CLAUDECODE="1")
    expect(state(top, "uak-model") == "claude-opus-5-5\n", "a refused Claude model keeps the earlier one, as before: found %r"
           % state(top, "uak-model"))
    # No payload at all (a hook run by hand): nothing new is written.
    (top / ".git/uak-harness").unlink()
    r.run([r.bash, "-c", "bash .uak/bin/hook session-start < /dev/null"], cwd=top, env=quiet_env(), allowed=None)
    expect(state(top, "uak-harness") is None, "by hand, no payload: nothing written, found %r" % state(top, "uak-harness"))
    return "as before"


# ---------------------------------------------------------------- step `measure` against a stand-in codex

STAND_IN = r'''
"""A stand-in for Codex CLI 0.174.0 for step `measure`: the documented commands, and one `exec` that does what a real
session does with that step's prompt: the hooks of .codex/hooks.json run with the payloads step `config` recorded (no
CODEX_ variable in a hook's environment: the hooks page lists none), the prompt's shell commands run with CODEX_SESSION_ID
and CODEX_VERSION set (codex-rs/core exec_env.rs sets them for every command), and a rollout file is written under
$CODEX_HOME/sessions as codex-rs/rollout writes it (session_meta, turn_context, event_msg token_count)."""
import json, os, re, subprocess, sys, time
from pathlib import Path

argv = sys.argv[1:]
home = Path(os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex"))
cfg = home / "config.toml"
here = os.getcwd()
SID = "019b2222-3333-7444-8555-000000000666"
HELP = """Codex CLI

Usage: codex [OPTIONS] [PROMPT]

Commands:
  exec        Run Codex non-interactively [aliases: e]
  login       Manage login
  mcp         Manage external MCP servers for Codex
  help        Print this message or the help of the given subcommand(s)
"""
EXEC_HELP = """Run Codex non-interactively

Usage: codex exec [OPTIONS] [PROMPT] [COMMAND]

Options:
  -s, --sandbox <SANDBOX_MODE>         [possible values: read-only, workspace-write, danger-full-access]
      --dangerously-bypass-hook-trust  Run enabled hooks without requiring persisted hook trust for this invocation
      --add-dir <DIR>                  Additional directories that should be writable
      --trust                          Save trust for this project and future chats
      --json                           Print events to stdout as JSONL
"""
USAGE = {"input_tokens": 1200, "cached_input_tokens": 800, "cache_write_input_tokens": 0, "output_tokens": 90,
         "reasoning_output_tokens": 40, "total_tokens": 1290}


def ts():
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())


def dumps(value):
    """JSON as codex-rs writes it (serde_json): a letter outside ASCII stays raw UTF-8, never a \\u escape; LF lines."""
    return json.dumps(value, ensure_ascii=False)


def bare_env():
    """The environment without any CODEX_ variable (CODEX_HOME too: here it is $HOME/.codex, as on the owner's Mac)."""
    return {k: v for k, v in os.environ.items() if not k.startswith("CODEX_")}


def hooks(event, payload, tool=""):
    data = json.loads(Path(here, ".codex/hooks.json").read_text(encoding="utf-8"))["hooks"]
    env = bare_env()
    for group in data.get(event, []):
        if group.get("matcher") and not re.fullmatch(group["matcher"], tool):
            continue
        for hook in group["hooks"]:
            subprocess.run([os.environ["STANDIN_BASH"], "-c", hook["command"]], input=dumps(payload).encode("utf-8"),
                           timeout=120, env=env, cwd=here, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def session(prompt):
    model = re.search(r'^model = "([^"]+)"', Path(here, ".codex/config.toml").read_text(encoding="utf-8"), re.M).group(1)
    day = time.strftime("%Y/%m/%d", time.gmtime())
    out = home / "sessions" / day / ("rollout-%s-%s.jsonl" % (time.strftime("%Y-%m-%dT%H-%M-%S", time.gmtime()), SID))
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [{"timestamp": ts(), "type": "session_meta", "payload": {"id": SID, "session_id": SID, "timestamp": ts(),
              "cwd": here, "originator": "codex_exec", "cli_version": "0.174.0", "source": "exec", "model_provider": "openai"}},
             {"timestamp": ts(), "type": "turn_context", "payload": {"turn_id": "t1", "cwd": here, "model": model}}]
    common = {"session_id": SID, "transcript_path": str(out), "cwd": here, "model": model, "permission_mode": "default"}
    hooks("SessionStart", dict(common, hook_event_name="SessionStart", source="startup"))
    hooks("UserPromptSubmit", dict(common, hook_event_name="UserPromptSubmit", turn_id="t1", prompt=prompt))
    env = dict(bare_env(), CODEX_SESSION_ID=SID, CODEX_VERSION="0.174.0")
    for n, command in enumerate(re.findall(r"`([^`]+)`", prompt)):
        tool = dict(common, turn_id="t1", tool_name="Bash", tool_use_id="call_%d" % n, tool_input={"command": command})
        hooks("PreToolUse", dict(tool, hook_event_name="PreToolUse"), "Bash")
        ran = subprocess.run([os.environ["STANDIN_BASH"], "-c", command], cwd=here, env=env, text=True, capture_output=True, timeout=300)
        lines.append({"timestamp": ts(), "type": "response_item", "payload": {"type": "function_call", "name": "exec_command",
                      "arguments": json.dumps({"cmd": command, "workdir": here}), "call_id": "call_%d" % n}})
        hooks("PostToolUse", dict(tool, hook_event_name="PostToolUse", tool_response=ran.stdout + ran.stderr), "Bash")
    week = {"used_percent": 12.0, "window_minutes": 10080, "resets_at": int(time.time()) + 3 * 86400}
    lines.append({"timestamp": ts(), "type": "event_msg", "payload": {"type": "token_count", "info": {
        "total_token_usage": USAGE, "last_token_usage": USAGE, "model_context_window": 400000},
        "rate_limits": {"limit_id": "codex", "primary": week, "secondary": None}}})
    hooks("Stop", dict(common, hook_event_name="Stop", turn_id="t1", stop_hook_active=False, last_assistant_message="done"))
    out.write_bytes("".join(dumps(l) + "\n" for l in lines).encode("utf-8"))


if argv == ["--version"]:
    print("codex-cli 0.174.0")
elif argv == ["--help"]:
    print(HELP)
elif argv == ["exec", "--help"]:
    print(EXEC_HELP)
elif argv == ["login", "status"]:
    print("Logged in using ChatGPT", file=sys.stderr)
elif argv[:1] == ["exec"]:
    assert "--json" in argv and "--trust" in argv, argv
    with open(str(cfg), "a", encoding="utf-8") as f:
        f.write("\n[projects.'%s']\ntrust_level = \"trusted\"\n" % here)
    session(argv[-1])
    for event in ({"type": "thread.started", "thread_id": SID}, {"type": "turn.started"},
                  {"type": "item.completed", "item": {"id": "item_1", "type": "agent_message", "text": "done"}},
                  {"type": "turn.completed", "usage": {k: USAGE[k] for k in ("input_tokens", "cached_input_tokens",
                                                                             "output_tokens", "reasoning_output_tokens")}}):
        print(json.dumps(event))
else:
    print("stand-in codex: unknown command %s" % argv, file=sys.stderr)
    sys.exit(2)
'''


def stand_in(folder):
    folder.mkdir(parents=True)
    script = folder / "codex_stand_in.py"
    script.write_text(STAND_IN, encoding="utf-8")
    py = Path(sys.executable).as_posix()
    if os.name == "nt":
        (folder / "codex.cmd").write_text('@"%s" "%s" %%*\r\n' % (py, script.as_posix()), encoding="utf-8")
    else:
        wrapper = folder / "codex"
        wrapper.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (py, script), encoding="utf-8")
        wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return folder


def the_measure_step_runs_against_a_stand_in(r):
    bash = resolve_binary("bash")
    home = r.scratch / "measure-home"
    chome = home / ".codex"
    chome.mkdir(parents=True)
    user_cfg = 'model = "gpt-6-luna"\n'
    (chome / "config.toml").write_bytes(user_cfg.encode("utf-8"))
    tmp = r.scratch / "measure-tmp"
    tmp.mkdir()
    fake = stand_in(r.scratch / "measure-bin")
    env = dict(r.env, HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(chome), TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp),
               STANDIN_BASH=bash, PATH=str(fake) + os.pathsep + r.env.get("PATH", ""))
    # What a person may have exported: the step runs Codex without them (nobody sets the identity).
    env.update(UAK_HARNESS="claude-code", UAK_MODEL="someone-elses-model", UAK_AGENT="codex-mac", CLAUDECODE="1")
    for k in ("CODEX_SESSION_ID", "CODEX_VERSION", "CODEX_SANDBOX", "CODEX_THREAD_ID"):
        env.pop(k, None)
    runner = str(r.package.parent / "scripts/codex_proof.py")
    began = time.monotonic()
    res = subprocess.run([sys.executable, runner, "measure"], capture_output=True, text=True, errors="replace", env=env,
                         stdin=subprocess.DEVNULL, timeout=900, cwd=str(r.scratch))
    took = time.monotonic() - began
    out = res.stdout + res.stderr
    expect(res.returncode == 0, "step measure passes against the stand-in: expected rc 0, found %d\n%s" % (res.returncode, out[-4000:]))
    files = sorted((home / "uak-codex-proof").glob("measure-*.json"))
    expect(len(files) == 1, "one result file: found %s" % files)
    text = files[0].read_text(encoding="utf-8")
    data = json.loads(text)
    steps = {s["name"]: s for s in data["steps"]}
    want = ["codex_version", "codex_help", "codex_exec_help", "flags", "login_status", "project", "remote", "exec",
            "hook_session_start", "harness_recorded", "model_recorded", "ledger_harness", "rollout_found",
            "rollout_token_count", "rollout_rate_limits", "tokens_read", "pace_read", "codex_config_unchanged"]
    expect(list(steps) == want, "the steps, in order: expected %s, found %s" % (want, list(steps)))
    bad = [s for s in data["steps"] if s["result"] != "pass"]
    expect(not bad, "every step passes: found %s" % bad)
    facts = {f["name"]: f["value"] for f in data["facts"]}
    for name, value in (("harness_recorded", "codex"), ("model_recorded", LEAD), ("ledger.next.harness", "codex"),
                        ("ledger.hook.harness", "codex"), ("hook.SessionStart.model", LEAD),
                        ("env.shell", "CODEX_SESSION_ID/CODEX_VERSION"), ("env.hook", "none"),
                        ("transcript_is_rollout", "yes"), ("rollout.token_count", "yes"), ("rollout.rate_limits", "yes"),
                        ("rollout.primary.window_minutes", 10080), ("rollout.secondary", "null"),
                        ("rollout.total.input", 1200), ("rollout.total.cached", 800), ("rollout.total.output", 90),
                        ("tokens.codex.input", 400), ("tokens.codex.cache_read", 800), ("tokens.codex.output", 90),
                        ("tokens.codex.sessions", 1), ("pace.windows", "codex-7d-only"), ("turn_completed_matches_rollout", "yes"),
                        ("identity_variables_removed", 4)):
        expect(facts.get(name) == value, "fact %s: expected %r, found %r" % (name, value, facts.get(name)))
    for secret in (str(home), home.as_posix(), str(tmp), "019b2222", "rollout-", "Logged in"):
        expect(secret not in text and secret not in res.stdout, "the result and the block hold no %r" % secret)
    expect((chome / "config.toml").read_bytes() == user_cfg.encode("utf-8"), "the user's config.toml is as before, byte for byte")
    block = res.stdout.split("----- paste", 1)[-1]
    for line in ("step measure: PASS", "PASS harness_recorded codex", "PASS tokens_read", "fact pace.windows = codex-7d-only"):
        expect(line in block, "the block shows %r:\n%s" % (line, res.stdout[-3000:]))
    return "%.1fs, %d steps" % (took, len(steps))


TESTS = [codex_is_told_by_its_session_variables, the_four_places_answer_alike, tokens_count_a_codex_session_on_its_task,
         pace_reads_a_weekly_only_window, missing_codex_data_is_said, the_dashboard_shows_codex_and_its_model,
         claude_code_payloads_are_unchanged, the_measure_step_runs_against_a_stand_in]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-codex-measure-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
            sys.stdout.flush()
    print("CODEX_IDENTITY_MEASURE_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
