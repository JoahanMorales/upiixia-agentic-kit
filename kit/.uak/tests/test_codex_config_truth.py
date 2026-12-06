#!/usr/bin/env python3
"""UAK-329: the Codex files the kit installs are valid for today's Codex, and one command on a Codex computer proves they
load. Codex is never on the kit's machines nor in CI, so what is proved here is the offline half:

- the TOML the kit writes for Codex (.uak/settings/codex.*.toml, installed as .codex/config.toml, and the generated
  .codex/agents/*.toml) is checked key by key against Codex's own schema, kept as a fixture (SCHEMA_* below), by a small
  checker of types, enums and known keys (no new dependency; tomllib, so a Python older than 3.11 prints SKIP);
- a custom agent file sets none of the keys Codex does not read per agent, and an agent that must not edit is told so
  together with the fact that Codex does not enforce it;
- every model the kit names for Codex is on the models page of the day (DOCUMENTED_MODELS), and TIERS, the guard's
  tier_class and COSTS.md agree;
- the result writer of scripts/codex_proof.py refuses e-mail addresses, absolute paths, anything the kit's secret scan
  holds back and text of Codex's auth file, and writes nothing then;
- step `config` of scripts/codex_proof.py runs end to end against a stand-in `codex` on PATH (STAND_IN below, readable)
  that answers the documented commands and replays a recorded hook payload.

What only the Codex computer proves (python3 scripts/codex_proof.py config): that the installed Codex loads the project's
config, agents, MCP server and hooks, and what its hook payloads really look like.

Sources, read 2026-12-06: https://learn.chatgpt.com/docs/models, https://learn.chatgpt.com/docs/agent-configuration/subagents,
https://learn.chatgpt.com/docs/config-file/config-reference, https://learn.chatgpt.com/docs/hooks,
https://learn.chatgpt.com/docs/non-interactive-mode and SCHEMA_SOURCE."""
import argparse
import hashlib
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

try:
    import tomllib
except ImportError:  # Python 3.10 and older
    tomllib = None

SCHEMA_COMMIT = "4a7cc49a2350e06aed1fcda8125a043bc18ed36b"
SCHEMA_TAKEN = "2026-12-06"
SCHEMA_SOURCE = "https://raw.githubusercontent.com/openai/codex/%s/codex-rs/core/config.schema.json" % SCHEMA_COMMIT
SCHEMA_SHA256 = "c9e394a44a7834559de7578b7781f8bd1b7d3ff1eb34a2279311dcc0d61507c3"  # the file as downloaded
MODELS_PAGE = "https://learn.chatgpt.com/docs/models"
# The models page on 2026-12-06: these six, no -codex names; GPT-5.6 Sol and Terra left the picker on 2026-12-02 and the
# rest of the 5.x family is retired.
DOCUMENTED_MODELS = {"gpt-6.2-astra", "gpt-6.2-sol", "gpt-6-astra", "gpt-6.1-sol", "gpt-6.1-terra", "gpt-6-luna"}
# The subagents page: "Other session settings, including sandbox_mode, approval_policy, model_provider, and mcp_servers,
# don't override the parent configuration when placed in a custom agent file."
# The owner's price decision of 2026-12-06 (pricing page: GPT-6.2 Sol costs what GPT-6.1 Sol did, GPT-6.2 Astra less than
# GPT-6 Astra): a tier changes only by a new decision, never silently.
DECIDED_TIERS = {"fast": "gpt-6-luna", "balanced": "gpt-6.2-sol", "strong": "gpt-6.2-astra"}
PER_AGENT_IGNORED = ("sandbox_mode", "approval_policy", "mcp_servers", "model_provider")
AGENT_REQUIRED = ("name", "description", "developer_instructions")
NOT_ENFORCED = "Codex does not enforce"
SKIPPED = []


class Skip(Exception):
    pass


def kit_files(package):
    agents = sorted((package / ".codex/agents").glob("*.toml"))
    settings = sorted((package / ".uak/settings").glob("codex.*.toml"))
    return agents, settings


