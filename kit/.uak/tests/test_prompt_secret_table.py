#!/usr/bin/env python3
"""UAK-251: the prompt scan (guard check_prompt) stops calling code and placeholders a password, and stops calling
`sk-learn-…` an API key, while every real key and password it blocked before is still blocked.
Why (2026-12-03): a friend of the maintainer was told "your message looks like it contains a secret" again and again
for `password = os.getenv("DB_PASSWORD")`, and the scan wrote nothing to the black box, so no harvest showed it.
Every key-shaped text here is built at run time from pieces: the kit's own scans refuse a whole key in a file.
`--table` prints each row with the exit code of the guard under test (the before/after table of the hand-in)."""
import argparse
import json
import os
import random
import string
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect, resolve_binary

ALNUM = string.ascii_letters + string.digits


def mixed(n, seed):
    """n letters and digits, never all of one kind (a random key body)."""
    rng = random.Random(seed)
    s = [rng.choice(ALNUM) for _ in range(n)]
    s[1], s[2] = "7", "q"
    return "".join(s)


def upper(n, seed):
    rng = random.Random(seed)
    s = [rng.choice(string.ascii_uppercase + string.digits) for _ in range(n)]
    s[0], s[1] = "Q", "4"
    return "".join(s)


def hexs(n, seed):
    rng = random.Random(seed)
    s = [rng.choice("0123456789abcdef") for _ in range(n)]
    s[0], s[1] = "a", "3"
    return "".join(s)


UUID = "-".join((hexs(8, 1), hexs(4, 2), hexs(4, 3), hexs(4, 4), hexs(12, 5)))
SK = "s" + "k-"

