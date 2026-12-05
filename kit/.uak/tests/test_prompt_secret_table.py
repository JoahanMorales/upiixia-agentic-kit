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


# ---------------------------------------------------------------------------------------------------------------------
# UAK-283: the prompt scan holds back a password said in a sentence, and the secrets it never looked for.
# Why (review of UAK-251, 2026-12-03, 208 inputs before and after): `the password is hunter_two` and `la contraseña es
# Mexico_lindo`, held back before UAK-251, reached the agent; `getenv(x)hunter2` passed as code; a 100 KB message with a
# password near its end took 16 to 23 s (`${text#*"$p"}` cut the whole message once per match). And the scan never
# looked for a database address with a password, an Authorization line, curl -u, a JWT, npm, Hugging Face, Slack app and
# SendGrid tokens, an AWS secret on its line, or CONTRASEÑA in capitals: kinds with a fixed shape only. The rules that
# guess (a name ending in _KEY, _TOKEN or _SECRET with any value, a password in JSON, plain words in quotes) held back
# ordinary code in the first review (`const API_KEY = import.meta.env.VITE_API_KEY`, a pasted .env.example) and were
# removed (the human, 2026-12-04): main's answer stands there. Found while building this test (2026-12-04): through the hook,
# where a newline is the two characters \n, a key or a password at the start of any line but the first reached the
# agent (`line one\n` + a key: the n before it is a letter, and no word boundary saw it).
# `nothing_held_back_today_passes` runs main's check_prompt of 2026-12-04 (kept below as data: an installed kit has no
# git history) and this one over the same inputs: what main held back and this one lets through must be exactly
# INTENDED_PASSES (none), and what this one holds back more must be a kind or a sentence the task names.
import base64  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402

import test_secret_lists_agree as agree  # noqa: E402


def letters_only(n, seed):
    rng = random.Random(seed)
    return "".join(rng.choice(string.ascii_letters) for _ in range(n))


def digit_run(n, seed):
    rng = random.Random(seed)
    return "".join(rng.choice(string.digits) for _ in range(n))


def b64(n, seed):
    rng = random.Random(seed)
    s = [rng.choice(ALNUM + "+/") for _ in range(n)]
    s[3], s[9] = "/", "+"
    return "".join(s)


PW = "p4ss" + mixed(12, 300)
# Characters nobody sees: zero-width space, non-joiner, joiner, word joiner, BOM, soft hyphen.
HIDDEN = ["\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad"]