def load_scripts(package):
    """codex_proof and gen_harness from the checkout under test, without leaving __pycache__ behind."""
    sys.dont_write_bytecode = True
    scripts = str(package.parent / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import codex_proof  # noqa: E402
    import gen_harness  # noqa: E402
    return codex_proof, gen_harness


# ---------------------------------------------------------------- a small JSON Schema checker (draft 7, what Codex uses)

def resolve(schema, root):
    while "$ref" in schema:
        ref = schema["$ref"]
        expect(ref.startswith("#/definitions/"), "a reference the checker does not read: " + ref)
        schema = root["definitions"][ref.split("/")[-1]]
    return schema


TYPES = {
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "null": lambda v: v is None,
}


def check(value, schema, root, where="$"):
    """The problems of VALUE against SCHEMA, one sentence each (empty: valid)."""
    schema = resolve(schema, root)
    problems = []
    for sub in schema.get("allOf", []):
        problems += check(value, sub, root, where)
    for key in ("anyOf", "oneOf"):
        if key in schema:
            fits = sum(1 for sub in schema[key] if not check(value, sub, root, where))
            if fits == 0 or (key == "oneOf" and fits > 1):
                problems.append("%s: matches %d of the %s choices" % (where, fits, key))
    if "enum" in schema and value not in schema["enum"]:
        problems.append("%s: %r is not one of %s" % (where, value, schema["enum"]))
    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(TYPES[k](value) for k in kinds):
            return problems + ["%s: %r is not %s" % (where, value, "/".join(kinds))]
    if isinstance(value, dict):
        props = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in props:
                problems += check(item, props[key], root, where + "." + key)
            elif extra is False:
                problems.append("%s: unknown key %s" % (where, key))
            elif isinstance(extra, dict):
                problems += check(item, extra, root, where + "." + key)
        for key in schema.get("required", []):
            if key not in value:
                problems.append("%s: %s is required" % (where, key))
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for n, item in enumerate(value):
            problems += check(item, schema["items"], root, "%s[%d]" % (where, n))
    if TYPES["number"](value):
        if "minimum" in schema and value < schema["minimum"]:
            problems.append("%s: %r is below %r" % (where, value, schema["minimum"]))
        if "maximum" in schema and value > schema["maximum"]:
            problems.append("%s: %r is above %r" % (where, value, schema["maximum"]))
    if isinstance(value, str) and len(value) < schema.get("minLength", 0):
        problems.append("%s: shorter than %d" % (where, schema["minLength"]))
    return problems


def schema_fixture(package):
    path = package / ".uak/tests/fixtures/codex-config.schema.json"
    # A Windows checkout may give the file CRLF line ends (core.autocrlf): compare the LF bytes, as downloaded.
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    root = json.loads(raw.decode("utf-8"))
    comment = root.get("$comment", "")
    expect(SCHEMA_SOURCE in comment and SCHEMA_TAKEN in comment, "the fixture names its source and date: " + comment[:200])
    # Copied unchanged except for the $comment line: without it the bytes are the downloaded file's.
    lines = raw.split(b"\n")
    expect(lines[1].startswith(b'  "$comment": '), "the $comment is the fixture's second line")
    original = b"\n".join(lines[:1] + lines[2:])
    expect(hashlib.sha256(original).hexdigest() == SCHEMA_SHA256, "the fixture is the downloaded schema plus one line")
    return root


def codex_toml_matches_the_schema(r):
    if tomllib is None:
        raise Skip("tomllib needs Python 3.11 or newer; this is %d.%d" % sys.version_info[:2])
    root = schema_fixture(r.package)
    # The checker is not vacuous: each kind of mistake is caught.
    for bad, word in (({"sandbox_mode": "read-onl"}, "not one of"), ({"nope": 1}, "unknown key"),
                      ({"agents": {"max_concurrent_threads_per_session": 0}}, "below"),
                      ({"mcp_servers": {"uak": {"command": 3}}}, "is not string"),
                      ({"mcp_servers": {"uak": {"tool_timeout": 9}}}, "unknown key")):
        found = check(bad, root, root)
        expect(any(word in p for p in found), "the checker catches %r (%s): %s" % (bad, word, found))
    agents, settings = kit_files(r.package)
    expect(len(agents) == 6 and len(settings) == 2, "six agents and two settings files: %s %s" % (agents, settings))
    for path in settings:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        problems = check(data, root, root)
        expect(not problems, "%s against Codex's schema: %s" % (path.name, problems))
        expect(data["mcp_servers"]["uak"]["command"] == "git", "%s still starts the uak server" % path.name)
    for path in agents:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        for key in AGENT_REQUIRED:
            expect(isinstance(data.get(key), str) and data[key].strip(), "%s has %s" % (path.name, key))
        rest = {k: v for k, v in data.items() if k not in ("name", "description")}
        problems = check(rest, root, root)
        expect(not problems, "%s against Codex's schema: %s" % (path.name, problems))
    return "%d files, schema of %s" % (len(agents) + len(settings), SCHEMA_COMMIT[:12])


# ---------------------------------------------------------------- agents

def top_keys(text):
    """The top-level keys and tables of a TOML file written like the generated agents (no tomllib needed)."""
    keys, inside = [], False
    for line in text.splitlines():
        if inside:
            inside = '"""' not in line
            continue
        m = re.match(r"^\s*\[+\s*([A-Za-z0-9_.\"-]+)", line)
        if m:
            keys.append("[" + m.group(1))
            continue
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_.-]*)\s*=\s*(.*)$", line)
        if m:
            keys.append(m.group(1))
            inside = m.group(2).startswith('"""') and m.group(2).count('"""') == 1
    return keys


