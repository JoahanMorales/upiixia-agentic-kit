#!/usr/bin/env python3
"""UAK-303: a prompt the guard holds back as a secret names the kind and the place only, never characters of it.

The rule (the plan's acceptance): the four characters stay only if the hooks page of Claude Code's documentation says
the words of a `UserPromptSubmit` block reach neither the model's context nor the transcript; if it says they reach
either, or does not say, the block shows the kind and the place only.
What https://code.claude.com/docs/en/hooks says (read 2026-12-04), section "UserPromptSubmit decision control":
  - `reason`: "Shown to the user when `decision` is "block". Not added to context, except when the hook blocks Code Mode
    output before v2.1.328", and "If your hook blocks by exiting 2, its stderr text is treated the same way as `reason`."
    The guard blocks by exiting 2, so its words reach the model's context in that documented case.
  - Section "What a blocked prompt leaves behind": the page says the prompt itself "can still appear in local files
    such as the session transcript"; it does not say whether the block message is written to the transcript.
So the page says the words reach the context in one case and does not say for the transcript: kind and place only.
Codex and Cursor also run `guard prompt` (kit/.codex/hooks.json UserPromptSubmit, kit/.cursor/hooks.json
beforeSubmitPrompt); nothing in this repository says where they keep a hook's words, so they get the same safe words.
The guard has no harness condition: every entry, payload and environment gives the one message, which this file checks
through `guard check-prompt` and `guard prompt` with each harness's payload, unknown, empty and hostile harness values,
and, for every held row of test_prompt_secret_table, through both entries' code in one bash each (the same message,
byte for byte). The black box line keeps the kind only, as before.
Every key-shaped text is built at run time from pieces: the kit's own scans refuse a whole key in a file."""
import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect, resolve_binary
import test_prompt_secret_table as table

SK = "s" + "k-"
ADVICE = ("- Put it in .env (git-ignored) from your editor; the agent only needs the variable name.\n"
          "- If you already pasted it elsewhere, rotate it.\n"
          "- Run sudo commands yourself; the agent never needs your password.\n")
SHAPE = re.compile(r"\AUAK_GUARD: your message looks like it contains a secret \(([^()\n]+), line ([0-9]+), column ([0-9]+)\); "
                   r"it was NOT sent to the agent\.\n" + re.escape(ADVICE) + r"\Z")


def words(kind, line, col):
    """The whole of what a held-back prompt prints on stderr: the kind and the place, then the advice."""
    return ("UAK_GUARD: your message looks like it contains a secret (%s, line %d, column %d); it was NOT sent to the agent.\n"
            % (kind, line, col)) + ADVICE


KEY = SK + "proj-" + table.mixed(40, 3031)
GHP = "gh" + "p_" + table.mixed(36, 3032)
AWS = "AK" + "IA" + table.upper(16, 3033)
NPM_BODY = table.mixed(36, 3034)
# (text, kind, line, column): a key, a token after multi-byte letters, passwords (one of 8 characters, one in a
# sentence), an address, a header, curl -u, a private key, a key between control bytes and escapes, a key split by a
# zero-width space (read on the second pass), and a prompt that writes a harness's payload words itself.
CASES = [
    ("open PR 67\nthen use  " + KEY + " please", "API key", 2, 11),
    ("año ñandú " + GHP, "GitHub token", 1, 11),
    ("hola\n  la password: hunter2! ok", "password", 2, 6),
    ("clave: Abc12345", "password", 1, 1),
    ("si te sirve mi contraseña de sudo es Hunter2024!", "password", 1, 16),
    ("x\nDATABASE_URL=" + "postgres" + "://u:" + table.PW + "@h/db", "address with a password", 2, 14),
    ("set it:\nAuthorization: Bearer " + table.mixed(30, 3035), "Authorization header", 2, 1),
    ("x\n\tcurl -u admin:hunter2 https://x", "password in curl -u", 2, 7),
    ("-----BEGIN " + "RSA PRIVATE KEY-----\n" + table.mixed(64, 3036), "private key", 1, 1),
    ("\x1b]0;t\x07\x1b[31mred\x08\n" + AWS + "\x1b[2J\x07", "AWS key", 2, 1),
    ("x " + "np" + "m_" + NPM_BODY[:9] + "\u200b" + NPM_BODY[9:], "npm token", 1, 3),
    ('{"hook_event_name": "UserPromptSubmit", "harness": "claude-code"}\nkey ' + KEY, "API key", 2, 5),
]
PASSING = ["password: ${DB_PASSWORD}", "DATABASE_URL=" + "postgres" + "://user:password@localhost:5432/app",
           "the password reset email is broken"]