# (tag, text, kind, start) — kind None: the text must pass. start: the start of the secret's value, which the black box
# line must never hold. Tags name the test that asserts the row.
BLOCK = [
    ("key", "here is my key " + SK + "proj-" + mixed(40, 1), "API key", SK + "pr"),
    ("key", SK + "ant-" + "api03-" + mixed(60, 2), "API key", SK + "an"),
    ("key", "use " + SK + "svcacct-" + mixed(40, 3), "API key", SK + "sv"),
    ("key", SK + "admin-" + mixed(40, 4), "API key", SK + "ad"),
    ("key", "export OPENAI_API_KEY=" + SK + mixed(48, 5), "API key", SK + mixed(48, 5)[:2]),
    ("key", "my key " + SK + "proj-AbC123dEf456GhI789jKl0", "API key", SK + "pr"),
    ("key", SK + "None-" + mixed(40, 6), "API key", SK + "No"),
    ("key", "OPENROUTER=" + SK + "or-v1-" + hexs(64, 7), "API key", SK + "or"),
    ("key", "langfuse " + SK + "lf-" + UUID, "API key", SK + "lf"),
    ("key", "old key " + SK + mixed(24, 8), "API key", SK + mixed(24, 8)[:2]),
    ("key", "s" + "k_live_51HxYzAbCdEf1234567890", "Stripe key", "sk_l"),
    ("key", "r" + "k_test_" + mixed(24, 9), "Stripe key", "rk_t"),
    ("key", "token gh" + "p_" + mixed(36, 10), "GitHub token", "ghp_"),
    ("key", "github" + "_pat_" + mixed(22, 11) + "_" + mixed(59, 12), "GitHub token", "gith"),
    ("key", "AK" + "IA" + upper(16, 13), "AWS key", "AKIA"),
    ("key", "session AS" + "IA" + upper(16, 14), "AWS key", "ASIA"),
    ("key", "maps AI" + "za" + mixed(35, 15), "Google API key", "AIza"),
    ("key", "slack xo" + "xb-" + "123456789012-" + mixed(24, 16), "Slack token", "xoxb"),
    ("key", "-----BEGIN " + "RSA PRIVATE KEY-----\n" + mixed(64, 17), "private key", "----"),
    ("key", "pasted:\n-----BEGIN " + "OPENSSH PRIVATE KEY-----", "private key", "----"),
    ("password", "password: hunter2!", "password", "hunt"),
    ("password", "contraseña es S3cr3t#2026", "password", "S3cr"),
    ("password", "sudo password is p4ss-w0rd", "password", "p4ss"),
    ("password", "si te sirve mi contraseña de sudo es Hunter2024!", "password", "Hunt"),
    ("password", "la contraseña de sudo es Hunter2024!", "password", "Hunt"),
    ("password", "DB_PASSWORD=Sup3rS3cret", "password", "Sup3"),
    ("password", 'password = "p@ssw0rd123"', "password", "p@ss"),
    ("password", "clave: Abc12345", "password", "Abc1"),
    ("password", "passwd: tr0ub4dor&3", "password", "tr0u"),
    ("password", "my password is $ecret99", "password", "$ecr"),
    ("password", "password=correct-horse-battery", "password", "corr"),
    ("password", 'password: "x9Kq!vR2"', "password", "x9Kq"),
    # Code that reads a password and falls back to a literal one holds a password.
    ("password", 'const password = process.env.DB_PASSWORD || "hunter2!";', "password", "hunt"),
    ("password", 'password = os.getenv("DB_PASSWORD", "hunter2!")', "password", "hunt"),
    ("password", 'password: os.environ.get("DB_PASS","Sup3r!")', "password", "Sup3"),
    ("password", "password=${DB_PASSWORD-hunter2!}", "password", "hunt"),
    ("password", "password: <hunter2!>", "password", "hunt"),
    # A key body in short runs (base64url with - and _): only its documented prefix tells it is a key.
    ("key", SK + "ant-api03-" + "_".join(mixed(10, 30 + i) for i in range(6)), "API key", SK + "an"),
    ("key", SK + "proj-" + "-".join(mixed(12, 40 + i) for i in range(4)), "API key", SK + "pr"),
]
PASS = [
    ("code", 'password = os.getenv("DB_PASSWORD")'),
    ("code", "password: process.env.DB_PASSWORD"),
    ("code", "const password = process.env.DB_PASSWORD;"),
    ("code", 'DB_PASSWORD = ENV["DB_PASSWORD"]'),
    ("code", 'password = os.environ["DB_PASSWORD"]'),
    ("code", 'password = getenv("PASS")'),
    ("code", "la clave: id_usuario es la llave"),
    ("code", "password: settings.DB_PASSWORD"),
    ("placeholder", "contraseña: min-8-caracteres"),
    ("placeholder", "password: ********"),
    ("placeholder", "password: xxxxxxxx"),
    ("placeholder", "password: ${DB_PASSWORD}"),
    ("placeholder", "password=$DB_PASSWORD"),
    ("placeholder", "password: <your-password>"),
    ("placeholder", 'password: "********"'),
    ("sk", "use " + SK + "learn-" + "".join(str(i % 10) for i in range(1, 11)) + "-" + "abcdefghij" + " model"),
    ("sk", "rename " + SK + "task-assignment-notification-service"),
    ("sk", "Build the task-assignment-notification-service next"),
    ("sk", "commit " + hexs(40, 20) + " fixed it"),
    ("sk", "task id " + UUID),
    ("sk", "open PR 67 and review task 31"),
    ("sk", "the password reset email is broken"),
    ("sk", "La contraseña es obligatoria"),
]
TABLE = [(t, x, k, s) for t, x, k, s in BLOCK] + [(t, x, None, None) for t, x in PASS]


def guard(pkg):
    return str(pkg / ".uak/bin/guard")


def env():
    e = os.environ.copy()
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        e.pop(k, None)
    e.update({"UAK_BLACKBOX": "", "UAK_HARNESS": "test", "GIT_CONFIG_NOSYSTEM": "1"})
    return e


def check(ctx, text, cwd=None):
    return subprocess.run([ctx["bash"], guard(ctx["pkg"]), "check-prompt", text], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=str(cwd or ctx["tmp"]), env=env(), timeout=60)


def hook(ctx, text, cwd=None):
    return subprocess.run([ctx["bash"], guard(ctx["pkg"]), "prompt"], input=json.dumps({"prompt": text}, ensure_ascii=False),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(cwd or ctx["tmp"]), env=env(),
                          timeout=60)


def rows_hold(ctx, tags):
    wrong, n = [], 0
    for tag, text, kind, _ in TABLE:
        if tag not in tags:
            continue
        n += 1
        out = check(ctx, text)
        if out.returncode != (2 if kind else 0) or (kind and "(%s," % kind not in out.stderr):
            wrong.append("%r -> %d %s" % (text, out.returncode, out.stderr.strip()[:160]))
    expect(n and not wrong, "; ".join(wrong) or "no rows")
    return n


def code_that_reads_a_password_passes(ctx):
    return "%d code rows pass" % rows_hold(ctx, ("code",))


def a_placeholder_password_passes(ctx):
    return "%d placeholder rows pass" % rows_hold(ctx, ("placeholder",))