def claude_readonly(package):
    out = {}
    for src in (package / ".claude/agents").glob("*.md"):
        head = src.read_text(encoding="utf-8").split("---")[1]
        name = re.search(r"^name:\s*(\S+)", head, re.M).group(1)
        dis = re.search(r"^disallowedTools:\s*(.*)$", head, re.M)
        out[name] = bool(dis and "Edit" in dis.group(1))
    return out


def agents_set_no_per_agent_sandbox(r):
    agents, _ = kit_files(r.package)
    readonly = claude_readonly(r.package)
    expect(sorted(readonly) == sorted(p.stem for p in agents), "one Codex agent per Claude agent: %s" % sorted(readonly))
    for path in agents:
        text = path.read_text(encoding="utf-8")
        keys = top_keys(text)
        for key in AGENT_REQUIRED:
            expect(key in keys, "%s sets %s: %s" % (path.name, key, keys))
        for key in PER_AGENT_IGNORED:
            expect(key not in keys and "[" + key not in keys, "%s sets %s, which Codex does not read per agent" % (path.name, key))
        instructions = text.split('developer_instructions = """', 1)[1]
        if readonly[path.stem]:
            expect(NOT_ENFORCED in instructions and "must not edit" in instructions,
                   "%s must not edit and is told that Codex does not enforce it" % path.name)
    orch = (r.package / ".uak/docs/ORCHESTRATION.md").read_text(encoding="utf-8")
    expect(NOT_ENFORCED in orch and "sandbox_mode" in orch, "ORCHESTRATION.md says Codex does not enforce read-only agents")
    # The generator itself: no sandbox_mode for any agent; the warning only where the source forbids Edit.
    _, gen = load_scripts(r.package)
    for meta, warned in (({"name": "x", "description": "d", "disallowedTools": "Agent, Edit, Write"}, True),
                         ({"name": "y", "description": "d", "tools": "Read, Edit"}, False)):
        out = gen.codex(meta, "Body.\n", "fast")
        expect("sandbox_mode" not in out, "codex() writes no sandbox_mode: " + out)
        expect((NOT_ENFORCED in out) == warned, "the warning follows disallowedTools (%s): %s" % (warned, out))
    return "%d agents, %d told" % (len(agents), sum(readonly.values()))


# ---------------------------------------------------------------- models

DISPLAY = re.compile(r"\bGPT-(\d+(?:\.\d+)?)\s+(Luna|Sol|Terra|Astra)\b")
MODEL_ID = re.compile(r"\bgpt-\d[A-Za-z0-9.-]*[A-Za-z0-9]")


def named_models(text):
    found = {m.group(0).lower() for m in MODEL_ID.finditer(text)}
    found |= {"gpt-%s-%s" % (m.group(1), m.group(2).lower()) for m in DISPLAY.finditer(text)}
    return found


def display(model):
    m = re.match(r"^gpt-(\d+(?:\.\d+)?)-(\w+)$", model)
    return "GPT-%s %s" % (m.group(1), m.group(2).capitalize())