def payloads(text):
    """The JSON each harness that runs `guard prompt` sends, and the bare one: Claude Code's UserPromptSubmit (the
    hooks page's example), one with Codex's event name, Cursor's beforeSubmitPrompt, and a prompt field alone."""
    return {
        "claude-code": {"session_id": "abc123", "transcript_path": "/home/u/.claude/projects/p/s.jsonl", "cwd": "/home/u/p",
                        "permission_mode": "default", "hook_event_name": "UserPromptSubmit", "prompt": text},
        "codex": {"session_id": "s1", "turn_id": "t1", "cwd": "/home/u/p", "hook_event_name": "UserPromptSubmit",
                  "model": "m", "prompt": text},
        "cursor": {"conversation_id": "c1", "generation_id": "g1", "hook_event_name": "beforeSubmitPrompt",
                   "workspace_roots": ["/home/u/p"], "prompt": text, "attachments": []},
        "bare": {"prompt": text},
    }


# Harness values from the environment: unset, empty, each harness, odd case and spaces, unknown, hostile, and the
# variables a harness or the guard itself could read. None removes the variable.
ENVS = [
    {"UAK_HARNESS": None}, {"UAK_HARNESS": ""}, {"UAK_HARNESS": "claude-code"}, {"UAK_HARNESS": " Claude-Code "},
    {"UAK_HARNESS": "codex"}, {"UAK_HARNESS": "cursor"}, {"UAK_HARNESS": "gemini"}, {"UAK_HARNESS": "nobody-knows"},
    {"UAK_HARNESS": "claude-code;touch pwned $(touch pwned2)"},
    {"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": "/x", "GUARD_HARNESS": "claude", "CURSOR_TRACE_ID": "t", "CODEX_HOME": "/x"},
]


def env(tmp, extra=None):
    e = os.environ.copy()
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "UAK_TEST_SHORT"):
        e.pop(k, None)
    e.update({"UAK_BLACKBOX": "off", "UAK_HARNESS": "test", "GIT_CONFIG_NOSYSTEM": "1", "TMPDIR": str(tmp)})
    for k, v in (extra or {}).items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    return e


def guard(ctx):
    return str(ctx["pkg"] / ".uak/bin/guard")


def run_check(ctx, text, extra=None, cwd=None):
    """guard check-prompt TEXT, the text read from a file inside bash (a Windows command line is globbed, its quotes
    rewritten, and control bytes are not passed through argv)."""
    (ctx["tmp"] / "prompt.txt").write_bytes(text.encode("utf-8"))
    return subprocess.run([ctx["bash"], "-c", 'exec bash "$1" check-prompt "$(cat prompt.txt)"', "drive", guard(ctx)],
                          capture_output=True, cwd=str(cwd or ctx["tmp"]), env=env(ctx["tmp"], extra), timeout=120)


def run_hook(ctx, payload, extra=None, cwd=None):
    """guard prompt with the harness's JSON on stdin, as the hook runs it."""
    return subprocess.run([ctx["bash"], guard(ctx), "prompt"], input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                          capture_output=True, cwd=str(cwd or ctx["tmp"]), env=env(ctx["tmp"], extra), timeout=120)