def glue(text, z):
    """TEXT with Z put in the middle of its last word (the value)."""
    head, _, word = text.rpartition(" ")
    return head + (" " if head else "") + word[:len(word) // 2] + z + word[len(word) // 2:]


def basic(user, password):
    return base64.b64encode(("%s:%s" % (user, password)).encode("utf-8")).decode("ascii")


JWT = "ey" + "J" + mixed(24, 301) + ".ey" + "J" + mixed(40, 302) + "." + mixed(43, 303)
JWT_TWO = "ey" + "J" + mixed(24, 304) + ".ey" + "J" + mixed(40, 305)
NPM = "np" + "m_" + mixed(36, 306)
HF = "h" + "f_" + letters_only(34, 307)
SENDGRID = "S" + "G." + mixed(22, 308) + "." + mixed(43, 309)
XAPP = "xa" + "pp-1-A0" + upper(9, 310) + "-" + digit_run(13, 311) + "-" + hexs(64, 312)
AWS_SECRET = b64(40, 313)
ADDRESSES = [scheme + "://app:" + PW + "@db.example.com:5432/app"
             for scheme in ("postgres", "postgresql", "mysql", "mongodb+srv", "redis", "amqp")] + [
    "redis" + "://:" + PW + "@cache:6379/0", "https" + "://deploy:" + PW + "@git.example.com/team/repo.git"]
# Secret shapes this task adds (each also read in every placement by the differential).
NEW_KEYS = [JWT, NPM, HF, SENDGRID, XAPP, ADDRESSES[0], ADDRESSES[3], ADDRESSES[7],
            "aws_secret_access_key = " + AWS_SECRET]

# (tag, text, kind): held back, with this kind in the message. Tags name the test that reads the row.
HELD = [
    ("sentence", "the password is hunter_two", "password"),
    ("sentence", "la contraseña es Mexico_lindo", "password"),
    ("sentence", "my password was super_secret", "password"),
    ("sentence", "la contraseña era Mexico_lindo", "password"),
    ("sentence", "la clave será Mexico_lindo", "password"),
    ("sentence", "la clave sera mi_clave_secreta", "password"),
    ("sentence", "the sudo password is hunter_two", "password"),
    ("sentence", "CONTRASEÑA ES Mexico_lindo", "password"),
    ("sentence", "the password is: hunter_two", "password"),
    ("sentence", "the password is $DB_PASSWORD", "password"),
    ("sentence", "my password is min-8-caracteres", "password"),
    ("sentence", "the password is xx-xx-xx", "password"),
    ("sentence", "the password is <hunter2!>", "password"),
    ("sentence", "the password is hunter_two.", "password"),
    ("lookup", "password: getenv(x)hunter2", "password"),
    ("lookup", 'password = os.getenv("DB_PASSWORD")hunter2', "password"),
    ("lookup", 'password: ENV["DB_PASSWORD"]Hunter2', "password"),
    ("lookup", "password: process.env.DB_PASSWORD;hunter2", "password"),
    ("lookup", 'password = os.environ["DB_PASSWORD"]+"hunter2"', "password"),
    ("lookup", 'password = getenv("A") || "hunter2!"', "password"),
    ("lookup", 'password = process.env.A || "secreto"', "password"),
    ("lookup", 'password = getenv("DB_PASS")\npassword = getenv("DB_PASS") || "hunter2!"', "password"),
    ("lookup", "password: xgetenv(a)Hunter2", "password"),
    ("address", "DATABASE_URL=" + ADDRESSES[0], "address with a password"),
    ("address", "use " + ADDRESSES[1], "address with a password"),
    ("address", "MYSQL_URL=" + ADDRESSES[2], "address with a password"),
    ("address", "mongo: " + ADDRESSES[3], "address with a password"),
    ("address", "REDIS_URL=" + ADDRESSES[4], "address with a password"),
    ("address", ADDRESSES[5], "address with a password"),
    ("address", "redis with no user " + ADDRESSES[6], "address with a password"),
    ("address", "git clone " + ADDRESSES[7], "address with a password"),
    ("address", '{"url": "' + ADDRESSES[0] + '"}', "address with a password"),
    ("header", "Authorization: Bearer " + mixed(32, 320), "Authorization header"),
    ("header", "curl -H 'Authorization: Bearer " + mixed(24, 325) + "' https://api.example.com", "Authorization header"),
    ("header", 'headers = {"Authorization": "Bearer ' + letters_only(40, 321) + '"}', "Authorization header"),
    ("header", "authorization: basic " + b64(24, 322), "Authorization header"),
    ("header", "AUTHORIZATION: BEARER " + mixed(30, 323), "Authorization header"),
    ("header", 'Authorization: Bearer "' + mixed(30, 324) + '"', "Authorization header"),
    ("header", "Authorization: Bearer <token>" + mixed(14, 326), "Authorization header"),
    ("header", "Authorization: Bearer $TOKEN-" + mixed(14, 327), "Authorization header"),
    ("header", "curl -u admin:hunter2 https://api.example.com", "password in curl -u"),
    ("header", "curl --user deploy:S3cret https://api.example.com", "password in curl -u"),
    ("header", "curl -sS -uadmin:hunter2 https://api.example.com", "password in curl -u"),
    ("header", 'curl -u "admin:correct horse" https://x', "password in curl -u"),
    ("header", "curl -u admin:$PASS-prod https://x", "password in curl -u"),
    ("token", "token " + JWT, "JWT"),
    ("token", "Bearer%20" + JWT, "JWT"),
    ("token", "NPM_TOKEN in .npmrc: " + NPM, "npm token"),
    ("token", "huggingface " + HF, "Hugging Face token"),
    ("token", "slack app " + XAPP, "Slack token"),
    ("token", "sendgrid " + SENDGRID, "SendGrid key"),
    ("token", "aws_secret_access_key = " + AWS_SECRET, "AWS secret key"),
    ("token", "AWS_SECRET_ACCESS_KEY=" + AWS_SECRET, "AWS secret key"),
    # Placeholders of x's in a key's shape: held back before (the other readers let them pass), and still.
    ("token", "use " + SK + "proj-" + "x" * 40, "API key"),
    ("token", "s" + "k_live_" + "x" * 20, "Stripe key"),
    # The key word in capitals with its accent (main folds only ASCII).
    ("token", "CONTRASEÑA: Hunter2024!", "password"),
    ("token", "CONTRASEÑA = Mexico#1", "password"),
    ("token", "LA CONTRASEÑA ES Mexico_lindo", "password"),
    # A placeholder after Bearer or curl -u passes; text glued to it does not.
    ("header", "curl -u admin:<password>x https://x", "password in curl -u"),
    ("address", "postgres" + "://user:<password>x@db/app", "address with a password"),
    ("address", "postgres" + "://user:${DB_PASS}2@db/app", "address with a password"),
    # Round 3: Basic is base64 of user:password, the password judged as curl -u's; a ${…} default is judged too.
    ("header", "Authorization: Basic " + basic("deploy", PW), "Authorization header"),
    ("header", "Authorization: Basic " + basic("admin", "hunter2"), "Authorization header"),
    ("address", "postgres" + "://u:${DB_PASS:-" + PW + "}@db/app", "address with a password"),
    # A value of a new kind split by a character nobody sees, held back as the same value without it.
] + [("token", glue(t, z), k) for z in HIDDEN for t, k in (
    (NPM, "npm token"), (HF, "Hugging Face token"), (SENDGRID, "SendGrid key"), (JWT, "JWT"),
    ("DATABASE_URL=" + ADDRESSES[0], "address with a password"), ("Authorization: Bearer " + mixed(30, 328), "Authorization header"))]
# (tag, text): passes. What the task names, and what passed after UAK-251 and still must.
PASSES = [
    ("sentence", "the password is <your-password>"),
    ("sentence", "la contraseña es ${DB_PASSWORD}"),
    ("sentence", "the password is ********"),
    ("sentence", "the password reset email is broken"),
    ("sentence", "La contraseña es obligatoria"),
    ("sentence", "my password is incorrect"),
    ("sentence", "la contraseña es de mínimo 8 caracteres"),
    ("sentence", "la clave: id_usuario es la llave"),
    ("sentence", "password: hunter_two"),
    ("sentence", "contraseña = Mexico_lindo"),
    ("sentence", "password: settings.DB_PASSWORD"),
    ("lookup", 'password = os.getenv("DB_PASSWORD")'),
    ("lookup", 'password = os.getenv("DB_PASSWORD").strip()'),
    ("lookup", "password: process.env.DB_PASSWORD"),
    ("lookup", "const password = process.env.DB_PASSWORD;"),
    ("lookup", 'DB_PASSWORD = ENV["DB_PASSWORD"]'),
    ("lookup", 'password = os.environ["DB_PASSWORD"]'),
    ("lookup", "password = os.environ.get('DB_PASSWORD')"),
    ("lookup", "$password = getenv('DB_PASSWORD');"),
    ("lookup", "$password = $_ENV['DB_PASSWORD'];"),
    ("lookup", 'String password = System.getenv("DB_PASSWORD");'),
    ("lookup", 'char *password = std::getenv("DB_PASSWORD");'),
    ("lookup", "const password = import.meta.env.VITE_DB_PASSWORD"),
    ("lookup", "const password = `${process.env.DB_PASSWORD}`"),
    ("lookup", 'password = input("Password: ")'),
    ("lookup", 'password = getpass.getpass("Password: ")'),
    ("address", "postgres" + "://app@db.example.com/app"),
    ("address", "redis" + "://localhost:6379/0"),
    ("address", "https://example.com/path"),
    ("address", "open http://localhost:3000/@vite/client"),
    ("address", "ssh" + "://git@github.com:22/team/repo.git"),
    ("address", "docs at https://user@example.com/x and https://example.com:8443/a@b"),
    ("header", "Authorization: Bearer <token>"),
    ("header", "Authorization: Bearer"),
    ("header", 'headers = {"Authorization": f"Bearer {API_KEY}"}'),
    ("header", 'headers = {"Authorization": "Bearer " + token}'),
    ("header", "fetch(url, { headers: { Authorization: `Bearer ${token}` } })"),
    ("header", 'curl -H "Authorization: Bearer $TOKEN" https://api.example.com'),
    ("header", "Authorization: Bearer ${API_TOKEN}"),
    ("header", "curl -u $USER:$PASS https://x"),
    ("header", 'curl -u "$CLIENT_ID:$CLIENT_SECRET" https://x'),
    ("header", "curl -u admin: https://x"),
    ("header", "curl -u admin https://x"),
    ("header", "git push -u origin main"),
    ("header", "docker run -u 1000:1000 node"),
    ("header", "curl --user-agent Foo:bar https://x"),
    ("token", "a JWT-looking word of two parts " + JWT_TWO),
    ("token", "export API_KEY=$OTHER"),
    ("token", 'SECRET_KEY = os.environ["SECRET_KEY"]'),
    ("token", "commit " + hexs(40, 330) + " fixed it"),
    ("token", "task " + UUID),
    ("token", 'API_KEY = os.getenv("API_KEY")'),
    ("token", "const API_KEY = process.env.API_KEY;"),
    ("token", 'export GITHUB_TOKEN="$GH_TOKEN"'),
    ("token", "OPENAI_API_KEY="),
    ("token", 'if API_KEY == "":'),
    ("token", "export API_KEY=${OPENAI_API_KEY}"),
    ("token", "API_KEY=<your-api-key>"),
    ("token", "SECRET_KEY=********"),
    ("token", "AWS_ACCESS_KEY_ID=see-the-vault"),
    ("token", "the MAX_TOKENS=4096 setting"),
    ("token", "set npm_config_registry and hf_hub_download"),
    ("json", '{"password": ""}'),
    ("json", '{"type": "password", "label": "Password"}'),
    ("json", '<input type="password" name="password">'),
    ("json", "password: string"),
    # An address or a header whose password is a placeholder, and prose after Authorization: (the human, 2026-12-04).
    ("address", "postgres" + "://<username>:<password>@host/db"),
    ("address", "postgres" + "://user:password@localhost:5432/app"),
    ("address", "mysql" + "://root:${MYSQL_PASSWORD}@db/app"),
    ("address", "redis" + "://:$REDIS_PASSWORD@cache:6379"),
    ("address", "mongodb+srv" + "://admin:********@cluster0.example.net/app"),
    ("address", "amqp" + "://guest:changeme@rabbit:5672"),
    ("address", "https" + "://user:example@git.example.com/x.git"),
    ("address", "postgres" + "://USER:SECRET@db/app"),
    ("header", "the Authorization: header is required"),
    ("header", "Authorization: Basically the token goes in a header"),
    ("header", "Authorization: Token <your-token>"),
    ("header", "curl -H 'Authorization: Basic <base64>' https://x"),
    ("header", "curl -u user:pass https://api.example.com"),
    ("header", "curl -u admin:password https://x"),
    ("header", "curl -u $USER:<password> https://x"),
    # Round 3 (review of round 2): a placeholder after Bearer, Basic or Token, in an address or after curl -u is one
    # judgement (prompt_ph in the guard); prose and words that are not a token pass.
    ("header", "Authorization: Bearer YOUR_TOKEN"), ("header", "Authorization: Bearer your_token_here"),
    ("header", "Authorization: Bearer undefined"), ("header", "Authorization: Bearer null"),
    ("header", "Authorization: Bearer [REDACTED]"), ("header", "Authorization: Bearer {{token}}"),
    ("header", "Authorization: Bearer ${localStorage.getItem('token')}"),
    ("header", "headers: { Authorization: `Bearer ${localStorage.getItem(\"token\")}` }"),
    ("header", "The Authorization: Bearer scheme is defined in RFC 6750"),
    ("header", "Authorization: Basic base64(user:pass)"), ("header", "Authorization: Basic " + basic("user", "pass")),
    ("header", "Authorization: Basic " + basic("admin", "admin")), ("header", "Authorization: Basic authentication is weak"),
    ("header", "Authorization: Basic " + basic("Aladdin", "open sesame")),
    ("header", "curl -H 'Authorization: Bearer abc.def.ghi' https://api.example.com"),
    ("header", "Authorization: Bearer password1"), ("header", "Authorization: Bearer eyJhbGciOi..."),
    ("header", 'o.headers.Authorization="Bearer "+n.token,o.headers["X-Id"]=n.id'),
    ("header", "Authorization: Token token=\"YOUR_TOKEN\""), ("header", "curl -u elastic:changeme https://x"),
    ("header", "curl -u api:YOUR_API_KEY https://x"), ("header", "curl -u guest:guest https://x"),
    ("address", "postgresql" + "://postgres:postgres@localhost:5432/app"), ("address", "amqp" + "://guest:guest@rabbit:5672"),
    ("address", "mysql" + "://root:root@127.0.0.1:3306/shop"), ("address", "postgres" + "://app:app@db/app"),
    ("address", "postgres" + "://user:passwords@db/app"), ("address", "postgres" + "://postgres:mysecretpassword@localhost"),
    ("address", "postgresql" + "://postgres:[YOUR-PASSWORD]@db.example.supabase.co:5432/postgres"),
    ("address", 'f"postgresql' + '://{user}:{password}@{host}/{db}"'), ("address", "postgres" + "://u:%s@h/db"),
    ("address", "postgres" + "://u:${DB_PASS:-}@db/app"), ("address", "git clone https" + "://<user>:<token>@github.com/o/r.git"),
    ("address", "postgres" + "://usuario:contraseña@localhost/db"),
    # As main reads the key word: at a word's start (`enclave` is not `clave`), its value after the last : or = of the
    # word after it (round 3: the minified line was held back for the comma of `"",user:""`).
    ("json", "enclave: Abc12345"), ("json", '(()=>{var e={password:"",user:""};window.__cfg=e})();'),
    # What the rules that guess held back (removed, 2026-12-04): judged as main judges them.
    ("token", "const API_KEY = import.meta.env.VITE_API_KEY"),
    ("token", "SECRET_KEY = None"),
    ("token", "API_KEY=your_api_key_here"),
    ("json", '{"password": "${DB_PASS}"}'),
    ("json", '{"password": "********"}'),
]


def check_many(ctx, texts, fn=None, timeout=1800):
    """[(exit code, first line of stderr)] of check_prompt over each text, in one bash: the function as the guard (or
    FN) defines it, with `exit 2` read as `return 2` and the black box left out. Each text goes through a file: a
    Windows command line is globbed and its quotes rewritten."""
    ctx["runs"] = ctx.get("runs", 0) + 1
    n = ctx["runs"]
    src = fn if fn is not None else function_source(ctx)
    (ctx["tmp"] / ("fn-%d.sh" % n)).write_text(src.replace("  exit 2\n}", "  return 2\n}"), encoding="utf-8", newline="\n")
    (ctx["tmp"] / ("in-%d" % n)).write_bytes(b"".join(t.encode("utf-8") + b"\0" for t in texts))
    drive = ('set -u; LC_ALL=C; export LC_ALL; NL=$\'\\n\'; SHORT=1024; [ "${BASH_VERSINFO[0]}" -ge 4 ] || SHORT=0; '
             'SHORT=${UAK_TEST_SHORT:-$SHORT}; here=.; bash() { :; }; . "./$1"; '
             'while IFS= read -r -d "" t; do check_prompt "$t" 2> err.txt; rc=$?; line=; '
             'IFS= read -r line < err.txt || :; printf "%s\\t%s\\n" "$rc" "$line"; done < "$2"')
    out = subprocess.run([ctx["bash"], "-c", drive, "drive", "fn-%d.sh" % n, "in-%d" % n], capture_output=True,
                         cwd=str(ctx["tmp"]), env=env(), timeout=timeout)
    rows = out.stdout.decode("utf-8", "replace").split("\n")[:-1]
    expect(len(rows) == len(texts), "the driver answered %d of %d texts: %s" % (len(rows), len(texts),
                                                                               out.stderr.decode("utf-8", "replace")[-400:]))
    return [(int(r.split("\t", 1)[0]), r.split("\t", 1)[1]) for r in rows]


def function_source(ctx):
    text = (ctx["pkg"] / ".uak/bin/guard").read_text(encoding="utf-8")
    m = re.search(r"^check_prompt\(\) \{\n.*?^\}\n", text, re.M | re.S)
    expect(m, "check_prompt is not in the guard")
    return m.group(0)


def check_file(ctx, text):
    """guard check-prompt TEXT, the text read from a file (a Windows command line is globbed, its quotes rewritten)."""
    (ctx["tmp"] / "prompt.txt").write_text(text, encoding="utf-8", newline="\n")
    return subprocess.run([ctx["bash"], "-c", '"$1" check-prompt "$(cat prompt.txt)"', "guard", guard(ctx["pkg"])],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ctx["tmp"]), env=env(),
                          timeout=60)