def models_are_on_the_documented_list(r):
    agents, settings = kit_files(r.package)
    docs = [r.package / ".uak/docs/COSTS.md", r.package / ".uak/docs/ORCHESTRATION.md"]
    for path in agents + settings + docs:
        text = path.read_text(encoding="utf-8")
        expect(not re.search(r"\b(gpt|GPT)-5", text), "%s still names a retired GPT-5 model" % path.name)
        unknown = named_models(text) - DOCUMENTED_MODELS
        expect(not unknown, "%s names models that are not on %s: %s" % (path.name, MODELS_PAGE, sorted(unknown)))
    _, gen = load_scripts(r.package)
    costs = docs[0].read_text(encoding="utf-8")
    orch = docs[1].read_text(encoding="utf-8")
    bash = resolve_binary("bash")
    guard = str(r.package / ".uak/bin/guard")
    tier_of = lambda m: subprocess.run([bash, guard, "tier", m], capture_output=True, text=True, cwd=str(r.scratch)).stdout.strip()
    expect({tier: row[0] for tier, row in gen.TIERS.items()} == DECIDED_TIERS, "TIERS follows the owner's decision: %s" % gen.TIERS)
    for path in settings:  # the lead is the balanced tier, the default subagent the fast one
        text = path.read_text(encoding="utf-8")
        lead = re.search(r'^model = "([^"]+)"', text, re.M)
        swarm = re.search(r'^default_subagent_model = "([^"]+)"', text, re.M)
        expect(lead and lead.group(1) == DECIDED_TIERS["balanced"] and swarm and swarm.group(1) == DECIDED_TIERS["fast"],
               "%s: lead %s and subagents %s" % (path.name, lead and lead.group(1), swarm and swarm.group(1)))
    for model, tier in (("gpt-6.2-astra", "strong"), ("gpt-6.2-sol", "balanced"), ("gpt-6-luna", "fast")):
        expect(tier_of(model) == tier, "the guard's tier_class puts %s in %s, not %s" % (model, tier_of(model), tier))
    for tier, row in gen.TIERS.items():
        model = row[0]
        expect(model in DOCUMENTED_MODELS, "TIERS %s: %s is not on %s" % (tier, model, MODELS_PAGE))
        expect(tier_of(model) == tier, "the guard's tier_class puts %s in %s, TIERS in %s" % (model, tier_of(model), tier))
        expect(re.search(r"^\| Codex \| %s \| %s \|" % (tier, re.escape(display(model))), costs, re.M),
               "COSTS.md has the Codex %s row for %s" % (tier, display(model)))
        expect("(`%s`)" % model in orch, "ORCHESTRATION.md names %s for the %s tier" % (model, tier))
    for model in sorted(DOCUMENTED_MODELS):
        expect(tier_of(model) in ("fast", "balanced", "strong"), "the guard gives %s a tier: %s" % (model, tier_of(model)))
    return "%d documented, tiers %s" % (len(DOCUMENTED_MODELS), "/".join(row[0] for row in gen.TIERS.values()))


# ---------------------------------------------------------------- the result writer

def piece(*parts):
    return "".join(parts)


def valid_result(step="config"):
    return {
        "schema": 1, "step": step, "result": "pass", "kit_commit": "0123456789abcdef0123456789abcdef01234567",
        "kit_worktree": "clean", "codex_version": "0.174.0", "os": "Darwin", "os_release": "15.1", "machine": "arm64",
        "bash_version": "3.2.57", "awk": "bsd:20200816", "python_version": "3.9.6", "git_version": "2.39.5",
        "started": "2026-12-06T10:00:00Z", "seconds": 12.5,
        "steps": [{"name": "codex_help", "result": "pass", "reason": "ok", "seconds": 0.4},
                  {"name": "exec", "result": "fail", "reason": "exit-1", "seconds": 30.1, "tokens_input": 1200,
                   "tokens_cached": 800, "tokens_output": 90, "tokens_reasoning": 40}],
        "facts": [{"name": "exec_flag:--trust", "value": "pass"}, {"name": "hook.PreToolUse.keys", "value": "cwd:string/model:string"}],
    }