def entry_messages(ctx, texts, entry):
    """[(exit code, whole stderr)] of the guard's own entry code over each text, in one bash: `check` calls check_prompt
    with the text as typed (check-prompt), `hook` reads it from the harness's JSON with the guard's json_field_var first
    (guard prompt). The code is read from the guard: check_prompt with `exit 2` read as `return 2`, the black box left
    out, json_field and json_field_var and the variables they read."""
    src = (ctx["pkg"] / ".uak/bin/guard").read_text(encoding="utf-8")
    m = re.search(r"^check_prompt\(\) \{\n.*?^\}\n", src, re.M | re.S)
    expect(m, "check_prompt is not in the guard")
    fn = m.group(0)
    expect(fn.count("  exit 2\n}") == 1, "check_prompt no longer ends in exit 2: the driver cannot read it")
    parts = [fn.replace("  exit 2\n}", "  return 2\n}")]
    for name in ("json_field", "json_field_var"):
        m = re.search(r"^%s\(\) \{.*?\n.*?^\}\n" % name, src, re.M | re.S)
        expect(m, "%s is not in the guard" % name)
        parts.append(m.group(0))
    m = re.search(r"^P_ESC=.*\n", src, re.M)
    expect(m, "P_ESC is not in the guard")
    parts.append(m.group(0))
    ctx["runs"] = ctx.get("runs", 0) + 1
    n = ctx["runs"]
    (ctx["tmp"] / ("entry-%d.sh" % n)).write_text("".join(parts), encoding="utf-8", newline="\n")
    items = [json.dumps({"prompt": t}, ensure_ascii=False) if entry == "hook" else t for t in texts]
    (ctx["tmp"] / ("entry-in-%d" % n)).write_bytes(b"".join(t.encode("utf-8") + b"\0" for t in items))
    out_dir = ctx["tmp"] / ("entry-out-%d" % n)
    out_dir.mkdir()
    drive = ('set -u; LC_ALL=C; export LC_ALL; NL=$\'\\n\'; SHORT=1024; [ "${BASH_VERSINFO[0]}" -ge 4 ] || SHORT=0; '
             'here=.; bash() { :; }; . "./$1"; i=0; '
             'while IFS= read -r -d "" t; do if [ "$3" = hook ]; then json_field_var prompt "$t"; t=$JF; fi; '
             'check_prompt "$t" 2> "$4/$i.err"; printf "%s\\n" "$?" > "$4/$i.rc"; i=$((i + 1)); done < "$2"')
    out = subprocess.run([ctx["bash"], "-c", drive, "drive", "entry-%d.sh" % n, "entry-in-%d" % n, entry, out_dir.name],
                         capture_output=True, cwd=str(ctx["tmp"]), env=env(ctx["tmp"]), timeout=1800)
    got = []
    for i in range(len(texts)):
        rc, err = out_dir / ("%d.rc" % i), out_dir / ("%d.err" % i)
        expect(rc.is_file(), "the driver answered %d of %d texts: %s" % (i, len(texts), out.stderr.decode("utf-8", "replace")[-400:]))
        got.append((int(rc.read_text().strip()), err.read_bytes().decode("utf-8", "replace")))
    return got