def kind_of(line):
    m = re.search(r"secret \((.+), line [0-9]+, column [0-9]+, starts with", line)
    return m.group(1) if m else None


def rows_named(ctx, tags):
    """Every HELD row of TAGS is held back with its kind, and every PASSES row of TAGS passes (one bash for all), and
    one of each through the guard itself."""
    held = [r for r in HELD if r[0] in tags]
    passes = [r for r in PASSES if r[0] in tags]
    got = check_many(ctx, [r[1] for r in held] + [r[1] for r in passes])
    wrong = ["%r -> rc %d %s, want %s" % (t, rc, kind_of(line), k) for (_, t, k), (rc, line) in zip(held, got)
             if rc != 2 or kind_of(line) != k]
    wrong += ["%r -> rc %d %s, want a pass" % (t, rc, kind_of(line)) for (_, t), (rc, line) in zip(passes, got[len(held):])
              if rc != 0]
    for _, text, kind in held[:1]:
        out = check_file(ctx, text)
        if out.returncode != 2 or "(%s," % kind not in out.stderr:
            wrong.append("guard check-prompt %r -> %d %s" % (text, out.returncode, out.stderr[:200]))
    for _, text in passes[:1]:
        out = check_file(ctx, text)
        if out.returncode != 0:
            wrong.append("guard check-prompt %r -> %d %s" % (text, out.returncode, out.stderr[:200]))
    expect(held and passes and not wrong, "; ".join(wrong) or "no rows")
    return "%d held back with their kind, %d pass" % (len(held), len(passes))


def a_password_said_in_a_sentence_is_held_back(ctx):
    return rows_named(ctx, ("sentence",))


def a_value_must_be_the_lookup(ctx):
    return rows_named(ctx, ("lookup",))


def an_address_with_a_password_is_held_back(ctx):
    return rows_named(ctx, ("address",))


def a_bearer_line_is_held_back(ctx):
    return rows_named(ctx, ("header",))


def a_token_of_another_service_is_held_back(ctx):
    """The new kinds, and UAK-252's table through this reader: every text secret_like and secret-scan refuse is held
    back (SHARED, the guard's differences, OWN), the near misses pass, and the placeholders of x's this scan held back
    before stay held back (no row held back today passes)."""
    said = rows_named(ctx, ("token",))
    rows = [(t, want) for _, t, want in agree.SHARED] + [(t, True) for _, t, _ in agree.GUARD_DIFFERS] + [
        (t, True) for _, t in agree.OWN]
    got = check_many(ctx, [t for t, _ in rows])
    wrong = ["%r -> rc %d, want %s" % (agree.shown(t), rc, "held" if want else "passed")
             for (t, want), (rc, _) in zip(rows, got) if rc != (2 if want else 0)]
    expect(not wrong, "; ".join(wrong))
    return "%s; UAK-252's %d rows (%d shared, %d differences, %d own kinds) as secret_like and secret-scan read them" % (
        said, len(rows), len(agree.SHARED), len(agree.GUARD_DIFFERS), len(agree.OWN))


# ---- what passed still passes, and nothing held back today passes ----

# The reviewer's 208 inputs of 2026-12-03 rebuilt from their description: env lookups in 7 languages, placeholders,
# field names, sk-learn, the accepted class (a word with _ and no digit), contrived lookups, provider keys, PEM, a
# segmented sk- body of digit groups, accents. Each row: (tag, text); a tag in NEW_HELD may be held back where main let
# it pass, every other row must get main's answer.
LOOKUPS = ['os.getenv("DB_PASSWORD")', 'os.environ["DB_PASSWORD"]', "os.environ.get('DB_PASSWORD')",
           "process.env.DB_PASSWORD", 'ENV["DB_PASSWORD"]', 'ENV.fetch("DB_PASSWORD")', "getenv('DB_PASSWORD')",
           'System.getenv("DB_PASSWORD")', 'os.Getenv("DB_PASSWORD")', 'std::env::var("DB_PASSWORD")',
           'Environment.GetEnvironmentVariable("DB_PASSWORD")']
KEYWORDS = ["password", "DB_PASSWORD", "contraseña", "clave"]
REAL_PASSWORDS = ["hunter2!", "S3cr3t#2026", "p4ss-w0rd", "$ecret99", "Hunter2024!", "tr0ub4dor&3", "x9Kq!vR2"]
ACCEPTED = ["hunter_two", "Mexico_lindo", "super_secret", "mi_clave_secreta"]


def review_rows():
    rows = [("lookup-lang", "%s%s%s" % (k, sep, lk)) for k in KEYWORDS for sep in (": ", " = ") for lk in LOOKUPS]
    for sep in (": ", " = ", "="):
        rows += [("placeholder", "password%s%s" % (sep, ph)) for ph in (
            "${DB_PASSWORD}", "$DB_PASSWORD", "<your-password>", "<password>", "********", "xxxxxxxx", "min-8-caracteres",
            '"********"')]
    rows += [("field", "%s: %s" % (k, f)) for k in ("clave", "password") for f in (
        "id_usuario", "user_password", "settings.DB_PASSWORD", "config.password_field", "password_hash", "form.password")]
    rows += [("near", t) for _, t in PASS if _ == "sk"] + [("near", t) for _, t, w in agree.SHARED if not w]
    rows += [("accepted", "%s: %s" % (k, a)) for k in ("password", "contraseña") for a in ACCEPTED]
    rows += [("accepted", "password = %s" % a) for a in ACCEPTED]
    rows += [("accepted-sentence", "%s %s" % (s, a)) for s in ("the password is", "la contraseña es") for a in ACCEPTED]
    rows += [("contrived", t) for t in ("password: getenv(x)hunter2", "password = xgetenv(a)Hunter2",
                                         "password: os.environ_hunter2!", "clave: process.env.X-hunter2",
                                         'password: ENV["X"]Hunter2024!', "contraseña: getenv(a)S3cr3t")]
    rows += [("real", tpl % p) for p in REAL_PASSWORDS for tpl in (
        "password: %s", "la contraseña es %s", "my password is %s", 'password = "%s"')]
    rows += [("provider", t) for _, t, k, _ in BLOCK if k not in ("password",)]
    rows += [("pem", agree.BEGIN + k + " PRIVATE KEY-----") for k in ("RSA", "EC", "OPENSSH", "ENCRYPTED")]
    rows += [("segmented", "key " + SK + "-".join(digit_run(8, 340 + i) for i in range(4)))]
    rows += [("accent", t) for t in ("año ñandú " + "gh" + "p_" + mixed(36, 341), "contraseña: Ñandú_2024!",
                                      "la contraseña es: ñandú", "CONTRASEÑA es obligatoria")]
    rows += [("prose", t) for t in ("open PR 67 and review task 31", "the password field is required",
                                     "reset your password: it expires", "commit " + hexs(40, 342), "id " + UUID,
                                     "La clave del éxito es la constancia", "passwords: two of them",
                                     "my password manager is great", "the passwd file", "enclave mode on")]
    return rows


REVIEW = review_rows()
# Tags whose rows main let pass and this task holds back (its sentences, its lookups, the shapes it adds).
NEW_HELD = {"accepted-sentence", "contrived", "segmented"}

# What main held back and this task lets through: none. A pass added on purpose is a row here and a change of this
# number.
INTENDED_PASSES = {
    # Round 3: main read the two characters \n as part of the value (`%s\n",` has a comma: a default) and held it back;
    # through the hook a newline arrives as those two characters, so the text is read with \n as a line's end, and a
    # value ends there (the review of round 2): the value is `%s`, a placeholder too short to be a password.
    'printf("password: %s\\n", masked);': "a value ends at \\n as at a newline",
}
INTENDED_COUNT = 1

# Every key shape the three readers know, and the shapes this task adds, in every placement: what stands before or
# after it (UAK-252's placements and glue), in a sentence, after a key word, in a JSON string, on a second line as the hook
# gives it (\n) or as a person types it.
KEY_SHAPES = list(agree.KEYS) + NEW_KEYS
MORE_PLACES = [("password: ", ""), ("the key is ", "."), ('{"k": "', '"}'), ("export X=", ""), ("line one\\n", ""),
               ("line one\n", ""), ("line one\\n  ", " ok"), ("Authorization: Bearer ", ""), ("`", "`"), ("(", "),"),
               ("año ñandú ", ""), ("\\t", ""), ("x\\r\\n", ""), ("-H 'X-Key: ", "'"), ("\u00a0", ""),
               ("key=", "&b=1"), ("<", "/>"), ("\x1b[31m", "\x1b[0m")]


