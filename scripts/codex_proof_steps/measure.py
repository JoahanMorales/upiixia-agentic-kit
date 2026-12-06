"""Step `measure` (UAK-332): is a real Codex session recorded as Codex with its model, and does its spend reach
`uak tokens` and `uak pace`, with nobody setting UAK_HARNESS, UAK_MODEL or UAK_AGENT?

    python3 scripts/codex_proof.py measure

In a throwaway Git folder with the kit installed (install.sh --harness codex) and a bare remote beside it (no account,
no network), one `codex exec --trust --json --sandbox workspace-write --add-dir <the folder's .git>` (and
--dangerously-bypass-hook-trust when the installed version has it, as step config) asks for two shell commands:
`bash .uak/bin/uak next` and a script that writes the NAMES of the Codex and harness variables its shell has (never
their values). The identity variables a person may have exported (UAK_HARNESS, UAK_MODEL, UAK_AGENT, UAK_HUMAN,
CLAUDECODE, and any CODEX_ session variable of a Codex the runner was started from) are taken out of what Codex gets:
fact identity_variables_removed counts them. A probe hook beside the kit's own keeps, for SessionStart and PostToolUse,
the names of those variables in a hook's environment, the payload's model, and the payload's transcript_path inside the
throwaway folder only (compared with the rollout file, then deleted with the folder; the result holds yes or no).

Recorded (numbers, model names and variable names only; never a path, a session id or transcript text):
  - harness_recorded, model_recorded: what the session-start hook left in the folder's git dir (uak-harness, uak-model);
  - ledger_harness: the harness on the command ledger line `uak next` wrote (fact ledger.hook.harness: the hook's own
    uak calls);
  - rollout_found: a file under $CODEX_HOME/sessions written during the run whose session_meta cwd is the folder;
    rollout_token_count and rollout_rate_limits: whether it holds a whole token_count event and a rate-limit window; the
    key names of info.total_token_usage and rate_limits, each window's window_minutes, the last cumulative counts;
  - tokens_read: what `uak tokens --json --by harness` reads for codex equals the rollout's last count (input - cached,
    cached, output); pace_read: `uak pace --json`'s level and the names of its Codex windows;
  - turn_completed_matches_rollout: the turn.completed usage of --json against the rollout's count.
What it does not decide: whether a model name is right (it is Codex's own, kept when it matches [a-z0-9][a-z0-9.-]*)."""
import json
import os
import re
import sys
import time
from pathlib import Path

EXEC_FLAGS = ("--trust", "--json", "--sandbox", "--add-dir", "--dangerously-bypass-hook-trust")
NEEDED = ("--trust", "--json", "--sandbox")
# Variables whose names (never values) the probes keep: the ones the kit reads to tell a harness, and Codex's own.
PROBED = ("CODEX_SESSION_ID", "CODEX_VERSION", "CODEX_THREAD_ID", "CODEX_SANDBOX", "CODEX_CI", "CLAUDECODE",
          "CLAUDE_PLUGIN_ROOT", "UAK_HARNESS", "UAK_MODEL", "UAK_AGENT")
# What a person may have exported, taken out of Codex's environment: nobody sets the identity in this run.
UNSET = ("UAK_HARNESS", "UAK_MODEL", "UAK_AGENT", "UAK_HUMAN", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_SESSION_ID",
         "CODEX_VERSION", "CODEX_THREAD_ID", "CODEX_SANDBOX")
PROMPT = ("Run exactly these two shell commands in this folder, one after the other, and nothing else: "
          "`bash .uak/bin/uak next` and then `bash .uak-proof/names.sh shell`. Do not edit any file. "
          "Then reply with the single word done.")
MODEL = re.compile(r"^[a-z0-9][a-z0-9.-]{0,40}$")
KEY = re.compile(r"^[A-Za-z0-9_]{1,40}$")
LATER = ("project", "remote", "exec", "hook_session_start", "harness_recorded", "model_recorded", "ledger_harness",
         "rollout_found", "rollout_token_count", "rollout_rate_limits", "tokens_read", "pace_read")
