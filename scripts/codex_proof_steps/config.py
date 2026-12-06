"""Step `config` (UAK-329): does today's Codex load the files the kit installs, and what do its hook payloads look like?

    python3 scripts/codex_proof.py config

In a throwaway Git folder with the kit installed (install.sh --harness codex), with documented commands and flags only:
1. `codex --help` and `codex exec --help`, recorded as the commands and flags found (and a digest of each text), so the
   later steps know that --trust, --json and --sandbox exist on the installed version;
2. `codex login status`: its exit code only (it prints the kind of sign-in; nothing of it is kept);
3. `codex mcp list --json` in the folder before it is trusted: only whether the kit's `uak` server is listed;
4. one `codex exec --trust --json --sandbox workspace-write` in the folder (and --dangerously-bypass-hook-trust when the
   installed version has it: a project hook runs only after the person trusts its hash in /hooks, which a run with no
   one at the keyboard cannot do; the flag lasts for this one run, and it also runs, untrusted, any hook the person
   has at user level in ~/.codex: fact user_hooks says yes or no, never what they are), with a recorder hook added
   beside the kit's own hooks for SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, SubagentStart and Stop; the
   prompt asks for one `git status` and one question to the uak-scout subagent; seconds and tokens come from the turn.completed events;
5. `codex mcp list --json` again, now that --trust saved the folder's trust: the `uak` server must be listed;
6. per hook event: whether the recorder ran, the key names and JSON types of the payload (no value), for the tool events
   the tool's name, tool_input's keys and whether tool_input.command is a string or a list. UAK-330 and UAK-332 read this.
--trust writes the folder's trust into the person's config.toml; the runner puts the file back afterwards."""

EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "SubagentStart", "Stop")
PROMPT = ("Run exactly one shell command: git status. Then use the uak-scout subagent once to answer this question: "
          "which files are at the top level of this folder. Then reply with the single word done.")
EXEC_FLAGS = ("--trust", "--json", "--sandbox", "--dangerously-bypass-hook-trust", "--skip-git-repo-check",
              "--output-last-message", "--ephemeral", "--add-dir", "--cd", "--model")
NEEDED = ("--trust", "--json", "--sandbox")
COMMANDS = ("exec", "login", "mcp", "execpolicy", "review")
UPDATE = ("Codex is older than the kit needs: update it (npm install -g @openai/codex@latest, or brew upgrade --cask "
          "codex) and run this command again.")
LATER = ("login_status", "project", "mcp_list_before_trust", "exec", "mcp_list_trusted") + tuple("hook_" + e for e in EVENTS)


def digest(text):
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def has_flag(text, flag):
    import re
    return re.search(r"(^|[\s,])" + re.escape(flag) + r"([\s=<,]|$)", text, re.M) is not None


def has_command(text, name):
    import re
    return re.search(r"^\s+" + re.escape(name) + r"\s", text, re.M) is not None


def servers(proof, project):
    """(ran, listed, enabled) for the uak server in `codex mcp list --json`; only that server's name is looked at."""
    import json
    ran = proof.codex_run(["mcp", "list", "--json"], cwd=project, timeout=120)
    try:
        entries = json.loads(ran.stdout)
    except ValueError:
        return ran, None, None
    if not isinstance(entries, list):
        return ran, None, None
    uak = [e for e in entries if isinstance(e, dict) and e.get("name") == "uak"]
    return ran, bool(uak), bool(uak and uak[0].get("enabled") is True)