def key_placements():
    out = []
    for i, key in enumerate(KEY_SHAPES):
        out += [b + key + a for b, a in agree.PLACES + MORE_PLACES]
        out += [key + g for g in agree.GLUE_AFTER] + [g + key for g in agree.GLUE_BEFORE]
        out += [key + "-" + key, key + KEY_SHAPES[(i + 1) % len(KEY_SHAPES)]]
    return out


PASSWORD_TEMPLATES = ["password: %s", "password=%s", "Password = %s", "PASSWORD: %s", "contraseña: %s", "contraseña es %s",
                      "la contraseña de sudo es %s", "my password is %s", "the password was %s", "clave: %s", "passwd: %s",
                      "DB_PASSWORD=%s", 'password = "%s"', '{"password": "%s"}', "password: '%s'", "sudo password is %s",
                      "password for db: %s", "line one\\npassword: %s", "line one\npassword: %s", "hola\\n  la password: %s ok",
                      "mypassword of password: %s", "password: password: %s", "password:password: %s",
                      "password = getenv(\"A\")\npassword: %s", "CONTRASEÑA: %s", "la clave era %s", "la clave será %s",
                      "password: %s, user: ana", "password is: %s", "the root password is %s", "the password is %s.",
                      "la contraseña es %s, ok", "password: %s.", "password: %s)", "password = %s;", "(password: %s)"]
PASSWORD_VALUES = REAL_PASSWORDS + ACCEPTED + ["Mexico lindo", "correct horse battery", "${DB_PASSWORD}", "<your-password>",
                                               "********", "obligatoria", 'os.getenv("X")', "getenv(x)hunter2", "abc12",
                                               "<api2key>"]


def differential_inputs(wide=False):
    """(tag, text): the rows of this file and UAK-252's, the review rows, every key shape in every placement, and every
    password value in every template; WIDE adds random joins of their pieces (the hand-in's 10,000)."""
    items = [("row", t) for _, t, _, _ in BLOCK] + [("row", t) for _, t in PASS]
    items += [(tag, t) for tag, t, _ in HELD] + [("must-pass", t) for _, t in PASSES]
    items += [("row", t) for _, t, _ in agree.SHARED] + [("key", t) for _, t, _ in agree.GUARD_DIFFERS] + [
        ("key", t) for _, t in agree.OWN] + [("key", t) for t in agree.IN_THE_RUN]
    items += [(tag, t) for tag, t in REVIEW]
    items += [("key", t) for t in key_placements()]
    items += [("password", tpl % v) for tpl in PASSWORD_TEMPLATES for v in PASSWORD_VALUES]
    items += [("must-pass", t) for t in REJECTED_ROUND_2]
    seen, out = set(), []
    for tag, t in items:
        if t not in seen:
            seen.add(t)
            out.append((tag, t))
    if wide:
        rng = random.Random(283)
        pieces = ([k for k in KEY_SHAPES] + [tpl % v for tpl in PASSWORD_TEMPLATES for v in PASSWORD_VALUES[:9]] +
                  [t for _, t in PASSES] + [t for _, t in REVIEW] + ["the", "is", "=", ":", '"', "'", "\\n", "\n", "-", "_"])
        while len(out) < 10000:
            t = "".join(rng.choice(pieces) + rng.choice(("", " ", "-", "\\n", "\n", "\t")) for _ in range(rng.randint(2, 4)))
            if t not in seen:
                seen.add(t)
                out.append(("random", t))
    return out


def differential(ctx, wide=False):
    items = differential_inputs(wide)
    if os.name == "nt" and not wide:
        # A program costs 20-50 ms on Git Bash: Windows reads every tenth input (the same code reads all on Linux and
        # macOS), which still puts each key shape in several placements.
        # Each intended pass is always read: it is checked to pass, and a sample without it cannot (CI run 47409960103:
        # the printf row is the 3300th input, outside every tenth).
        items = [it for i, it in enumerate(items) if i % 10 == 0 or it[1] in INTENDED_PASSES]
    texts = [t for _, t in items]
    before = [rc for rc, _ in check_many(ctx, texts, MAIN_CHECK_PROMPT)]
    after = [rc for rc, _ in check_many(ctx, texts)]
    lost = [(tag, t) for (tag, t), b, a in zip(items, before, after) if b == 2 and a == 0]
    gained = [(tag, t) for (tag, t), b, a in zip(items, before, after) if b == 0 and a == 2]
    return items, before, after, lost, gained


# Where this task holds back what main let pass: its named kinds and sentences (tags of HELD), the key shapes that
# secret_like and secret-scan refuse, and keys or passwords placed where main missed them (glued, a hook's second line).
GAINED_TAGS = {"sentence", "lookup", "address", "header", "token", "key", "password", "random"} | NEW_HELD


def nothing_held_back_today_passes(ctx, wide=None):
    wide = ctx.get("wide") if wide is None else wide
    items, before, after, lost, gained = differential(ctx, wide)
    expect(len(INTENDED_PASSES) == INTENDED_COUNT, "%d intended passes, %d expected" % (len(INTENDED_PASSES), INTENDED_COUNT))
    bad = ["main held back, now passes: %r" % agree.shown(t) for _, t in lost if t not in INTENDED_PASSES]
    bad += ["intended pass %r is not a pass" % agree.shown(t) for t in INTENDED_PASSES if t not in [x for _, x in lost]]
    bad += ["now held back, %s: %r" % (tag, agree.shown(t)) for tag, t in gained if tag not in GAINED_TAGS]
    keys = sum(1 for tag, _ in items if tag == "key")
    part = 10 if os.name == "nt" and not wide else 1
    expect(len(items) >= (10000 if wide else 2000) // part and keys >= 40 * len(KEY_SHAPES) // part,
           "too few inputs: %d (%d keys)" % (len(items), keys))
    expect(not bad, "; ".join(bad[:40]))
    return "%d inputs (%d key placements of %d shapes): main held back %d, this %d; %d pass now that main held back " \
           "(%d intended), %d held back now that main let pass (%s)" % (
               len(items), keys, len(KEY_SHAPES), before.count(2), after.count(2), len(lost), INTENDED_COUNT, len(gained),
               ", ".join("%s %d" % (k, sum(1 for tag, _ in gained if tag == k)) for k in sorted(set(t for t, _ in gained))))


def what_passed_still_passes(ctx):
    """Every row that must pass (the task's, this file's, the review's that main let pass and no new kind names) passes,
    and the review rows get main's answer except where this task holds back more on purpose."""
    rows = [t for _, t in PASSES] + [t for _, t in PASS] + [t for t, k in ORDINARY if k is None]
    got = check_many(ctx, rows)
    wrong = ["%r -> rc %d %s" % (t, rc, kind_of(line)) for t, (rc, line) in zip(rows, got) if rc != 0]
    texts = [t for _, t in REVIEW]
    before = check_many(ctx, texts, MAIN_CHECK_PROMPT)
    after = check_many(ctx, texts)
    for (tag, t), (b, _), (a, line) in zip(REVIEW, before, after):
        want = 2 if tag in NEW_HELD else b
        if a != want:
            wrong.append("review %s %r: main %d, now %d (%s), want %d" % (tag, agree.shown(t), b, a, kind_of(line), want))
    expect(len(REVIEW) >= 200 and not wrong, "; ".join(wrong) or "%d review rows" % len(REVIEW))
    return "%d rows pass; %d review rows: %d held back by main, %d now (%d on purpose)" % (
        len(rows), len(REVIEW), sum(1 for b, _ in before if b == 2), sum(1 for a, _ in after if a == 2),
        sum(1 for tag, _ in REVIEW if tag in NEW_HELD))


def a_line_of_a_hook_message_is_read(ctx):
    """Through the hook a newline is \\n: a key or a password at the start of a later line is held back, and its place
    is the line and column the person sees."""
    key = SK + "admin-" + mixed(40, 350)
    cases = [("first line\n" + key, "API key", 2, 1), ("hola\npassword: hunter2!", "password", 2, 1),
             ("a\nb\n  " + NPM + " c", "npm token", 3, 3), ("x\n" + "DATABASE_URL=" + ADDRESSES[0], "address with a password", 2, 14),
             ("uno\ndos\nla contraseña es Mexico_lindo", "password", 3, 4),
             ("set it:\nAuthorization: Bearer " + mixed(30, 354), "Authorization header", 2, 1),
             ("x\n\tcurl -u admin:hunter2 https://x", "password in curl -u", 2, 7)]
    wrong = []
    for text, kind, line, col in cases:
        for how in (hook, check_file):
            out = how(ctx, text)
            want = "(%s, line %d, column %d," % (kind, line, col)
            if out.returncode != 2 or want not in out.stderr:
                wrong.append("%s %r: want %s, got %d %s" % (how.__name__, text, want, out.returncode, out.stderr[:160]))
    for text in ("first line\nsecond line", "line one\nthe password reset email is broken", "a\\nb\nc"):
        out = hook(ctx, text)
        if out.returncode != 0:
            wrong.append("hook %r held back: %s" % (text, out.stderr[:160]))
    expect(not wrong, "; ".join(wrong))
    return "%d messages, through the hook and check-prompt" % len(cases)