def a_real_password_is_still_blocked(ctx):
    return "%d passwords blocked" % rows_hold(ctx, ("password",))


def sk_learn_is_not_a_key(ctx):
    return "%d near-key texts pass" % rows_hold(ctx, ("sk",))


def a_real_key_shape_is_blocked(ctx):
    blocked = sum(1 for _, _, k, _ in TABLE if k)
    expect(blocked >= 20 and len(TABLE) - blocked >= 20, "the table needs 20 of each: %d/%d" % (blocked, len(TABLE) - blocked))
    return "%d keys blocked" % rows_hold(ctx, ("key",))


def the_block_names_kind_place_and_four_characters(ctx):
    key = SK + "proj-" + mixed(40, 21)
    cases = [  # (text, kind, line, column, first four, the secret)
        ("open PR 67\nthen use  " + key + " please", "API key", 2, 11, SK + "p", key),
        ("hola\n  la password: hunter2! ok", "password", 2, 6, "pass", "hunter2!"),
        ("x " + "AK" + "IA" + upper(16, 22), "AWS key", 1, 3, "AKIA", "AK" + "IA" + upper(16, 22)),
        ("año ñandú " + "gh" + "p_" + mixed(36, 23), "GitHub token", 1, 11, "ghp_", "gh" + "p_" + mixed(36, 23)),
    ]
    for how in (check, hook):
        for text, kind, line, col, four, secret in cases:
            out = how(ctx, text)
            want = "(%s, line %d, column %d, starts with \"%s\")" % (kind, line, col, four)
            expect(out.returncode == 2 and want in out.stderr, "%s %r: want %s in %r" % (how.__name__, text, want, out.stderr))
            leak = [secret[i:i + 5] for i in range(len(secret) - 4) if secret[i:i + 5] in out.stderr]
            expect(not leak, "%s printed part of the secret: %r" % (how.__name__, leak))
    return "kind, line, column and four characters, from check-prompt and the hook"


def every_prompt_block_reaches_the_black_box(ctx):
    repo = ctx["tmp"] / "bb-repo"
    repo.mkdir()
    subprocess.run([ctx["git"], "-C", str(repo), "init", "-q"], check=True, env=env(), capture_output=True)
    pending = repo / ".git" / "uak-blackbox.pending"
    wrong = []
    for _, text, kind, start in TABLE:
        if not kind:
            continue
        before = pending.read_text(encoding="utf-8", errors="replace").splitlines() if pending.exists() else []
        out = hook(ctx, text, cwd=repo)
        after = pending.read_text(encoding="utf-8", errors="replace").splitlines() if pending.exists() else []
        new = after[len(before):]
        if out.returncode != 2 or len(new) != 1:
            wrong.append("%s: rc %d, %d new lines" % (kind, out.returncode, len(new)))
            continue
        bad = [w for w in (start, "line ", "column", "starts with") if w in new[0]]
        if kind not in new[0] or bad:
            wrong.append("%s: %r holds %r" % (kind, new[0], bad))
    passed = hook(ctx, "password: ********", cwd=repo)
    lines = pending.read_text(encoding="utf-8").splitlines() if pending.exists() else []
    expect(not wrong, "; ".join(wrong))
    blocks = sum(1 for r in TABLE if r[2])
    expect(passed.returncode == 0 and len(lines) == blocks, "%d black box lines for %d blocks" % (len(lines), blocks))
    return "%d blocks, %d black box lines, kind only" % (len(lines), len(lines))


TESTS = [code_that_reads_a_password_passes, a_placeholder_password_passes, a_real_password_is_still_blocked,
         sk_learn_is_not_a_key, a_real_key_shape_is_blocked, the_block_names_kind_place_and_four_characters,
         every_prompt_block_reaches_the_black_box]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    parser.add_argument("--table", action="store_true", help="print each row and the guard's exit code")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-prompt-table-") as tmp:
        ctx = {"pkg": args.package.resolve(), "tmp": Path(tmp), "bash": resolve_binary("bash"), "git": resolve_binary("git")}
        if args.table:
            for tag, text, kind, _ in TABLE:
                rc = check(ctx, text).returncode
                shown = text.replace("\n", "\\n")
                shown = shown if len(shown) <= 48 else shown[:44] + "…"
                print("%-11s want=%-5s got=%-5s %s" % (tag, "block" if kind else "pass", "block" if rc == 2 else "pass", shown))
            return 0
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(ctx)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("PROMPT_SECRET_TABLE_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