def the_writer_refuses_secrets_paths_and_accounts(r):
    proof, _ = load_scripts(r.package)
    home = r.scratch / "writer-home"
    codex_home = home / ".codex"
    codex_home.mkdir(parents=True)
    auth_value = piece("eyJhbGciOi", "Jfa2VfdG9r", "ZW5fZm9yX3Rlc3Rz")
    (codex_home / "auth.json").write_text(json.dumps({"OPENAI_API_KEY": None, "tokens": {"access_token": auth_value}}), encoding="utf-8")
    out = home / "uak-codex-proof"
    env = {"HOME": str(home), "USERPROFILE": str(home), "CODEX_HOME": str(codex_home)}

    def write(result):
        return proof.write_result(result, out, env=env, bash=resolve_binary("bash"))

    written = write(valid_result())
    expect(written == out / "config-0123456789ab.json" and json.loads(written.read_text(encoding="utf-8")) == valid_result(),
           "a valid result is written as STEP-SHORTSHA.json: %s" % written)
    written.unlink()
    openai_like = piece("sk-", "proj-", "Q7mZ2xR9", "kT4vW8nB", "3yH6pL1c")
    github_like = piece("gh", "p_", "a1B2c3D4e5F6g7H8", "i9J0k1L2m3N4o5P6", "q7R8")
    cases = [
        ("an e-mail address", lambda d: d["facts"].append({"name": "who", "value": piece("dev", "@", "example", ".com")}), "email"),
        ("an account in a step reason", lambda d: d["steps"][0].update(reason=piece("signed-in-as-", "ana", "@", "corp.mx")), "email"),
        ("an absolute path", lambda d: d.update(os_release=piece("/Users", "/ana/x")), "path"),
        ("a home path", lambda d: d["facts"].append({"name": "where", "value": piece("~", "/projects")}), "path"),
        ("a Windows path", lambda d: d["facts"].append({"name": "where", "value": piece("C:", "/Users/ana")}), "path"),
        ("the home folder", lambda d: d["facts"].append({"name": "where", "value": str(home).replace("\\", "/").lstrip("/")}), "path"),
        ("an OpenAI-shaped key", lambda d: d["facts"].append({"name": "key", "value": openai_like}), "secret"),
        ("a GitHub-shaped token", lambda d: d["steps"][1].update(reason=github_like), "secret"),
        ("text of Codex's auth file", lambda d: d["facts"].append({"name": "auth", "value": "x-" + auth_value[3:20]}), "auth"),
        ("a key outside the schema", lambda d: d.update(account="someone"), "key"),
        ("a space or a quote", lambda d: d.update(os="Mac OS"), "charset"),
        ("a text where a number goes", lambda d: d.update(seconds="12"), "type"),
        ("a result that is not pass/fail/skip", lambda d: d["steps"][0].update(result="ok"), "result"),
    ]
    for label, change, kind in cases:
        data = valid_result()
        change(data)
        try:
            write(data)
        except proof.Refused as exc:
            expect(exc.kind == kind, "%s is refused as %s, not %s (%s)" % (label, kind, exc.kind, exc))
            shown = str(exc)
            for secret in (openai_like, github_like, auth_value, "example.com", "corp.mx", "/ana/"):
                expect(secret not in shown, "the refusal does not repeat the value: " + shown)
        else:
            raise AssertionError("%s was written" % label)
        expect(not out.exists() or not any(out.iterdir()), "%s: nothing is written" % label)
    # A home folder outside the usual places (/Users, /home, temp folders) is still a path: the writer knows it.
    odd_home = piece("/srv/", "proof-owner-7")
    data = valid_result()
    data["facts"].append({"name": "where", "value": piece("srv/", "proof-owner-7", "/notes")})
    try:
        proof.write_result(data, out, env=dict(env, HOME=odd_home, USERPROFILE=odd_home), bash=resolve_binary("bash"))
    except proof.Refused as exc:
        expect(exc.kind == "path", "the home folder without its first slash is a path, not %s" % exc.kind)
    else:
        raise AssertionError("a value inside the home folder was written")
    expect(not any(out.iterdir()), "the home folder: nothing is written")
    return "%d refusals" % (len(cases) + 1)


def a_hook_payload_is_kept_as_key_names_and_types(r):
    proof, _ = load_scripts(r.package)
    payload = {"session_id": "abc", "cwd": "/Users/ana/p", "hook_event_name": "PreToolUse", "model": "gpt-6.2-sol",
               "tool_name": "Bash", "tool_input": {"command": ["bash", "-lc", "git status"], "workdir": "/Users/ana/p"},
               "turn_id": "t", "weird key": 1}
    rec = proof.hook_shape(payload)
    expect(rec["event"] == "PreToolUse" and rec["tool_name"] == "Bash" and rec["git_status"] is True and
           rec["model"] == "gpt-6.2-sol", "who and what: %s" % rec)
    expect(rec["keys"] == {"session_id": "string", "cwd": "string", "hook_event_name": "string", "model": "string",
                           "tool_name": "string", "tool_input": "object", "turn_id": "string"}, "key names and types: %s" % rec)
    expect(rec["tool_input"] == {"command": "list", "workdir": "string"} and rec["command_shape"] == "list", "a list command: %s" % rec)
    expect(rec["unreadable_keys"] == 1, "a key name outside letters, digits and _ is counted, not kept: %s" % rec)
    expect("/Users" not in json.dumps(rec) and "abc" not in json.dumps(rec), "no value is kept: %s" % rec)
    rec = proof.hook_shape(dict(payload, tool_input={"command": "git status"}))
    expect(rec["command_shape"] == "string" and rec["git_status"] is True, "a string command: %s" % rec)
    return "list and string"


# ---------------------------------------------------------------- step `config` against a stand-in codex