def what_is_shown_is_clean(ctx):
    """The message names the kind, the place and the first four characters of the match, which start at the kind's
    prefix or key word: at most one character of a long token, none of a password. No control character reaches the
    terminal, whatever surrounds the secret (read as bytes)."""
    cases = [("the password is hunter_two", "pass"), ("la contraseña es Mexico_lindo", "cont"), ("CONTRASEÑA: Hunter2024!", "CONT"),
             ("DATABASE_URL=" + ADDRESSES[0], "post"), ("token " + JWT, JWT[:4]),
             ("x " + NPM, "npm_"), ("x " + HF, HF[:4]), ("x " + SENDGRID, SENDGRID[:4]), ("x " + XAPP, "xapp"),
             ("Authorization: Bearer " + mixed(30, 351), "Auth"), ("curl -u admin:hunter2 x", "-u "),
             ("aws_secret_access_key = " + AWS_SECRET, "aws_")]
    wrong = []
    for text, four in cases:
        out = check_file(ctx, text)
        if out.returncode != 2 or 'starts with "%s")' % four not in out.stderr:
            wrong.append("%r: want %r in %r" % (text, four, out.stderr[:200]))
    junk = "".join(chr(c) for c in list(range(1, 9)) + list(range(11, 32)) + [127])
    for text in (junk + "\npassword: hunter2!" + junk, "\x1b]0;x\x07" + "AK" + "IA" + upper(16, 352) + "\x1b[2J",
                 "\x1b[31m" + NPM + "\x08\x08", junk + "\n" + "Authorization: Bearer " + mixed(20, 353) + junk,
                 "\x1b[31m" + "postgres" + "://u:" + PW + "@h\x07", "curl -u\x0b\x0cadmin:hunter2 https://x"):
        (ctx["tmp"] / "junk.txt").write_bytes(text.encode("utf-8"))
        out = subprocess.run([ctx["bash"], "-c", '"$1" check-prompt "$(cat junk.txt)"', "guard", guard(ctx["pkg"])],
                             capture_output=True, cwd=str(ctx["tmp"]), env=env(), timeout=60)
        bad = sorted(set(b for b in out.stderr if (b < 32 and b != 10) or b >= 127))
        if out.returncode != 2 or bad:
            wrong.append("%r: rc %d, bytes %r in %r" % (text[:30], out.returncode, bad, out.stderr[:160]))
    expect(not wrong, "; ".join(wrong))
    return "%d kinds show their prefix; messages with control bytes print none" % len(cases)


def timed_hook(ctx, text):
    started = time.monotonic()
    out = hook(ctx, text)
    return out, time.monotonic() - started


def work(ctx, text):
    """The programs check_prompt starts for TEXT (grep, awk, tr, wc), counted in one bash: each is a function that
    appends a mark to a file and runs the program."""
    (ctx["tmp"] / "work-fn.sh").write_text(function_source(ctx).replace("  exit 2\n}", "  return 2\n}"), encoding="utf-8",
                                           newline="\n")
    (ctx["tmp"] / "work-in.txt").write_text(text, encoding="utf-8", newline="\n")
    drive = ('LC_ALL=C; export LC_ALL; NL=$\'\\n\'; SHORT=1024; [ "${BASH_VERSINFO[0]}" -ge 4 ] || SHORT=0; here=.; '
             'bash() { :; }; : > marks; for p in grep awk tr wc; do eval "$p() { printf x >> marks; command $p \\"\\$@\\"; }"; '
             'done; . ./work-fn.sh; t=$(cat work-in.txt); check_prompt "$t" 2>/dev/null; rc=$?; '
             'printf "%s %s" "$rc" "$(command wc -c < marks)"')
    out = subprocess.run([ctx["bash"], "-c", drive], capture_output=True, text=True, cwd=str(ctx["tmp"]), env=env(), timeout=600)
    rc, n = out.stdout.split()
    return int(rc), int(n)


def timed_driver(ctx, text):
    """Seconds of one check_prompt over TEXT in one bash (the function alone: no hook, no JSON), the best of three."""
    (ctx["tmp"] / "time-fn.sh").write_text(function_source(ctx).replace("  exit 2\n}", "  return 2\n}"), encoding="utf-8",
                                           newline="\n")
    (ctx["tmp"] / "time-in.txt").write_text(text, encoding="utf-8", newline="\n")
    drive = ('LC_ALL=C; export LC_ALL; NL=$\'\\n\'; SHORT=1024; [ "${BASH_VERSINFO[0]}" -ge 4 ] || SHORT=0; here=.; '
             'bash() { :; }; . ./time-fn.sh; t=$(cat time-in.txt); check_prompt "$t" 2>/dev/null; printf "%s" "$?"')
    best = None
    for _ in range(3):
        started = time.monotonic()
        out = subprocess.run([ctx["bash"], "-c", drive], capture_output=True, text=True, cwd=str(ctx["tmp"]), env=env(),
                             timeout=600)
        took = time.monotonic() - started
        expect(out.stdout == "0", "the driver answered %r %s" % (out.stdout, out.stderr[-200:]))
        best = took if best is None else min(best, took)
    return best


def a_match_costs_the_same_in_a_longer_message(ctx):
    """The same 500 matches alone, after 300 KB of plain text and before it: a scan that reads the text before each
    match again (`${text#*"$p"}` on main: 234 s for these 500 alone, measured 2026-12-04) or the rest after it (a copy of
    the rest per match: 2.4 times slower with 100 KB after, a mutant) pays it at every match; this one reads a window of
    12 KB per match (1.2 to 1.5 times; the mutant 6 times with 300 KB). Ratios of times on the same machine, so a slow or loaded machine does not
    change them."""
    matches = "\n".join("password: process.env.DB_PASSWORD_%d ok" % i for i in range(500))
    plain = ("the build passed and the parser keeps the last line of the file " * 4700)[:300000]
    alone = timed_driver(ctx, matches)
    after = timed_driver(ctx, matches + "\n" + plain)
    before = timed_driver(ctx, plain + "\n" + matches)
    said = "500 matches: %.2f s alone, %.2f s with 300 KB after them, %.2f s after 300 KB" % (alone, after, before)
    expect(after < 2 * alone + 0.3 and before < 2 * alone + 0.3, said)   # the mutant: 6 times
    return said


def a_long_message_is_answered_quickly(ctx):
    """100 KB with a password near its end, 100 KB that passes, and a thousand matches (each line, and one line). The
    work is counted (the programs started do not grow with the matches) and the time is bounded loosely (a loaded
    machine meets it); the times are printed, and CI's are the ones the acceptance reads (1 s and 3 s). How a match's
    cost does not grow with the message's length: a_match_costs_the_same_in_a_longer_message."""
    prose = ("the build passed and the parser keeps the last line of the file, " * 1600)[:100000]
    lookups = "\n".join("password: process.env.DB_PASSWORD_%d ok" % i for i in range(1000))
    one_line = " ".join("password: process.env.DB_PASSWORD_%d" % i for i in range(1000))
    cases = [("100 KB, a password near its end", prose + " password: hunter_2x!", 2, 1.0),
             ("100 KB that passes", prose + " the password reset email is broken", 0, 1.0),
             ("1000 matches that pass, then a password", lookups + "\npassword: hunter2!", 2, 3.0),
             ("1000 matches on one line", one_line, 0, 3.0),
             ("1000 keys of a near shape", " ".join(SK + "learn-model-%d-version-two" % i for i in range(1000)), 0, 3.0)]
    wrong, said = [], []
    for label, text, rc, bound in cases:
        expect(len(text) >= 30000, label)
        got, n = work(ctx, text)
        if got != rc or n > 12:
            wrong.append("%s: rc %d (want %d), %d programs started" % (label, got, rc, n))
        best = None
        for _ in range(2):
            out, took = timed_hook(ctx, text)
            best = took if best is None else min(best, took)
            if out.returncode != rc:
                wrong.append("%s: the hook answered %d" % (label, out.returncode))
            if took <= bound:
                break
        said.append("%s %.2f s, %d programs" % (label, best, n))
        if best > 3 * bound:
            wrong.append("%s took %.1f s (bound %.0f s on CI, %.0f s here)" % (label, best, bound, 3 * bound))
    expect(not wrong, "; ".join(wrong))
    return "; ".join(said)


# ---- ordinary code and examples: what main lets pass still passes, but for the fixed shapes, each named ----

VITE = """import { createClient } from '@supabase/supabase-js'
import axios from 'axios'

const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL
const SUPABASE_KEY = import.meta.env.VITE_SUPABASE_ANON_KEY
const API_KEY = import.meta.env.VITE_API_KEY
const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:3000'

export const supabase = createClient(SUPABASE_URL, SUPABASE_KEY)

export async function getItems() {
  const res = await fetch(`${API_URL}/items`, {
    headers: { Authorization: `Bearer ${API_KEY}`, 'Content-Type': 'application/json' },
  })
  return res.json()
}

export const api = axios.create({ baseURL: API_URL, headers: { 'X-API-Key': API_KEY } })"""
DJANGO = """import os
from pathlib import Path
from decouple import config

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = config('SECRET_KEY')
DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = ['localhost', '127.0.0.1']

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'app'),
        'USER': os.environ.get('DB_USER', 'postgres'),
        'PASSWORD': os.environ.get('DB_PASSWORD'),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': '5432',
    }
}
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
]
STRIPE_SECRET_KEY = os.environ["STRIPE_SECRET_KEY"]
SECRET_KEY = env('SECRET_KEY')
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD")"""
ENV_EXAMPLE = """# Copy to .env and fill in your own values
PORT=3000
DATABASE_URL=postgres://user:password@localhost:5432/app
OPENAI_API_KEY=your-key-here
API_KEY=your_api_key_here
SECRET_KEY=changeme
STRIPE_SECRET_KEY=
JWT_SECRET=YOUR_JWT_SECRET
GITHUB_TOKEN=xxxxxxxx
SESSION_SECRET=<random-string>"""
COMPOSE = """services:
  db:
    image: postgres:16
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: app
    ports:
      - "5432:5432"
  api:
    build: .
    environment:
      DATABASE_URL: postgres://postgres:${POSTGRES_PASSWORD}@db:5432/app
      REDIS_URL: redis://cache:6379/0
      API_KEY: ${API_KEY}
    depends_on: [db, cache]
  cache:
    image: redis:7"""
JSON_PLACEHOLDERS = """{
  "database": {
    "host": "localhost",
    "user": "app",
    "password": "${DB_PASSWORD}",
    "port": 5432
  },
  "api": {"key": "<your-api-key>", "token": "********"},
  "smtp": {"password": "", "user": "noreply@example.com"}
}"""
HOWTO = ("How do I call the API with basic auth? The docs say `curl -u user:pass https://api.example.com/v1/items` "
         "but I get a 401, and with -H 'Authorization: Basic <base64>' too.")