def run(proof, args):
    if args:
        proof.stop("Step config takes no arguments: run python3 scripts/codex_proof.py config")
    top = proof.codex_run(["--help"])
    proof.check("codex_help", top.returncode == 0, "ok", "exit-%d" % top.returncode, top.seconds)
    proof.fact("codex_help_sha256", digest(top.stdout))
    for name in COMMANDS:
        proof.fact("command:" + name, "pass" if has_command(top.stdout, name) else "fail")
    ex = proof.codex_run(["exec", "--help"])
    proof.check("codex_exec_help", ex.returncode == 0, "ok", "exit-%d" % ex.returncode, ex.seconds)
    proof.fact("codex_exec_help_sha256", digest(ex.stdout))
    for flag in EXEC_FLAGS:
        proof.fact("exec_flag:" + flag, "pass" if has_flag(ex.stdout, flag) else "fail")
    missing = [f for f in NEEDED if not has_flag(ex.stdout, f)]
    proof.check("flags", not missing, "trust-json-sandbox", "missing" + "".join(missing))
    if missing:
        proof.skip(LATER, "flags-missing")
        proof.stop(UPDATE)

    if has_command(top.stdout, "login"):
        login = proof.codex_run(["login", "status"], timeout=60)
        signed_in = proof.check("login_status", login.returncode == 0, "exit-0", "exit-%d" % login.returncode, login.seconds)
    else:
        signed_in = proof.record("login_status", "skip", "no-login-command") or True
    if not signed_in:
        proof.skip(LATER[1:], "not-signed-in")
        proof.stop("Codex is not signed in: run codex, choose Sign in with ChatGPT, then run this command again.")

    project = proof.project()
    if project is None:
        proof.skip(LATER[2:], "no-project")
        proof.stop()
    proof.add_recording_hooks(project, EVENTS)

    ran, listed, _ = servers(proof, project)
    proof.check("mcp_list_before_trust", listed is not None, "uak-listed" if listed else "uak-not-listed",
                "not-json-exit-%d" % ran.returncode, ran.seconds)
    proof.fact("mcp.uak_before_trust", "unknown" if listed is None else "yes" if listed else "no")

    flags = ["--trust", "--json", "--sandbox", "workspace-write"]
    bypass = has_flag(ex.stdout, "--dangerously-bypass-hook-trust")
    if bypass:
        flags.append("--dangerously-bypass-hook-trust")
    proof.fact("exec.ran", ":".join(["exec"] + flags))
    proof.fact("hook_trust", "bypassed-for-this-run" if bypass else "not-bypassed")
    # --dangerously-bypass-hook-trust skips the trust check of EVERY enabled hook for this one run: the project's (the
    # kit's and the recorder) and also the hooks the person has at user level (~/.codex/hooks.json or [hooks] in
    # ~/.codex/config.toml), which then run too. Whether there are such hooks is recorded as yes/no, never their content,
    # so a reader of the block knows whether anything of the person's own ran.
    proof.fact("hook_trust_bypass_covers", "project-and-user-hooks" if bypass else "none")
    proof.fact("user_hooks", proof.user_hooks())
    session = proof.codex_exec(project, flags, PROMPT)
    ok = session.returncode == 0 and session.turns > 0 and not session.timed_out
    why = "timeout" if session.timed_out else "exit-%d" % session.returncode if session.returncode else "no-turn-completed"
    proof.check("exec", ok, "ok", why, session.seconds, session.tokens)
    proof.fact_list("exec.events", session.event_types)
    proof.fact_list("exec.items", session.item_types)
    proof.fact("trust_saved_in_user_config", "yes" if proof.user_config_changed() else "no")
    if not ok:
        proof.hint("codex exec did not finish a turn: run codex once in a terminal to see whether it asks for anything "
                   "(sign-in, an update), then run this command again.")

    ran, listed, enabled = servers(proof, project)
    proof.check("mcp_list_trusted", bool(listed), "uak-listed", "uak-not-listed" if listed is not None else
                "not-json-exit-%d" % ran.returncode, ran.seconds)
    proof.fact("mcp.uak_after_trust", "unknown" if listed is None else "yes" if listed else "no")
    proof.fact("mcp.uak_enabled", "yes" if enabled else "no")

    records = proof.hook_records(project)
    for event in EVENTS:
        calls = [r for r in records if r.get("event") == event]
        chosen = calls[0] if calls else None
        if event in ("PreToolUse", "PostToolUse"):
            git = [r for r in calls if r.get("git_status")]
            chosen = git[0] if git else chosen
        reason = "ran" if not event.startswith("Pre") and not event.startswith("Post") else "ran-on-git-status"
        if chosen and event in ("PreToolUse", "PostToolUse") and not chosen.get("git_status"):
            reason = "ran-not-on-git-status"
        proof.check("hook_" + event, chosen is not None, reason,
                    "no-subagent-or-hook-did-not-run" if event == "SubagentStart" else "hook-did-not-run")
        proof.fact("hook.%s.calls" % event, len(calls))
        if not chosen:
            continue
        proof.fact_list("hook.%s.keys" % event, ["%s:%s" % kv for kv in sorted(chosen.get("keys", {}).items())])
        if chosen.get("unreadable_keys"):
            proof.fact("hook.%s.unreadable_keys" % event, chosen["unreadable_keys"])
        if chosen.get("model") and event in ("SessionStart", "SubagentStart"):
            proof.fact("hook.%s.model" % event, chosen["model"])
        if chosen.get("tool_name"):
            proof.fact("hook.%s.tool_name" % event, chosen["tool_name"])
        if isinstance(chosen.get("tool_input"), dict):
            proof.fact_list("hook.%s.tool_input" % event, ["%s:%s" % kv for kv in sorted(chosen["tool_input"].items())])
            proof.fact("hook.%s.command_shape" % event, chosen.get("command_shape") or "none")
    if not records:
        proof.hint("No hook ran: check that hooks are not turned off in your Codex config ([features] hooks = false), "
                   "then paste this block on the pull request as it is.")