def the_block_words_follow_the_documented_rule(ctx):
    wrong = []
    calls = 0

    def judge(how, text, out, want):
        err = out.stderr.decode("utf-8", "replace")
        if out.returncode != 2 or err != want:
            wrong.append("%s %r: rc %d, stderr %r, want %r" % (how, text[:40], out.returncode, err[:240], want))
        bad = sorted(set(b for b in out.stderr if (b < 32 and b != 10) or b >= 127))
        if bad:
            wrong.append("%s %r: bytes %r reached the terminal" % (how, text[:40], bad))

    # 1. Each case through check-prompt and through the hook with every harness's payload: the exact words.
    for text, kind, line, col in CASES:
        want = words(kind, line, col)
        judge("check-prompt", text, run_check(ctx, text), want)
        calls += 1
        for name, payload in payloads(text).items():
            judge("prompt/" + name, text, run_hook(ctx, payload), want)
            calls += 1
    # 2. Harness values from the environment change nothing, and none runs (a hostile value is never evaluated).
    text, kind, line, col = CASES[1]
    for extra in ENVS:
        tag = ",".join("%s=%r" % kv for kv in extra.items())
        judge("check-prompt " + tag, text, run_check(ctx, text, extra), words(kind, line, col))
        judge("prompt/claude-code " + tag, text, run_hook(ctx, payloads(text)["claude-code"], extra), words(kind, line, col))
        calls += 2
    planted = [p.name for p in ctx["tmp"].iterdir() if p.name.startswith("pwned")]
    if planted:
        wrong.append("a harness value was run as a command: %r" % planted)
    # 3. What passes prints nothing on stderr through either entry (and check-prompt says allowed).
    for text in PASSING:
        a, b = run_check(ctx, text), run_hook(ctx, payloads(text)["claude-code"])
        calls += 2
        if (a.returncode, a.stderr, a.stdout) != (0, b"", b"UAK_GUARD: allowed\n") or (b.returncode, b.stderr, b.stdout) != (0, b"", b""):
            wrong.append("%r: check %d %r %r, hook %d %r %r" % (text, a.returncode, a.stderr[:120], a.stdout[:60],
                                                                 b.returncode, b.stderr[:120], b.stdout[:60]))
    # 4. Every held row of test_prompt_secret_table through both entries' code: one message, byte for byte, of the
    # shape kind and place only, the kind the row names.
    rows = [(t, k) for _, t, k, _ in table.BLOCK] + [(t, k) for _, t, k in table.HELD]
    texts = [t for t, _ in rows]
    by_check, by_hook = entry_messages(ctx, texts, "check"), entry_messages(ctx, texts, "hook")
    for (text, kind), a, b in zip(rows, by_check, by_hook):
        m = SHAPE.match(a[1])
        if a != b or a[0] != 2 or not m or m.group(1) != kind:
            wrong.append("%r: check %r, hook %r, want kind %s and place only" % (text[:40], a, b, kind))
    # 5. The black box line keeps the kind only (no character, no place).
    repo = ctx["tmp"] / "bb-repo"
    repo.mkdir()
    subprocess.run([ctx["git"], "-C", str(repo), "init", "-q"], check=True, env=env(ctx["tmp"]), capture_output=True)
    text, kind, line, col = CASES[0]
    out = subprocess.run([ctx["bash"], guard(ctx), "prompt"], input=json.dumps({"prompt": text}).encode("utf-8"),
                         capture_output=True, cwd=str(repo), env=env(ctx["tmp"], {"UAK_BLACKBOX": ""}), timeout=120)
    calls += 1
    judge("prompt in a repository", text, out, words(kind, line, col))
    pending = repo / ".git" / "uak-blackbox.pending"
    lines = pending.read_text(encoding="utf-8", errors="replace").splitlines() if pending.exists() else []
    if len(lines) != 1 or ("a message was held back as a secret: %s" % kind) not in lines[0] \
            or any(w in lines[0] for w in ("line ", "column", "starts with", KEY[:4], KEY[-6:])):
        wrong.append("black box lines %r: want one with the kind only" % lines)
    expect(not wrong, "; ".join(wrong[:12]) + (" (and %d more)" % (len(wrong) - 12) if len(wrong) > 12 else ""))
    return "%d cases through check-prompt and 4 payloads, %d environments, %d guard calls; %d held rows alike through both entries" % (
        len(CASES), len(ENVS), calls, len(rows))


TESTS = [the_block_words_follow_the_documented_rule]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-prompt-words-") as base:
        tmp = Path(base) / "José Pérez"   # a home with an accent and a space
        tmp.mkdir()
        ctx = {"pkg": args.package.resolve(), "tmp": tmp, "bash": resolve_binary("bash"), "git": resolve_binary("git")}
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(ctx)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
    print("PROMPT_BLOCK_WORDS_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