SNIPPETS = [VITE, DJANGO, ENV_EXAMPLE, COMPOSE, JSON_PLACEHOLDERS, HOWTO]
ORDINARY_LINES = [
    # JavaScript and TypeScript
    "const password = req.body.password;", "const hash = await bcrypt.hash(password, 10)",
    "const token = jwt.sign({ id: user.id }, process.env.JWT_SECRET, { expiresIn: '1h' })",
    "headers: { Authorization: 'Bearer ' + token }", "axios.defaults.headers.common['Authorization'] = `Bearer ${token}`",
    "localStorage.setItem('token', data.token)", "const API_KEY = process.env.API_KEY || ''",
    "export const STRIPE_KEY = process.env.STRIPE_PUBLISHABLE_KEY!", '<input type="password" placeholder="Contraseña" />',
    "if (password !== confirmPassword) setError('Passwords do not match')", "const { email, password } = await req.json()",
    "res.cookie('token', token, { httpOnly: true, secure: true })", "const API_KEY = import.meta.env.VITE_API_KEY",
    # Python
    "password = getpass.getpass()", "user.set_password(form.cleaned_data['password'])",
    'SECRET_KEY = os.environ["SECRET_KEY"]', 'API_KEY = os.getenv("API_KEY")', "SECRET_KEY = None",
    "STRIPE_SECRET_KEY = None", "SECRET_KEY = config('SECRET_KEY')", "SECRET_KEY = env('SECRET_KEY')",
    'token = request.headers.get("Authorization", "").removeprefix("Bearer ")', "MAX_TOKEN=100",
    "hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())", "class LoginForm(forms.Form): password = forms.CharField()",
    # shell and .env
    "SECRET_KEY=$(openssl rand -hex 32)", "export GITHUB_TOKEN=$(cat ~/.token)", "SSH_KEY=~/.ssh/id_rsa",
    "OPENAI_API_KEY=your-key-here", "API_KEY=YOUR_API_KEY", "SECRET_KEY=changeme", "API_KEY=xxxxxxxx",
    "API_KEY=your_api_key_here", "export DATABASE_URL=postgres://localhost/app", "psql -h localhost -U postgres -W",
    "docker login -u myuser --password-stdin < token.txt", "git push -u origin feature/login",
    'ssh-keygen -t ed25519 -C "you@example.com"', 'curl -H "Authorization: Bearer $TOKEN" https://api.example.com/me',
    'curl -u "$USER:$PASS" https://api.example.com', "mysql -u root -p", "export API_KEY=$OTHER",
    # JSON and YAML
    '{"password": "${DB_PASS}"}', '{"password": "********"}', '{"password": "<your-password>"}',
    '"token": "${GITHUB_TOKEN}",', "password: ${DB_PASSWORD}", "  POSTGRES_PASSWORD: example",
    # SQL
    "CREATE TABLE users (id serial primary key, email text unique, password_hash text not null);",
    "SELECT id, email FROM users WHERE email = $1 AND deleted_at IS NULL;",
    # prose, in both languages
    "¿Cómo guardo la contraseña con bcrypt en Node?", "the login form says the password is required",
    "El campo contraseña es obligatorio", "Where should I put the API key in a Vite app?",
    "the Authorization: header is required", "use postgres://user:password@localhost/app in your .env",
    "the token expires after an hour and the refresh token after a week",
]
# Rows of a fixed-shape kind: main lets them pass, this one holds them back with the kind named.
ORDINARY_HELD = [
    ("DATABASE_URL=postgres" + "://app:" + "s3cret" + "Pass@db:5432/app", "address with a password"),
    ("curl -u admin:" + "Adm1n" + "2024 https://api.example.com", "password in curl -u"),
    ("Authorization: Bearer " + "abc123" + "def456ghi789", "Authorization header"),
    ("CONTRASEÑA: " + "Hunter" + "2024!", "password"),
]


def ordinary_rows():
    rows, seen = [], set()
    for t in SNIPPETS + [line for snip in SNIPPETS for line in snip.split("\n")] + ORDINARY_LINES:
        if t.strip() and t not in seen:
            seen.add(t)
            rows.append((t, None))
    return rows + ORDINARY_HELD


ORDINARY = ordinary_rows()


def ordinary_code_and_examples_pass_as_on_main(ctx):
    """At least 100 lines of ordinary code and examples (a Vite snippet, a Django settings file, a pasted .env.example,
    a docker-compose file, JSON with placeholders, a how-to with curl -u user:pass), each whole and line by line: main
    lets every one pass, and so does this one, but for the rows of a fixed shape, each held back with its kind. The
    whole snippets go through the hook too."""
    texts = [t for t, _ in ORDINARY]
    before = check_many(ctx, texts, MAIN_CHECK_PROMPT)
    after = check_many(ctx, texts)
    wrong = []
    for (t, kind), (b, _), (a, line) in zip(ORDINARY, before, after):
        if b != 0:
            wrong.append("main holds back %r" % agree.shown(t))
        elif kind is None and a != 0:
            wrong.append("held back now (%s): %r" % (kind_of(line), agree.shown(t)))
        elif kind is not None and (a != 2 or kind_of(line) != kind):
            wrong.append("%r: rc %d %s, want %s" % (agree.shown(t), a, kind_of(line), kind))
    # The docker-compose file too (round 3): main holds `POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}\n` back through the hook
    # only, reading \n and the next line as part of the value; the text is now judged as typed.
    for snip in SNIPPETS:
        out = hook(ctx, snip)
        if out.returncode != 0:
            wrong.append("the hook held back %r: %s" % (snip[:40], out.stderr[:160]))
    expect(len(ORDINARY) - len(ORDINARY_HELD) >= 100 and not wrong, "; ".join(wrong[:40]) or "%d rows" % len(ORDINARY))
    return "%d rows (%d snippets whole and by line) pass as on main; %d of a fixed shape held back, each named" % (
        len(ORDINARY) - len(ORDINARY_HELD), len(SNIPPETS), len(ORDINARY_HELD))