STAND_IN = r'''
"""A stand-in for Codex CLI 0.174.0: the commands step `config` runs, answered as the documentation and the source
(openai/codex 4a7cc49a, codex-rs/cli and codex-rs/exec) describe them, and a recorded hook payload replayed."""
import json, os, re, subprocess, sys
from pathlib import Path

argv = sys.argv[1:]
home = Path(os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex"))
cfg = home / "config.toml"
here = os.getcwd()
HELP = """Codex CLI

Usage: codex [OPTIONS] [PROMPT]

Commands:
  exec        Run Codex non-interactively [aliases: e]
  review      Run a code review non-interactively
  login       Manage login
  logout      Remove stored authentication credentials
  mcp         Manage external MCP servers for Codex
  execpolicy  Execpolicy tooling
  help        Print this message or the help of the given subcommand(s)
"""
EXEC_HELP = """Run Codex non-interactively

Usage: codex exec [OPTIONS] [PROMPT] [COMMAND]

Options:
  -c, --config <key=value>             Override a configuration value
  -m, --model <MODEL>                  Model the agent should use
  -s, --sandbox <SANDBOX_MODE>         [possible values: read-only, workspace-write, danger-full-access]
      --dangerously-bypass-hook-trust  Run enabled hooks without requiring persisted hook trust for this invocation
  -C, --cd <DIR>                       Tell the agent to use the specified directory as its working root
      --add-dir <DIR>                  Additional directories that should be writable
      --skip-git-repo-check            Allow running Codex outside a Git repository
      --trust                          Save trust for this project and future chats
      --ephemeral                      Run without persisting session files to disk
      --json                           Print events to stdout as JSONL
  -o, --output-last-message <FILE>     Specifies file where the last message from the agent should be written
"""


def trusted():
    return cfg.is_file() and ("[projects.'%s']" % here) in cfg.read_text(encoding="utf-8")


def servers(path):
    if not path.is_file():
        return []
    return re.findall(r"^\[mcp_servers\.([A-Za-z0-9_-]+)\]", path.read_text(encoding="utf-8"), re.M)


def replay(prompt):
    """Run the hooks of .codex/hooks.json the way Codex calls them; only the proof's recorder, not the kit's own."""
    hooks = json.loads(Path(here, ".codex/hooks.json").read_text(encoding="utf-8"))["hooks"]
    # The session's model is the project's own config.toml model, as Codex reads it in a trusted project.
    found = re.search(r'^model = "([^"]+)"', Path(here, ".codex/config.toml").read_text(encoding="utf-8"), re.M)
    common = {"session_id": "019b0000-aaaa-7bbb-8ccc-000000000001", "cwd": here, "model": found.group(1),
              "transcript_path": str(home / "sessions/2026/12/06/rollout-2026-12-06T10-00-00-019b.jsonl"),
              "permission_mode": "default"}
    tool = {"turn_id": "019b-t1", "tool_name": "Bash", "tool_use_id": "call_1", "tool_input": {"command": "git status"}}
    events = [("SessionStart", {"source": "startup"}), ("UserPromptSubmit", {"turn_id": "019b-t1", "prompt": prompt}),
              ("PreToolUse", tool), ("PostToolUse", dict(tool, tool_response={"exit_code": 0, "output": "On branch main"})),
              ("SubagentStart", {"turn_id": "019b-t1", "agent_id": "019b-a1", "agent_type": "uak-scout"}),
              ("Stop", {"turn_id": "019b-t1", "stop_hook_active": False, "last_assistant_message": "done"})]
    for event, extra in events:
        payload = dict(common, hook_event_name=event, **extra)
        for group in hooks.get(event, []):
            if group.get("matcher") and not re.fullmatch(group["matcher"], payload.get("tool_name", "")):
                continue
            for hook in group["hooks"]:
                if hook.get("statusMessage") == "uak proof recorder":
                    subprocess.run([os.environ["STANDIN_BASH"], "-c", hook["command"]], input=json.dumps(payload),
                                   text=True, timeout=60, check=True)


if argv == ["--version"]:
    print("codex-cli 0.174.0")
elif argv == ["--help"]:
    print(HELP)
elif argv == ["exec", "--help"]:
    print(EXEC_HELP)
elif argv == ["login", "status"]:
    print("Logged in using ChatGPT", file=sys.stderr)
elif argv == ["mcp", "list", "--json"]:
    names = servers(cfg) + (servers(Path(here, ".codex/config.toml")) if trusted() else [])
    print(json.dumps([{"name": n, "enabled": True, "transport": {"type": "stdio", "command": "git"}} for n in names], indent=2))
elif argv[:1] == ["exec"]:
    assert "--json" in argv and "--help" not in argv, argv
    if "--trust" in argv and not trusted():
        with open(str(cfg), "a", encoding="utf-8") as f:
            f.write("\n[projects.'%s']\ntrust_level = \"trusted\"\n" % here)
        Path(os.environ["STANDIN_STATE"], "trust-written").write_text("yes", encoding="utf-8")
    if trusted() and "--dangerously-bypass-hook-trust" in argv:
        replay(argv[-1])
    usage = {"input_tokens": 1200, "cached_input_tokens": 800, "output_tokens": 90, "reasoning_output_tokens": 40}
    for event in ({"type": "thread.started", "thread_id": "019b"}, {"type": "turn.started"},
                  {"type": "item.completed", "item": {"id": "item_0", "type": "command_execution", "command": "git status",
                                                       "aggregated_output": "On branch main", "exit_code": 0}},
                  {"type": "item.completed", "item": {"id": "item_1", "type": "agent_message", "text": "done"}},
                  {"type": "turn.completed", "usage": usage}):
        print(json.dumps(event))
else:
    print("stand-in codex: unknown command %s" % argv, file=sys.stderr)
    sys.exit(2)
'''