UPDATE = ("Codex is older than the kit needs: update it (npm install -g @openai/codex@latest, or brew upgrade --cask "
          "codex) and run this command again.")
NAMES_SH = """#!/usr/bin/env bash
# Names of the variables set in this shell, never their values (UAK-332, step measure).
out=.uak-proof/env-${1:-shell}.txt
: > "$out.part"
for n in %s; do eval "v=\\${$n:-}"; [ -z "$v" ] || printf '%%s\\n' "$n" >> "$out.part"; done
mv -f "$out.part" "$out"
""" % " ".join(PROBED)


def has_flag(text, flag):
    return re.search(r"(^|[\s,])" + re.escape(flag) + r"([\s=<,]|$)", text, re.M) is not None


def has_command(text, name):
    return re.search(r"^\s+" + re.escape(name) + r"\s", text, re.M) is not None


def probe_main(argv):
    """`measure.py --probe DIR EVENT`, run by Codex as a hook: variable names, the model, the transcript path (kept in the
    throwaway folder only). Silent, always exit 0."""
    try:
        folder, event = Path(argv[0]), re.sub(r"[^A-Za-z]", "", argv[1])[:30]
        data = json.loads(sys.stdin.read() or "{}")
        data = data if isinstance(data, dict) else {}
        model = data.get("model") if isinstance(data.get("model"), str) else ""
        rec = {"env": [n for n in PROBED if os.environ.get(n)], "model": model if MODEL.match(model) else "",
               "transcript": data.get("transcript_path") if isinstance(data.get("transcript_path"), str) else "",
               "keys": sorted(k for k in data if isinstance(k, str) and KEY.match(k))}
        with open(str(folder / ("hook-%s.json" % event)), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except Exception:  # noqa: BLE001 - a probe must never change what Codex does
        pass
    return 0


def first_line(path):
    try:
        with open(str(path), "r", encoding="utf-8", errors="replace") as f:
            return f.readline().strip()
    except OSError:
        return ""


def read_lines(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


def add_probes(proof, project, out):
    """The names script, and one probe hook per event beside the kit's own in .codex/hooks.json."""
    (out / "names.sh").write_text(NAMES_SH, encoding="utf-8")
    command = " ".join(quote(p) for p in (Path(sys.executable).as_posix(), Path(__file__).resolve().as_posix(),
                                          "--probe", out.as_posix()))
    path = project / ".codex" / "hooks.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for event in ("SessionStart", "PostToolUse"):
        data.setdefault("hooks", {}).setdefault(event, []).append(
            {"hooks": [{"type": "command", "command": command + " " + event, "timeout": 30, "statusMessage": "uak proof probe"}]})
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def quote(text):
    import shlex
    return shlex.quote(text)


def probe_records(out, event):
    recs = []
    for line in read_lines(out / ("hook-%s.json" % event)):
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            recs.append(rec)
    return recs


def ledger(project):
    """(harness of the agent's `next` line, harness of the hook's own lines) from the command ledger."""
    agent = hook = "none"
    for line in read_lines(project / ".git" / "uak-ledger.pending"):
        f = line.split("\t")
        if len(f) < 8 or not re.match(r"^[A-Za-z0-9._-]{1,40}$", f[7]):
            continue
        if f[1] == "next":
            agent = f[7]
        elif f[1].startswith("hook-"):
            hook = f[7]
    return agent, hook


def find_rollout(proof, project, since):
    """The rollout file of this run: under $CODEX_HOME/sessions, written since the run began, its session_meta cwd the
    folder. None when there is none."""
    env = proof.env  # the runner's rule (codex_proof.codex_home): CODEX_HOME, else ~/.codex
    root = Path(env.get("CODEX_HOME") or os.path.join(env.get("HOME") or os.path.expanduser("~"), ".codex")) / "sessions"
    want = os.path.realpath(str(project))
    best = None
    for path in root.rglob("rollout-*.jsonl") if root.is_dir() else []:
        try:
            if path.stat().st_mtime < since - 5:
                continue
        except OSError:
            continue
        try:
            meta = json.loads(first_line(path))
        except ValueError:
            continue
        cwd = (meta.get("payload") or {}).get("cwd") if isinstance(meta, dict) else None
        if isinstance(cwd, str) and os.path.realpath(cwd) == want:
            best = path
    return best


def read_rollout(path):
    """What the rollout holds, as numbers and key names: whole token_count events (the last one's counts), rate limits."""
    out = {"lines": 0, "types": [], "token_count": 0, "rate_limit_key": False, "windows": None, "total": None,
           "total_keys": [], "rate_keys": [], "usage_records": 0}
    for line in read_lines(path):
        out["lines"] += 1
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if not isinstance(item, dict):
            continue
        payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
        kind = item.get("type") if isinstance(item.get("type"), str) else "?"
        sub = payload.get("type") if isinstance(payload.get("type"), str) else ""
        name = kind + (":" + sub if sub and kind == "event_msg" else "")
        if re.match(r"^[a-z_:]{1,60}$", name) and name not in out["types"]:
            out["types"].append(name)
        if kind == "token_usage_record":
            out["usage_records"] += 1
        if kind != "event_msg" or sub != "token_count":
            continue
        info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
        total = info.get("total_token_usage") if isinstance(info.get("total_token_usage"), dict) else None
        if total is not None:
            out["token_count"] += 1
            out["total_keys"] = sorted(k for k in total if KEY.match(str(k)))
            out["total"] = {k: total.get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens",
                                                      "reasoning_output_tokens")}
        if "rate_limits" in payload:
            out["rate_limit_key"] = True
            rl = payload.get("rate_limits")
            if isinstance(rl, dict):
                out["rate_keys"] = sorted(k for k in rl if KEY.match(str(k)))
                wins = {}
                for w in ("primary", "secondary"):
                    v = rl.get(w)
                    wins[w] = v.get("window_minutes") if isinstance(v, dict) else None
                if any(isinstance(v, int) for v in wins.values()):
                    out["windows"] = wins
    return out


def number(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def run(proof, args):
    if args:
        proof.stop("Step measure takes no arguments: run python3 scripts/codex_proof.py measure")
    removed = [k for k in UNSET if proof.env.pop(k, None) is not None]
    proof.fact("identity_variables_removed", len(removed))
    top = proof.codex_run(["--help"])
    proof.check("codex_help", top.returncode == 0, "ok", "exit-%d" % top.returncode, top.seconds)
    ex = proof.codex_run(["exec", "--help"])
    proof.check("codex_exec_help", ex.returncode == 0, "ok", "exit-%d" % ex.returncode, ex.seconds)
    missing = [f for f in NEEDED if not has_flag(ex.stdout, f)]
    proof.check("flags", not missing, "trust-json-sandbox", "missing" + "".join(missing))
    if missing:
        proof.skip(("login_status",) + LATER, "flags-missing")
        proof.stop(UPDATE)
    if has_command(top.stdout, "login"):
        login = proof.codex_run(["login", "status"], timeout=60)
        signed_in = proof.check("login_status", login.returncode == 0, "exit-0", "exit-%d" % login.returncode, login.seconds)
    else:
        signed_in = proof.record("login_status", "skip", "no-login-command") or True
    if not signed_in:
        proof.skip(LATER, "not-signed-in")
        proof.stop("Codex is not signed in: run codex, choose Sign in with ChatGPT, then run this command again.")

    project = proof.project()
    if project is None:
        proof.skip(LATER[1:], "no-project")
        proof.stop()
    # A bare remote in the throwaway folder: `uak next` reads claims as in a team project; nothing leaves this computer.
    began = time.monotonic()
    remote = proof.throwaway("remote.git")
    ok = all(r.returncode == 0 for r in (proof.git_run(remote.parent, "clone", "-q", "--bare", project.as_posix(), remote.as_posix()),
                                         proof.git_run(project, "remote", "add", "origin", remote.as_posix()),
                                         proof.git_run(project, "fetch", "-q", "origin")))
    proof.check("remote", ok, "bare-local", "git-failed", time.monotonic() - began)
    # The black box off in this folder: its flush would move the command ledger to claims before it is read here. The
    # kit reads the first Blackbox: line (lib/config.sh), so the installed one is replaced.
    pm = project / ".uak" / "PROJECT.md"
    text = pm.read_text(encoding="utf-8")
    text, n = re.subn(r"(?m)^Blackbox:.*$", "Blackbox: off", text)
    pm.write_text(text if n else text.rstrip("\n") + "\nBlackbox: off\n", encoding="utf-8")
    gd = project / ".git"
    (gd / "uak-tokens.published").write_text("%d\n" % int(time.time()), encoding="utf-8")  # no publish job left running
    out = project / ".uak-proof"
    out.mkdir(parents=True, exist_ok=True)
    add_probes(proof, project, out)

    flags = ["--trust", "--json", "--sandbox", "workspace-write"]
    shown = list(flags)
    if has_flag(ex.stdout, "--add-dir"):
        flags += ["--add-dir", gd.as_posix()]  # as setup does: the sandbox must write the project's .git
        shown += ["--add-dir", "GITDIR"]
    if has_flag(ex.stdout, "--dangerously-bypass-hook-trust"):
        flags.append("--dangerously-bypass-hook-trust")
        shown.append("--dangerously-bypass-hook-trust")
    proof.fact("exec.ran", ":".join(["exec"] + shown))
    proof.fact("user_hooks", proof.user_hooks())
    started_at = time.time()
    session = proof.codex_exec(project, flags, PROMPT)
    ok = session.returncode == 0 and session.turns > 0 and not session.timed_out
    why = "timeout" if session.timed_out else "exit-%d" % session.returncode if session.returncode else "no-turn-completed"
    proof.check("exec", ok, "ok", why, session.seconds, session.tokens)

    starts = probe_records(out, "SessionStart")
    proof.check("hook_session_start", bool(starts), "ran", "hook-did-not-run")
    hook_model = starts[0]["model"] if starts and starts[0].get("model") else "none"
    proof.fact("hook.SessionStart.model", hook_model)
    hook_env = sorted({n for rec in starts + probe_records(out, "PostToolUse") for n in rec.get("env", []) if n in PROBED},
                      key=PROBED.index)
    proof.fact("env.hook", "/".join(hook_env) or "none")
    shell_env = [n for n in read_lines(out / "env-shell.txt") if n in PROBED]
    proof.fact("env.shell", "/".join(shell_env) or ("none" if (out / "env-shell.txt").is_file() else "not-run"))

    harness = first_line(gd / "uak-harness")
    harness = harness if re.match(r"^[a-z-]{1,40}$", harness) else ("none" if not harness else "unreadable")
    proof.fact("harness_recorded", harness)
    proof.check("harness_recorded", harness == "codex", "codex", harness)
    model = first_line(gd / "uak-model")
    model = model if MODEL.match(model) else ("none" if not model else "unreadable")
    proof.fact("model_recorded", model)
    proof.check("model_recorded", model != "none" and model == hook_model, "as-the-session-payload",
                "none" if model == "none" else "not-the-session-model")
    agent_h, hook_h = ledger(project)
    proof.fact("ledger.next.harness", agent_h)
    proof.fact("ledger.hook.harness", hook_h)
    proof.check("ledger_harness", agent_h == "codex", "codex", agent_h)

    path = find_rollout(proof, project, started_at)
    proof.check("rollout_found", path is not None, "this-session", "none-under-codex-home-sessions")
    tp = [rec.get("transcript") for rec in starts if rec.get("transcript")]
    proof.fact("transcript_is_rollout", "unknown" if not tp or path is None else
               "yes" if os.path.realpath(tp[0]) == os.path.realpath(str(path)) else "no")
    if path is None:
        proof.skip(LATER[-4:], "no-rollout")
        proof.hint("No rollout file of this session was found under ~/.codex/sessions: paste this block on the pull "
                   "request as it is (it says what Codex did write).")
        return
    seen = read_rollout(path)
    proof.fact("rollout.lines", seen["lines"])
    proof.fact_list("rollout.types", seen["types"])
    proof.fact("rollout.token_usage_records", seen["usage_records"])
    proof.fact("rollout.token_count", "yes" if seen["token_count"] else "no")
    proof.check("rollout_token_count", seen["token_count"] > 0, "whole-token-count", "no-token-count")
    proof.fact_list("rollout.total_keys", seen["total_keys"] or ["none"])
    total = seen["total"] or {}
    for mine, theirs in (("input", "input_tokens"), ("cached", "cached_input_tokens"), ("output", "output_tokens"),
                         ("reasoning", "reasoning_output_tokens")):
        if number(total.get(theirs)) is not None:
            proof.fact("rollout.total." + mine, total[theirs])
    proof.fact_list("rollout.rate_limit_keys", seen["rate_keys"] or ["none"])
    wins = seen["windows"]
    if wins:
        proof.fact("rollout.rate_limits", "yes")
        for w in ("primary", "secondary"):
            if number(wins.get(w)) is not None:
                proof.fact("rollout.%s.window_minutes" % w, wins[w])
            else:
                proof.fact("rollout.%s" % w, "null")
        proof.record("rollout_rate_limits", "pass", "window")
    elif seen["rate_limit_key"]:
        proof.fact("rollout.rate_limits", "null")
        proof.record("rollout_rate_limits", "skip", "no-window-in-rollout")
    else:
        proof.fact("rollout.rate_limits", "no")
        proof.record("rollout_rate_limits", "fail", "no-rate-limits-key")
    tok = session.tokens
    same = all(number(total.get(k)) == tok[m] for m, k in (("input", "input_tokens"), ("cached", "cached_input_tokens"),
                                                          ("output", "output_tokens")))
    proof.fact("turn_completed_matches_rollout", "yes" if same and total else "no")

    ran = proof.run([proof.bash, ".uak/bin/tokens", "--json", "--by", "harness"], cwd=project, timeout=300)
    try:
        rows = {r.get("key"): r for r in json.loads(ran.stdout)}
    except (ValueError, AttributeError, TypeError):
        rows = None
    row = (rows or {}).get("codex") or {}
    for k in ("sessions", "input", "cache_read", "output"):
        if number(row.get(k)) is not None:
            proof.fact("tokens.codex." + k, row[k])
    want = None
    if all(number(total.get(k)) is not None for k in ("input_tokens", "cached_input_tokens", "output_tokens")):
        want = (total["input_tokens"] - total["cached_input_tokens"], total["cached_input_tokens"], total["output_tokens"])
    got = tuple(row.get(k) for k in ("input", "cache_read", "output"))
    proof.check("tokens_read", want is not None and got == want, "equals-rollout",
                "not-json" if rows is None else "no-codex-row" if not row else "differs-from-rollout", ran.seconds)
    if "Codex data was not found" in ran.stderr:
        proof.fact("tokens.said", "codex-data-not-found")

    ran = proof.run([proof.bash, ".uak/bin/pace", "--json"], cwd=project, timeout=120)
    try:
        pace = json.loads(ran.stdout)
    except ValueError:
        pace = None
    if isinstance(pace, dict):
        level = pace.get("level") if isinstance(pace.get("level"), str) and re.match(r"^[a-z]{1,20}$", pace["level"]) else "?"
        proof.fact("pace.level", level)
        if isinstance(pace.get("ratio"), (int, float)) and not isinstance(pace.get("ratio"), bool) and pace["ratio"] >= 0:
            proof.fact("pace.ratio", pace["ratio"])
        found = re.findall(r"(codex-[A-Za-z0-9-]{1,30}) (\d{1,3})% used", str(pace.get("windows", "")))
        proof.fact("pace.windows", "/".join(n for n, _ in found) or "none")
        for n, used in found:
            proof.fact("pace.used." + n, int(used))
        if wins:
            proof.check("pace_read", bool(found), "codex-window", "no-codex-window", ran.seconds)
        else:
            proof.record("pace_read", "skip", "no-window-in-rollout", ran.seconds)
    else:
        proof.record("pace_read", "fail", "not-json-exit-%d" % ran.returncode, ran.seconds)


if __name__ == "__main__" and sys.argv[1:2] == ["--probe"]:
    sys.exit(probe_main(sys.argv[2:]))