def a_value_across_two_pieces_is_read(ctx):
    """The text is read in pieces of 4 KB, a place in a window of three: a key word, a value, a header or the quote of a
    default that crosses from one piece to the next is read whole. Without the window the value is cut where its piece
    ends (it passes), or the search for the next place stops moving (it hangs: a time limit makes that a failure)."""
    targets = [("password: hunter2!x", "password"), ("Authorization: Bearer " + mixed(30, 356), "Authorization header"),
               ("curl -u admin:hunter2 x", "password in curl -u"),
               ('password: process.env.DB_PASSWORD || "hunter2!"', "password")]
    plain = "the build passed and the parser keeps the last line of the file " * 400
    passing = "password: process.env.DB_PASSWORD ok\n" * 200
    texts, kinds = [], []
    for target, kind in targets:
        for cut in range(1, len(target)):   # every place, in two pieces
            texts.append(plain[:4096 - cut - 1] + "\n" + target + "\n" + plain[:10])
            kinds.append(kind)
        for cut in sorted(set((1, 3, len(target) // 2, len(target) - 3, len(target) - 1))):
            for fill in (plain, passing):   # after matches that pass, and more than three pieces after it
                texts.append(fill[:4096 - cut - 1] + "\n" + target + "\n" + plain[:16000])
                kinds.append(kind)
    started = time.monotonic()
    got = check_many(ctx, texts, timeout=180)
    took = time.monotonic() - started
    wrong = ["%s cut at %d: rc %d %s" % (k, len(t.split("\n")[0]), rc, kind_of(line))
             for t, k, (rc, line) in zip(texts, kinds, got) if rc != 2 or kind_of(line) != k]
    expect(not wrong, "; ".join(wrong[:20]))
    return "%d texts, each crossing a piece's end at its key word, value or quote, held back with their kind (%.1f s)" % (
        len(texts), took)


# ---- the two entries answer alike (round 3) ----
# Review of round 2 (2026-12-04): through `guard prompt`, where the harness's JSON gives a newline as the two characters
# \n, `DB_PASSWORD=${DB_PASSWORD}` and a second line `DB_USER=app` was held back (the placeholder was read together with
# \n and the next line); check-prompt, given a real newline, let it pass, and the tests read only check-prompt. Every
# row of this file's tables goes through both entries, alone and in four forms of several lines, and gets one answer:
# the row's own, with the same kind.
REJECTED_ROUND_2 = [
    "DB_PASSWORD=${DB_PASSWORD}\nDB_USER=app", "DB_PASSWORD=<password>\nDB_USER=app", "DB_PASSWORD=********\nDB_USER=app",
    "DB_PASSWORD=$DB_PASSWORD\nDB_USER=app", "password: ${DB_PASS}\nuser: app", "MYSQL_PASSWORD: <password>\nMYSQL_USER: app",
    "password = os.getenv('X')\nuser = 'a'", "POSTGRES_PASSWORD=${POSTGRES_PASSWORD}\nPOSTGRES_USER=postgres",
    "services:\n  db:\n    environment:\n      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}\n      POSTGRES_USER: app",
    "stringData:\n  password: ${DB_PASSWORD}\n  username: app", "  password: $DB_PASS\n  user: app",
    "printf(\"password: %s\\n\", masked);"]


def forms(text):
    """TEXT alone, followed by an ordinary line, preceded by one, between two lines ended by CRLF, and tab-indented."""
    return [text, text + "\nuser = 'app'", "first line\n" + text, "first line\r\n" + text + "\r\nlast line",
            "\t" + text + "\n\tnext: 1"]


def entry_rows():
    """(text, kind): every row of the tables, the kind None when it passes."""
    rows = [(t, k) for _, t, k, _ in BLOCK] + [(t, None) for _, t in PASS] + [(t, k) for _, t, k in HELD]
    rows += [(t, None) for _, t in PASSES] + [(t, k) for t, k in ORDINARY] + [(t, None) for t in REJECTED_ROUND_2]
    return rows


def answers(ctx, texts, entry, fn=None, extra=None):
    """[(exit code, kind)] of the guard's own entry over each text, in one bash: `check` calls check_prompt with the
    text as typed (check-prompt); `hook` gives it the JSON the harness sends (a newline as \\n), read by the guard's
    json_field_var, as `guard prompt` does. FN replaces the function's source; EXTRA adds to the environment."""
    text = (ctx["pkg"] / ".uak/bin/guard").read_text(encoding="utf-8")
    parts = [(fn if fn is not None else function_source(ctx)).replace("  exit 2\n}", "  return 2\n}")]
    for name in ("json_field", "json_field_var"):
        m = re.search(r"^%s\(\) \{.*?\n.*?^\}\n" % name, text, re.M | re.S)
        expect(m, "%s is not in the guard" % name)
        parts.append(m.group(0))
    m = re.search(r"^P_ESC=.*\n", text, re.M)
    expect(m, "P_ESC is not in the guard")
    parts.append(m.group(0))
    ctx["runs"] = ctx.get("runs", 0) + 1
    n = ctx["runs"]
    (ctx["tmp"] / ("entry-%d.sh" % n)).write_text("".join(parts), encoding="utf-8", newline="\n")
    items = [json.dumps({"prompt": t}, ensure_ascii=False) if entry == "hook" else t for t in texts]
    (ctx["tmp"] / ("entry-in-%d" % n)).write_bytes(b"".join(t.encode("utf-8") + b"\0" for t in items))
    drive = ('set -u; LC_ALL=C; export LC_ALL; NL=$\'\\n\'; SHORT=1024; [ "${BASH_VERSINFO[0]}" -ge 4 ] || SHORT=0; '
             'SHORT=${UAK_TEST_SHORT:-$SHORT}; here=.; bash() { :; }; . "./$1"; '
             'while IFS= read -r -d "" t; do if [ "$3" = hook ]; then json_field_var prompt "$t"; t=$JF; fi; '
             'check_prompt "$t" 2> err.txt; rc=$?; line=; IFS= read -r line < err.txt || :; printf "%s\\t%s\\n" "$rc" "$line"; '
             'done < "$2"')
    e = env()
    e.update(extra or {})
    out = subprocess.run([ctx["bash"], "-c", drive, "drive", "entry-%d.sh" % n, "entry-in-%d" % n, entry], capture_output=True,
                         cwd=str(ctx["tmp"]), env=e, timeout=1800)
    rows = out.stdout.decode("utf-8", "replace").split("\n")[:-1]
    expect(len(rows) == len(texts), "the driver answered %d of %d texts: %s" % (len(rows), len(texts),
                                                                               out.stderr.decode("utf-8", "replace")[-400:]))
    return [(int(r.split("\t", 1)[0]), kind_of(r.split("\t", 1)[1])) for r in rows]


def both_entries_give_one_answer(ctx):
    """Each row of the tables, in its five forms, through check-prompt (real newlines) and through the hook (the
    harness's JSON): the same exit code and kind from both, and the row's own answer. Then the rows of the review of round
    2 through the guard itself, `guard prompt` and `guard check-prompt` (the driver above is that code, read from it)."""
    items = [(f, k) for t, k in entry_rows() for f in forms(t)]
    if os.name == "nt":
        # A program costs 20-50 ms on Git Bash: one in 19, each form in turn, and every text with a backslash (what the
        # two entries decode) in all its forms.
        items = [it for i, it in enumerate(items) if i % 19 == 0 or "\\" in it[0]]
    texts = [t for t, _ in items]
    typed, hooked = answers(ctx, texts, "check"), answers(ctx, texts, "hook")
    wrong = []
    for (text, kind), a, b in zip(items, typed, hooked):
        want = (2, kind) if kind else (0, None)
        if a != b or a != want:
            wrong.append("%r: check-prompt %s, hook %s, want %s" % (agree.shown(text), a, b, want))
    rejected = REJECTED_ROUND_2[:4 if os.name == "nt" else 8]
    for text in rejected:
        for how in (hook, check_file):
            out = how(ctx, text)
            if out.returncode != 0:
                wrong.append("guard %s %r held back: %s" % (how.__name__, text, out.stderr[:160]))
    expect(len(items) >= (2000 if os.name != "nt" else 100) and not wrong, "; ".join(wrong[:30]) or "%d texts" % len(items))
    return "%d texts (rows in five forms), one answer from both entries; %d rows of round 2 pass through the guard" % (
        len(items), len(rejected))


# The decoder alone: (typed, the bytes check_prompt judges). The rule: each backslash followed by n, r, t or / becomes a
# newline, a carriage return, a tab or a slash, read left to right; any other backslash stays. Typed by a person
# (check-prompt) or sent as the hook's JSON (a real newline as \n, a typed backslash as \\), the same bytes.
CONTROL = "".join(chr(int(o, 8)) for o in "001 002 003 004 005 006 016 017 020 021 022 023 024 025 026 027 030 031 032 034 035 036 037".split())
DECODED = [
    ("a\\nb", "a\nb"), ("a\\rb", "a\rb"), ("a\\tb", "a\tb"), ("a\\/b", "a/b"),
    ("a\\\\nb", "a\\\nb"),                 # an escaped backslash then n: a backslash and a newline
    ("a\\\\\\nb", "a\\\\\nb"),             # three backslashes then n: two backslashes and a newline
    ("a\\/b\\", "a/b\\"),                   # a lone trailing backslash stays
    ("a\\/b\\x\\u00f1", "a/b\\x\\u00f1"),   # \x and \u are not decoded
    ("a\\/b\nc", "a/b\nc"),                 # a real newline stays
    ("a\\/b\r\nc", "a/b\r\nc"),             # CRLF stays
    ("a\\/b\r\n\r\n", "a/b\r\n\r\n"),       # CRLF at the end stays
    ("a\\r\nb\\r\\nc", "a\r\nb\r\nc"),        # a typed \r before a real newline, and before a typed \n
    ("a\\/b\x01\r\nc", "a/b\x01\r\nc"),       # a control byte of the text stays what it is
    (CONTROL + "a\\/b\r\nc", CONTROL + "a/b\r\nc"),   # every byte awk could carry a CR as: the builtins decode it
    ("a\\/b\n\n", "a/b\n\n"),               # trailing newlines stay
    ("\\n\\n", "\n\n"), ("\\r\\n", "\r\n"), ("\\\\", "\\\\"), ("\\", "\\"),
    ("x\\\\/y\\\\\\/z", "x\\/y\\\\/z"),
    ("año\\tñ\\/\\nend", "año\tñ/\nend"),
    ("no escape here", "no escape here"),
]
# Rows whose answer depends on the decoding, through the guard itself on both entries. Undecoded, `${X}\n` and
# `${X}\r` are text glued to a placeholder, and `postgres:\/\/` is no address.
DECODED_ROWS = [
    ("password: ${X}\\n  next: 1", None), ("password: ${X}\\r\\nnext: 1", None), ("password: ${X}\\tnext", None),
    ('printf("password: %s\\n", masked);', None),
    ("postgres:\\/\\/app:" + "Zq7" + "vR!m41" + "@db\\/x", "address with a password"),
    ("password: " + "Zq7" + "vR!m41" + "\\n", "password"), ("password: ${X}\\x", "password"),
]


# Git for Windows' awk (GNU Awk 5.4.1) reads its input in text mode: a carriage return just before a newline is dropped
# (UAK-313, CI run 47393069322). This awk does the same on every system, for the text on its standard input, so the
# decoder's long path is shown to carry a CR through awk without Windows.
CR_DROPPING_AWK = "awk() { command awk '{ sub(/\\r$/, \"\"); print }' | command awk \"$@\"; }\n"


def a_typed_escape_is_decoded_alike(ctx):
    """Each row of DECODED through check_prompt's decoding, on both entries (the text as typed, and the hook's JSON
    read by json_field_var), on its short path (bash builtins) and its long path (awk, SHORT=0, as on bash 3.2), and on
    the long path again with an awk that drops a CR before a newline, as Git for Windows' does: the exact bytes the
    table says, on every system. Then the rows of DECODED_ROWS through `guard check-prompt` (from a
    file) and `guard prompt` on both paths: the answer the table says."""
    src = function_source(ctx)
    probe = src.replace("  dec=$t\n", "  dec=$t; printf '%s\\0' \"$dec\" >> \"$UAK_DEC_OUT\"; return 0\n", 1)
    expect(probe != src, "check_prompt has no `dec=$t` line to read the decoded text at")
    texts = [t for t, _ in DECODED]
    wrong, runs = [], 0
    for short, how in (("1024", ""), ("0", ""), ("0", CR_DROPPING_AWK)):
        for entry in ("check", "hook"):
            runs += 1
            out = ctx["tmp"] / ("dec-%d.bin" % runs)
            if out.exists():
                out.unlink()
            answers(ctx, texts, entry, how + probe, {"UAK_TEST_SHORT": short, "UAK_DEC_OUT": out.name})
            short_shown = short + (" (an awk that drops a CR before a newline)" if how else "")
            got = out.read_bytes().split(b"\0")[:-1] if out.exists() else []
            if len(got) != len(texts):
                wrong.append("%s SHORT=%s: %d decoded texts of %d" % (entry, short_shown, len(got), len(texts)))
                continue
            for (typed, want), g in zip(DECODED, got):
                if entry == "hook":   # JSON sends a control byte as \u00XX, which is not decoded
                    want = "".join(json.dumps(ch)[1:-1] if ch < " " and ch not in "\n\r\t" else ch for ch in want)
                if g != want.encode("utf-8"):
                    wrong.append("%s SHORT=%s %r: got %r, want %r" % (entry, short_shown, typed, g, want.encode("utf-8")))
    for short in ("1024", "0"):
        e = env()
        e["UAK_TEST_SHORT"] = short
        for text, kind in DECODED_ROWS:
            (ctx["tmp"] / "prompt.txt").write_text(text, encoding="utf-8", newline="\n")
            typed = subprocess.run([ctx["bash"], "-c", '"$1" check-prompt "$(cat prompt.txt)"', "guard", guard(ctx["pkg"])],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ctx["tmp"]),
                                   env=e, timeout=60)
            hooked = subprocess.run([ctx["bash"], guard(ctx["pkg"]), "prompt"], input=json.dumps({"prompt": text}, ensure_ascii=False),
                                    capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(ctx["tmp"]),
                                    env=e, timeout=60)
            want = (2, kind) if kind else (0, None)
            for name, r in (("check-prompt", typed), ("prompt", hooked)):
                got = (r.returncode, kind_of(r.stderr) if r.returncode == 2 else None)
                if got != want:
                    wrong.append("guard %s SHORT=%s %r: %s, want %s" % (name, short, text, got, want))
    expect(not wrong, "; ".join(wrong[:20]))
    return "%d typed texts decoded to the exact bytes on %d entry and path pairs; %d rows answer alike on both entries " \
           "and paths of the guard" % (len(DECODED), runs, len(DECODED_ROWS))


TESTS += [a_password_said_in_a_sentence_is_held_back, a_value_must_be_the_lookup, a_long_message_is_answered_quickly,
          a_match_costs_the_same_in_a_longer_message, an_address_with_a_password_is_held_back, a_bearer_line_is_held_back, a_token_of_another_service_is_held_back,
          ordinary_code_and_examples_pass_as_on_main, a_value_across_two_pieces_is_read, what_passed_still_passes, nothing_held_back_today_passes,
          a_line_of_a_hook_message_is_read, what_is_shown_is_clean, both_entries_give_one_answer,
          a_typed_escape_is_decoded_alike]


def review_table(ctx, wide):
    """The hand-in's table: each review row with main's answer and this one's, then the differential's counts and
    every input whose answer changed."""
    texts = [t for _, t in REVIEW]
    before = check_many(ctx, texts, MAIN_CHECK_PROMPT)
    after = check_many(ctx, texts)
    word = {0: "pass", 2: "block"}
    for (tag, t), (b, _), (a, line) in zip(REVIEW, before, after):
        print("%-17s main=%-5s now=%-5s %s%s" % (tag, word.get(b, b), word.get(a, a), agree.shown(t),
                                                 "" if a == 0 else "  [%s]" % kind_of(line)))
    print(nothing_held_back_today_passes(ctx, wide))
    items, before, after, lost, gained = differential(ctx, wide)
    for tag, t in gained:
        print("gained %-10s %s" % (tag, agree.shown(t)))
    for tag, t in lost:
        print("LOST   %-10s %s" % (tag, agree.shown(t)))


MAIN_CHECK_PROMPT = r'''check_prompt() {
  text=$1
  hit=
  local m= tok rest seg p v s r after sym='*[0-9!@#$%^&*_+?~-]*' sep pre n c
  # A key starts at a word boundary. sk-: a documented prefix (OpenAI proj/svcacct/admin/None, Anthropic ant,
  # OpenRouter or-v1, Langfuse lf; sk_live_/rk_test_: Stripe), `sk-` and 32 or more letters and digits, or a UUID.
  # Otherwise a body that mixes in digits counts only when a run of 16 or more letters and digits holds one: a random
  # key does, a name does not. Why: "task-assignment-notification-service" (audit, Oct 2026) and
  # "use sk-learn-<digits>-<letters> model" (2026-12-03) were blocked as keys.
  # Each grep runs only when its literal prefix is in the text (case is a builtin; most messages have none).
  case "$text" in *sk-*|*sk_*|*rk_*)
    m=$(grep -Eo '(^|[^A-Za-z0-9])((sk-(proj|ant|live|test|svcacct|admin|None|lf|or-v1)[-_]|[sr]k_(live|test)_)[A-Za-z0-9_-]{16,}|sk-([A-Za-z0-9]{32,}|([A-Za-z0-9]+-)?[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}))' <<< "$text")
    case "$text" in *sk-*) [ -n "$m" ] ||
      while IFS= read -r tok; do
        rest=${tok#*sk-}
        while [ -n "$rest" ]; do
          seg=${rest%%[-_]*}; rest=${rest#"$seg"}; rest=${rest#[-_]}
          case "$seg" in *[0-9]*) [ "${#seg}" -lt 16 ] || { m=$tok; break 2; };; esac
        done
      done <<< "$(grep -Eo '(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}' <<< "$text")";;
    esac
    m=${m%%"$NL"*}
    case "$m" in [sr]k[-_]*) ;; ?*) m=${m#?};; esac
    case "$m" in '') ;; [sr]k_*) hit='Stripe key';; *) hit='API key';; esac;;
  esac
  [ -n "$hit" ] || case "$text" in *gh[pousr]_*|*github_pat_*)
    m=$(grep -Eo 'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}' <<< "$text") && hit='GitHub token';;
  esac
  [ -n "$hit" ] || case "$text" in *AKIA*|*ASIA*) m=$(grep -Eo 'AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}' <<< "$text") && hit='AWS key';; esac
  [ -n "$hit" ] || case "$text" in *AIza*) m=$(grep -Eo 'AIza[0-9A-Za-z_-]{35}' <<< "$text") && hit='Google API key';; esac
  [ -n "$hit" ] || case "$text" in *xox*) m=$(grep -Eo 'xox[abprs]-[A-Za-z0-9-]{10,}' <<< "$text") && hit='Slack token';; esac
  [ -n "$hit" ] || case "$text" in *'PRIVATE KEY-----'*) m=$(grep -Eo -- '-----BEGIN [A-Z ]*PRIVATE KEY-----' <<< "$text") && hit='private key';; esac
  # A password is a whole word, then `:`, `=`, or the word is/es/of sudo…, then a value with a digit or a symbol:
  # "the password reset email is broken" is a bug report (audit: blocked, and so was "La contraseña es obligatoria").
  # The prefilter folds ASCII case as grep -i does in the C locale.
  # A value that is code or a placeholder is not a password (2026-12-03, a friend of the maintainer, again and again:
  # `password = os.getenv("DB_PASSWORD")`, `password: ********`): a lookup (getenv(, process.env., ENV[, os.environ),
  # ${NAME}, $NAME, <words>, a run of * or x, an identifier with no digit, a length rule (min-8-caracteres). It still
  # counts when it holds a comma or its line goes on with a quote: a default such as `|| "hunter2!"` is a password.
  [ -n "$hit" ] || case "$text" in *[Pp][Aa][Ss][Ss][Ww]*|*[Cc][Ll][Aa][Vv][Ee]*|*[Cc][Oo][Nn][Tt][Rr][Aa][Ss][Ee]*)
    while IFS= read -r p; do
      v=${p##*[[:space:]:=]}   # the value, as `sed 's/.*[[:space:]:=]//'` read it before
      case "$v" in $sym) ;; *) continue;; esac
      s=${v#[\"\'\`]}; s=${s%[;,]}; s=${s%[\"\'\`]}
      after=${text#*"$p"}; after=${after%%"$NL"*}; after=${after%%'\n'*}
      case "$v" in *,*) m=$p; hit='password'; break;; esac
      case "$after" in *[\"\'\`]*) m=$p; hit='password'; break;; esac
      case "$s" in *getenv\(*|*process.env.*|*ENV\[*|*os.environ*) continue;; esac
      r=$s
      case "$r" in '${'*'}') r=${r#??}; r=${r%?};; '$'*) r=${r#?};; '<'*'>') r=${r#?}; r=${r%?}; r=${r//-/_};; esac
      case "$r" in ''|[!A-Za-z_]*|*[!A-Za-z_.]*) ;; *) continue;; esac
      case "$s" in *[!*]*) ;; *) continue;; esac
      case "$s" in *[!xX]*) ;; *) continue;; esac
      grep -Eiq '^(min|max)(imo|imum|ima)?[-_]?[0-9]{1,3}[-_]?(caracteres|caracter|characters|character|chars|char|digitos|digits|letras|letters)$' <<< "$s" && continue
      m=$p; hit='password'; break
    done <<< "$(grep -Eio '(^|[^A-Za-z])(contrase(n|ñ|\\u00f1)a|password|passwd|clave)([[:space:]]+(de|of|for|del|para)[[:space:]]+[^[:space:]]+)?[[:space:]]*(:|=|[[:space:]](es|is|sudo|root|admin)[[:space:]:=]+)[[:space:]]*[^[:space:]]{6,}' <<< "$text")"
    case "$m" in [A-Za-z]*) ;; ?*) m=${m#?};; esac;;
  esac
  [ -z "$hit" ] && return 0
  m=${m%%"$NL"*}
  # Where it is: line and column of the match (a hook payload keeps its newlines as \n), and its first 4 characters.
  # A column counts characters: the UTF-8 continuation bytes are dropped first.
  case "$text" in *"$NL"*) sep=$NL;; *) sep='\n';; esac
  pre=${text%%"$m"*}; c=${pre##*"$sep"}
  if [ "$sep" = "$NL" ]; then n=$(printf '%s' "$pre" | wc -l); else n=$(printf '%s' "$pre" | grep -o '\\n' | wc -l); fi
  c=$(printf '%s' "$c" | tr -d '\200-\277')
  printf 'UAK_GUARD: your message looks like it contains a secret (%s, line %d, column %d, starts with "%s"); it was NOT sent to the agent.\n' \
    "$hit" "$((n + 1))" "$((${#c} + 1))" "${m:0:4}" >&2
  printf '%s\n' '- Put it in .env (git-ignored) from your editor; the agent only needs the variable name.' \
    '- If you already pasted it elsewhere, rotate it.' \
    '- Run sudo commands yourself; the agent never needs your password.' >&2
  # The black box gets the kind only: no character of the value, no place.
  bash "$here/bb" auto guard prompt "a message was held back as a secret: $hit" >/dev/null 2>&1 || true
  exit 2
}
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    parser.add_argument("--table", action="store_true", help="print each row and the guard's exit code")
    parser.add_argument("--review", action="store_true", help="print main's answer and this one's for each review row")
    parser.add_argument("--wide", action="store_true", help="with --review or --case: 10,000 inputs in the differential")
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
        if args.review:
            review_table(ctx, args.wide)
            return 0
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                ctx["wide"] = args.wide
                print("PASS %s (%s)" % (test.__name__, test(ctx)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("PROMPT_SECRET_TABLE_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