def stand_in(folder, bash):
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


def the_config_step_runs_against_a_stand_in(r):
    bash = resolve_binary("bash")
    home = r.scratch / "proof-home"
    codex_home = home / ".codex"
    codex_home.mkdir(parents=True)
    user_cfg = 'model = "gpt-6-luna"\n\n[mcp_servers.personal-notes]\ncommand = "notes-server"\n'
    (codex_home / "config.toml").write_bytes(user_cfg.encode("utf-8"))  # bytes: the same on every system
    auth_value = piece("eyJhbGciOi", "Jfa2VfdG9r", "ZW5fZm9yX2NvbmZpZw")
    (codex_home / "auth.json").write_text(json.dumps({"tokens": {"access_token": auth_value}}), encoding="utf-8")
    tmp = r.scratch / "proof-tmp"
    tmp.mkdir()
    state = r.scratch / "standin-state"
    state.mkdir()
    fake = stand_in(r.scratch / "standin-bin", bash)
    env = dict(r.env, HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(codex_home), TMPDIR=str(tmp), TEMP=str(tmp),
               TMP=str(tmp), STANDIN_BASH=bash, STANDIN_STATE=str(state), PATH=str(fake) + os.pathsep + r.env.get("PATH", ""))
    runner = str(r.package.parent / "scripts/codex_proof.py")
    started = time.monotonic()
    res = subprocess.run([sys.executable, runner, "config"], capture_output=True, text=True, errors="replace", env=env,
                         stdin=subprocess.DEVNULL, timeout=600, cwd=str(r.scratch))
    took = time.monotonic() - started
    out = res.stdout + res.stderr
    expect(res.returncode == 0, "the step passes against the stand-in: rc %d\n%s" % (res.returncode, out[-3000:]))
    head = subprocess.run([r.git, "-C", str(r.package.parent), "rev-parse", "HEAD"], capture_output=True, text=True)
    sha = head.stdout.strip() if head.returncode == 0 else "unknown"
    files = sorted((home / "uak-codex-proof").glob("config-*.json"))
    short = sha[:12] if sha != "unknown" else "nogit"  # a copy of the kit outside Git (mutation runs)
    expect(len(files) == 1 and files[0].name == "config-%s.json" % short, "one result file named after the commit: %s" % files)
    text = files[0].read_text(encoding="utf-8")
    data = json.loads(text)
    expect(data["step"] == "config" and data["result"] == "pass" and data["codex_version"] == "0.174.0", "result: %s" % text[:400])
    expect(data["kit_commit"] == sha, "the kit commit is the checkout's: %s" % data["kit_commit"])
    for key in ("os", "bash_version", "awk", "python_version", "git_version", "started", "seconds"):
        expect(data.get(key) not in (None, ""), "the result holds %s: %s" % (key, text[:600]))
    steps = {s["name"]: s for s in data["steps"]}
    want = ["codex_version", "codex_help", "codex_exec_help", "flags", "login_status", "project", "mcp_list_before_trust",
            "exec", "mcp_list_trusted", "hook_SessionStart", "hook_UserPromptSubmit", "hook_PreToolUse", "hook_PostToolUse",
            "hook_SubagentStart", "hook_Stop", "codex_config_unchanged"]
    expect(list(steps) == want, "the steps, in order: %s" % list(steps))
    bad = [s for s in data["steps"] if s["result"] != "pass"]
    expect(not bad, "every step passes: %s" % bad)
    run = steps["exec"]
    expect((run["tokens_input"], run["tokens_cached"], run["tokens_output"], run["tokens_reasoning"]) == (1200, 800, 90, 40),
           "the tokens come from turn.completed: %s" % run)
    facts = {f["name"]: f["value"] for f in data["facts"]}
    for name, value in (("exec_flag:--trust", "pass"), ("exec_flag:--json", "pass"), ("exec_flag:--sandbox", "pass"),
                        ("exec_flag:--dangerously-bypass-hook-trust", "pass"), ("mcp.uak_before_trust", "no"),
                        ("hook.PreToolUse.command_shape", "string"), ("hook.PreToolUse.tool_name", "Bash"),
                        ("hook.SessionStart.model", DECIDED_TIERS["balanced"]), ("codex_config", "restored"),
                        ("kit_checkout_trusted", "no")):
        expect(facts.get(name) == value, "fact %s is %s: %s" % (name, value, facts.get(name)))
    expect("session_id:string" in facts.get("hook.SessionStart.keys", "") and "cwd:string" in facts["hook.SessionStart.keys"],
           "the SessionStart payload's key names and types: %s" % facts.get("hook.SessionStart.keys"))
    expect("command:string" in facts.get("hook.PreToolUse.tool_input", ""), "tool_input's keys: %s" % facts)
    expect(facts.get("exec.ran", "").startswith("exec:--trust:--json"), "what ran is recorded: %s" % facts.get("exec.ran"))
    # Nothing personal or local: no home, no throwaway path, no user MCP server, no auth text, no payload value.
    for secret in (str(home), home.as_posix(), str(tmp), "personal-notes", auth_value[:16], "019b0000", "rollout-", "On branch"):
        expect(secret not in text and secret not in res.stdout, "the result and the block hold no %r" % secret)
    # The owner's Codex configuration: Codex wrote the trust (--trust saves it) and the runner put the bytes back.
    expect((state / "trust-written").is_file(), "the stand-in saw --trust and saved the project's trust")
    expect((codex_home / "config.toml").read_bytes() == user_cfg.encode("utf-8"), "the user's config.toml is as before, byte for byte")
    expect(sorted(p.name for p in codex_home.iterdir()) == ["auth.json", "config.toml"], "nothing else under CODEX_HOME")
    expect(not any(tmp.iterdir()), "the throwaway folder is gone: %s" % list(tmp.iterdir()))
    # The block to paste: the same facts, between the two marker lines.
    block = res.stdout.split("----- paste", 1)[-1]
    for line in ("step config: PASS", "kit_commit: " + sha, "codex: 0.174.0", "PASS hook_PreToolUse", "PASS exec"):
        expect(line in block, "the block shows %r:\n%s" % (line, res.stdout[-2500:]))
    expect(re.search(r"tokens in 1200 cached 800 out 90 reasoning 40", block), "the block shows the exec tokens")
    # Without Codex on PATH: one sentence that says what to do, and no result.
    files[0].unlink()
    bare = os.pathsep.join(sorted({str(Path(p).parent) for p in (bash, r.git, sys.executable)}))
    if shutil.which("codex", path=bare) is None:
        none = subprocess.run([sys.executable, runner, "config"], capture_output=True, text=True, errors="replace",
                              env=dict(env, PATH=bare), stdin=subprocess.DEVNULL, timeout=120, cwd=str(r.scratch))
        expect(none.returncode == 4 and "npm install -g @openai/codex" in none.stdout + none.stderr,
               "no codex: rc 4 and how to install it: rc %d %s" % (none.returncode, none.stdout + none.stderr))
        expect(not any((home / "uak-codex-proof").iterdir()), "no codex: no result file")
    # A step that does not exist is named and listed, never guessed.
    unknown = subprocess.run([sys.executable, runner, "nosuch"], capture_output=True, text=True, env=env,
                             stdin=subprocess.DEVNULL, timeout=60, cwd=str(r.scratch))
    expect(unknown.returncode == 2 and "config" in unknown.stdout + unknown.stderr, "an unknown step lists the steps: %s" % unknown.stderr)
    return "%.1fs, %d steps" % (took, len(steps))


def generated_files_are_current(r):
    gen = subprocess.run([sys.executable, "-I", "-B", str(r.package.parent / "scripts/gen_harness.py"), "--check"],
                         capture_output=True, text=True)
    expect(gen.returncode == 0, "gen_harness --check: " + gen.stdout + gen.stderr)
    for path in kit_files(r.package)[0]:
        expect("sandbox_mode" not in path.read_text(encoding="utf-8"), "%s has no sandbox_mode" % path.name)
    return "current"


TESTS = [codex_toml_matches_the_schema, agents_set_no_per_agent_sandbox, models_are_on_the_documented_list,
         the_writer_refuses_secrets_paths_and_accounts, a_hook_payload_is_kept_as_key_names_and_types,
         the_config_step_runs_against_a_stand_in, generated_files_are_current]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = skips = 0
    with tempfile.TemporaryDirectory(prefix="uak-codex-truth-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Skip as exc:
                skips += 1
                print("SKIP %s (%s)" % (test.__name__, exc))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
            sys.stdout.flush()
    print("CODEX_CONFIG_TRUTH_RESULT %s failed=%d skipped=%d" % ("PASS" if not fails else "FAIL", fails, skips))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
