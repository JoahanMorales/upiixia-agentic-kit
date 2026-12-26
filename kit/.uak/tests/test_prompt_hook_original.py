#!/usr/bin/env python3
"""UAK-407: in Claude Code a message held back as a secret is not shown again.

What https://code.claude.com/docs/en/hooks says (read 2026-12-25), section "What a blocked prompt leaves behind": "By
default the block message shown to the user ends with `Original prompt:` and the submitted prompt. To leave the prompt
out of the message, print JSON with `"suppressOriginalPrompt": true` inside `hookSpecificOutput`, whether the hook
blocks with `decision: "block"` or by exiting 2." So `guard prompt claude` (the two settings files) prints that JSON on
stdout, and still ends with 2 and its words on stderr: the page says that exit 2 blocks also when the JSON fails its
validation, and that stderr is the reason then. Every other harness, and check-prompt, get the words alone, as before.
What it does not do (the page, same section): the prompt "can still appear in local files such as the session
transcript and your prompt history"; .uak/docs/SECURITY.md says so.
Every key-shaped text is built at run time from pieces (test_prompt_block_words, test_prompt_secret_table)."""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect, resolve_binary
import test_prompt_block_words as block
import test_prompt_secret_table as table
from test_prompt_block_words import CASES, PASSING, payloads, words

BODY = table.mixed(40, 4071)
# (text, kind, line, column, the secret): what no answer may repeat.
SECRETS = [
    ("use " + block.SK + "proj-" + BODY, "API key", 1, 5, BODY),
    ("hola\nla password: hunter2!", "password", 2, 4, "hunter2!"),
    ("si te sirve mi contraseña de sudo es Hunter2024!", "password", 1, 16, "Hunter2024!"),
    ("x\nDATABASE_URL=" + "postgres" + "://u:" + table.PW + "@h/db", "address with a password", 2, 14, table.PW),
    ("Authorization: Bearer " + BODY, "Authorization header", 1, 1, BODY),
    ("x curl -u admin:hunter2 https://x", "password in curl -u", 1, 8, "hunter2"),
]


def run(ctx, args, payload, extra=None, cwd=None, path=None):
    """guard ARGS with the harness's JSON on stdin; PATH's first folder is `path` when given."""
    e = block.env(ctx["tmp"], extra)
    if path:
        script = 'PATH="$(cd "$1" && pwd):$PATH"; export PATH; shift; exec bash "$@"'
        cmd = [ctx["bash"], "-c", script, "drive", str(path), block.guard(ctx)] + args
    else:
        cmd = [ctx["bash"], block.guard(ctx)] + args
    return subprocess.run(cmd, input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), capture_output=True,
                          cwd=str(cwd or ctx["tmp"]), env=e, timeout=120)


def judge(out, want, tag, exact=True):
    """The faults of one answer to a held-back message under the word claude: the JSON the page documents, `want` as
    its reason and on stderr, exit 2."""
    text = out.stdout.decode("utf-8", "replace")
    try:
        got = json.loads(text)
    except ValueError:
        return ["%s: stdout is not one JSON object: %r" % (tag, text[:200])]
    wrong = []
    if not isinstance(got, dict) or sorted(got) != ["decision", "hookSpecificOutput", "reason"] or got["decision"] != "block":
        return ["%s: not the block JSON: %r" % (tag, text[:300])]
    if got["hookSpecificOutput"] != {"hookEventName": "UserPromptSubmit", "suppressOriginalPrompt": True}:
        wrong.append("%s: hookSpecificOutput %r" % (tag, got["hookSpecificOutput"]))
    err = out.stderr.decode("utf-8", "replace")
    if (got["reason"] + "\n" != want or err != want) if exact else (want.rstrip("\n") not in got["reason"] or want not in err):
        wrong.append("%s: reason %r, stderr %r, want %r" % (tag, got["reason"][:300], err[:300], want))
    if out.returncode != 2:
        wrong.append("%s: exit %d, want 2" % (tag, out.returncode))
    return wrong


def claude_gets_the_block_json_with_the_prompt_suppressed(ctx):
    wrong = []
    for name in ("settings.sprint.json", "settings.marathon.json"):
        hooks = json.loads((ctx["pkg"] / ".uak/settings" / name).read_text(encoding="utf-8"))["hooks"]["UserPromptSubmit"]
        got = [(h.get("command"), h.get("timeout")) for e in hooks for h in e["hooks"]]
        if got != [('bash "$CLAUDE_PROJECT_DIR/.uak/bin/guard" prompt claude', 5)]:
            wrong.append("%s runs %r" % (name, got))
    for text, kind, line, col in CASES:
        wrong += judge(run(ctx, ["prompt", "claude"], payloads(text)["claude-code"]), words(kind, line, col), repr(text[:40]))
    # The path of bash 3.2, and a long message.
    text, kind, line, col = CASES[1]
    wrong += judge(run(ctx, ["prompt", "claude"], {"prompt": text}, {"UAK_TEST_SHORT": "0"}), words(kind, line, col), "short 0")
    far = "a line of a log\n" * 1200 + text
    wrong += judge(run(ctx, ["prompt", "claude"], {"prompt": far}), words(kind, 1201, col), "a long message")
    # What passes prints nothing: plain stdout would be added to the model's context.
    for text in PASSING + ["", "a line of a log\n" * 1200]:
        out = run(ctx, ["prompt", "claude"], payloads(text)["claude-code"])
        if (out.returncode, out.stdout, out.stderr) != (0, b"", b""):
            wrong.append("%r passes: %d %r %r" % (text[:40], out.returncode, out.stdout[:120], out.stderr[:120]))
    # A program that warns on stderr with quotes, a backslash, control bytes and bytes that are no UTF-8:
    # still one JSON object. The stand-in runs the real grep by its path.
    real = subprocess.run([ctx["bash"], "-c", "command -v grep"], capture_output=True, text=True, timeout=60).stdout.strip()
    stub = ctx["tmp"] / "stub"
    stub.mkdir()
    (stub / "grep").write_text("#!/bin/sh\nprintf 'grep: \"a\\\\b\"\\t\\033[1m \\303\\n' >&2\nexec '%s' \"$@\"\n" % real,
                               encoding="utf-8", newline="\n")
    (stub / "grep").chmod(0o755)
    text, kind, line, col = CASES[0]
    out = run(ctx, ["prompt", "claude"], {"prompt": text}, path=stub)
    wrong += judge(out, words(kind, line, col), "a warning", exact=False)
    if b'grep: "a\\b"' not in out.stderr or b'grep: \\"a\\\\b\\"' not in out.stdout:
        wrong.append("the warning is not kept: %r %r" % (out.stdout[:200], out.stderr[:200]))
    out = run(ctx, ["prompt", "claude"], {"prompt": PASSING[0]}, path=stub)
    if out.returncode != 0 or out.stdout or b"grep: " not in out.stderr:
        wrong.append("a warning over a message that passes: %d %r %r" % (out.returncode, out.stdout[:200], out.stderr[:200]))
    # 60 KB of warnings: the reason keeps its end, where the guard's words are, and is no longer than 1024 bytes.
    flood = (stub / "grep").read_text(encoding="utf-8").replace("exec ", "i=0; while [ $i -lt 1000 ]; do echo '%s' >&2; "
                                                                "i=$((i + 1)); done\nexec " % ("w" * 60), 1)
    (stub / "grep").write_text(flood, encoding="utf-8", newline="\n")
    out = run(ctx, ["prompt", "claude"], {"prompt": text}, path=stub)
    faults = judge(out, words(kind, line, col), "60 KB of warnings", exact=False)
    wrong += faults
    if not faults and len(json.loads(out.stdout.decode("utf-8"))["reason"]) > 1024:
        wrong.append("the reason of 60 KB of warnings is not cut")
    # In a repository: one black box line, and the session's record (UAK-440) is still written.
    repo = ctx["tmp"] / "repo"
    repo.mkdir()
    subprocess.run([ctx["git"], "-C", str(repo), "init", "-q"], check=True, env=block.env(ctx["tmp"]), capture_output=True)
    out = run(ctx, ["prompt", "claude"], payloads(text)["claude-code"], {"UAK_BLACKBOX": "", "CLAUDE_PROJECT_DIR": None}, repo)
    wrong += judge(out, words(kind, line, col), "in a repository")
    pending = repo / ".git/uak-blackbox.pending"
    lines = pending.read_text(encoding="utf-8", errors="replace").splitlines() if pending.exists() else []
    if len(lines) != 1 or "a message was held back as a secret: " + kind not in lines[0]:
        wrong.append("black box lines %r" % lines)
    if not (repo / ".git/uak-hooks-seen.abc123").is_file():
        wrong.append("the session's hook call is not recorded")
    expect(not wrong, "; ".join(wrong[:8]))
    return "%d held-back messages, %d that pass" % (len(CASES) + 5, len(PASSING) + 3)


def no_character_of_the_secret_is_printed(ctx):
    wrong = []
    for text, kind, line, col, secret in SECRETS:
        out = run(ctx, ["prompt", "claude"], payloads(text)["claude-code"])
        both = (out.stdout + out.stderr).decode("utf-8", "replace")
        wrong += judge(out, words(kind, line, col), kind)
        leak = [secret[i:i + 4] for i in range(len(secret) - 3) if secret[i:i + 4] in both]
        if leak or text in both or json.dumps(text)[1:-1] in both:
            wrong.append("%s: pieces of the secret are printed: %r" % (kind, leak[:5]))
    expect(not wrong, "; ".join(wrong[:8]))
    return "%d secrets, no four characters in a row of any on stdout or stderr" % len(SECRETS)


def other_harnesses_get_mains_words(ctx):
    wrong = []
    runs = 0
    for text, kind, line, col in CASES[:4]:
        want = words(kind, line, col).encode("utf-8")
        sent = payloads(text)
        for args, payload, extra in [(["prompt"], sent["codex"], None), (["prompt"], sent["cursor"], None),
                                     (["prompt"], sent["claude-code"], {"CLAUDECODE": "1", "GUARD_HARNESS": "claude"}),
                                     (["prompt", ""], sent["bare"], None), (["prompt", "codex"], sent["codex"], None),
                                     (["prompt", "Claude"], sent["bare"], None)]:
            out = run(ctx, args, payload, extra)
            runs += 1
            if (out.returncode, out.stdout, out.stderr) != (2, b"", want):
                wrong.append("%r %r: %d %r %r" % (args, text[:30], out.returncode, out.stdout[:200], out.stderr[:200]))
        out = block.run_check(ctx, text)
        runs += 1
        if (out.returncode, out.stdout, out.stderr) != (2, b"", want):
            wrong.append("check-prompt %r: %d %r %r" % (text[:30], out.returncode, out.stdout[:200], out.stderr[:200]))
    for name in (".codex/hooks.json", ".cursor/hooks.json"):
        text = (ctx["pkg"] / name).read_text(encoding="utf-8")
        if "guard prompt" not in text or "guard prompt claude" in text:
            wrong.append("%s does not run guard prompt with no word" % name)
    expect(not wrong, "; ".join(wrong[:8]))
    return "%d answers, byte for byte the words alone" % runs


def the_document_says_what_is_held_and_what_is_not(ctx):
    """SECURITY.md's block names every kind of check_prompt, by the word its message uses, and the two limits."""
    src = (ctx["pkg"] / ".uak/bin/guard").read_text(encoding="utf-8")
    m = re.search(r"^check_prompt\(\) \{\n.*?^\}\n", src, re.M | re.S)
    expect(m, "check_prompt is not in the guard")
    kinds = sorted(set(a or b for a, b in re.findall(r"\bhit=(?:'([^']+)'|([a-z]+))", m.group(0))))
    expect(len(kinds) >= 15, "the kinds are not read from check_prompt: %r" % kinds)
    doc = (ctx["pkg"] / ".uak/docs/SECURITY.md").read_text(encoding="utf-8")
    m = re.search(r"uak-region:begin prompt-guard -->\n(.*?)<!-- uak-region:end prompt-guard", doc, re.S)
    expect(m, "SECURITY.md has no block prompt-guard")
    flat = " ".join(m.group(1).split())
    missing = [k for k in kinds if "`%s`" % k not in flat]
    missing += [w for w in ("5 s", "is sent", "suppressOriginalPrompt", "session transcript", "prompt history") if w not in flat]
    expect(not missing, "SECURITY.md does not say %r" % missing)
    return "%d kinds" % len(kinds)


TESTS = [claude_gets_the_block_json_with_the_prompt_suppressed, no_character_of_the_secret_is_printed,
         other_harnesses_get_mains_words, the_document_says_what_is_held_and_what_is_not]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-prompt-original-") as base:
        tmp = Path(base) / "José Pérez"   # a home with an accent and a space
        tmp.mkdir()
        ctx = {"pkg": args.package.resolve(), "tmp": tmp, "bash": resolve_binary("bash"), "git": resolve_binary("git")}
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(ctx)), flush=True)
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("PROMPT_HOOK_ORIGINAL_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
