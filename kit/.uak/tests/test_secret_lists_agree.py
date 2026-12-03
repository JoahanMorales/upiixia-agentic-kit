#!/usr/bin/env python3
"""UAK-252: three readers decide what a secret is, and on the kinds they share they give the same answer.
- `check_prompt` of the guard: a person's message (`guard check-prompt TEXT`).
- `secret_like` of lib/core.sh: what tx.sh writes to the claims branch (every clone reads it).
- `RULES` of secret-scan: the files of a commit, a merge or a directory.
Why (2026-12-03): the kit refused to publish its own plan because it quoted `sk-learn-` + ten digits + ten letters,
which `secret_like` called an API key and the other two did not; the readers disagreed on sk- keys, AWS session keys,
Stripe and Slack. And the `.env` rule of secret-scan refused example files with a compound name (`.env.test.example`).
Every key-shaped text here is built at run time from pieces: the kit's own scans refuse a whole key in a file.
`--table` prints each row with what each reader does (the before/after table of the hand-in; `--package COPY` runs
another copy of the kit)."""
import argparse
import os
import random
import re
import string
import subprocess
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

ALNUM = string.ascii_letters + string.digits


def mixed(n, seed):
    """n letters and digits with an upper-case letter, a digit and a lower-case letter (a random key body)."""
    rng = random.Random(seed)
    s = [rng.choice(ALNUM) for _ in range(n)]
    s[0], s[1], s[2] = "K", "7", "q"
    return "".join(s)


def letters(n, seed, alphabet=string.ascii_letters):
    rng = random.Random(seed)
    return "".join(rng.choice(alphabet) for _ in range(n))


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


def digits(n, seed):
    rng = random.Random(seed)
    return "".join(rng.choice(string.digits) for _ in range(n))


UUID = "-".join((hexs(8, 1), hexs(4, 2), hexs(4, 3), hexs(4, 4), hexs(12, 5)))
SK, BEGIN = "s" + "k-", "-----BEGIN "
LEARN = "use " + SK + "learn-" + "".join(str(i % 10) for i in range(1, 11)) + "-" + "abcdefghij" + " model"

# The kinds the three readers share: (kind, text, True = all three refuse it, False = all three let it through).
SHARED = [
    ("sk", "OPENAI_API_KEY=" + SK + "proj-" + mixed(48, 1) + "-" + mixed(40, 2) + "_" + mixed(60, 3), True),
    ("sk", SK + "proj-" + "-".join(mixed(12, 10 + i) for i in range(4)), True),
    ("sk", "legacy " + SK + mixed(48, 4), True),
    ("sk", "use " + SK + "svcacct-" + mixed(40, 5), True),
    ("sk", SK + "admin-" + mixed(40, 6), True),
    ("sk", SK + "None-" + mixed(40, 7), True),
    ("sk", "OPENROUTER=" + SK + "or-v1-" + hexs(64, 8), True),
    ("sk", "langfuse " + SK + "lf-" + UUID, True),
    ("sk", "deepseek " + SK + hexs(32, 9), True),
    ("sk", "old key " + SK + mixed(24, 20), True),
    ("sk", "ANTHROPIC_API_KEY=" + SK + "ant-api03-" + mixed(93, 21) + "AA", True),
    ("sk", SK + "ant-api03-" + "_".join(mixed(10, 30 + i) for i in range(6)), True),
    ("sk", SK + "ant-admin01-" + mixed(80, 22), True),
    ("sk", "a key with no digit " + SK + "proj-" + letters(40, 23), True),
    ("stripe", "STRIPE_SECRET_KEY=" + "s" + "k_live_51" + mixed(96, 24), True),
    ("stripe", "s" + "k_test_" + mixed(24, 25), True),
    ("stripe", "restricted " + "r" + "k_live_" + mixed(24, 26), True),
    ("stripe", "no digit " + "s" + "k_live_" + letters(24, 27), True),
    ("github", "token gh" + "p_" + mixed(36, 40), True),
    ("github", "gh" + "o_" + mixed(36, 41), True),
    ("github", "gh" + "u_" + mixed(36, 42), True),
    ("github", "GITHUB_TOKEN=gh" + "s_" + mixed(36, 43), True),
    ("github", "gh" + "r_" + mixed(36, 44), True),
    ("github", "github" + "_pat_" + mixed(22, 45) + "_" + mixed(59, 46), True),
    ("github", "placeholder gh" + "p_" + "x" * 36, True),
    ("aws", "AK" + "IA" + upper(16, 50), True),
    ("aws", "session AS" + "IA" + upper(16, 51), True),
    ("aws", "AK" + "IA" + letters(16, 52, string.ascii_uppercase), True),
    ("google", "maps AI" + "za" + mixed(35, 53), True),
    ("google", "AI" + "za" + letters(35, 54), True),
    ("slack", "slack xo" + "xb-" + digits(12, 60) + "-" + digits(13, 61) + "-" + mixed(24, 62), True),
    ("slack", "xo" + "xp-" + digits(12, 63) + "-" + digits(12, 64) + "-" + digits(13, 65) + "-" + hexs(32, 66), True),
    ("slack", "xo" + "xa-2-" + digits(12, 67) + "-" + mixed(30, 68), True),
    ("private", BEGIN + "RSA PRIVATE KEY-----\n" + mixed(64, 70), True),
    ("private", BEGIN + "PRIVATE KEY-----\n" + mixed(64, 71), True),
    ("private", BEGIN + "EC PRIVATE KEY-----", True),
    ("private", BEGIN + "ENCRYPTED PRIVATE KEY-----", True),
    ("private", "pasted:\n" + BEGIN + "OPENSSH PRIVATE KEY-----\n" + mixed(70, 72), True),
    # Near misses: names, hashes, ids, public keys, publishable keys and short prefixes are not secrets.
    ("near", LEARN, False),
    ("near", "rename " + SK + "task-assignment-notification-service", False),
    ("near", "Build the task-assignment-notification-service next", False),
    ("near", "commit " + hexs(40, 81) + " fixed it", False),
    ("near", "task id " + UUID, False),
    ("near", "open PR 67 and review task 31", False),
    ("near", "short gh" + "p_" + mixed(24, 82), False),
    ("near", "AK" + "IA" + upper(12, 83), False),
    ("near", "publishable " + "p" + "k_live_" + mixed(24, 84), False),
    ("near", BEGIN + "PUBLIC KEY-----\n" + mixed(64, 85), False),
    ("near", BEGIN + "CERTIFICATE-----\n" + mixed(64, 86), False),
]

# Where the guard (check_prompt, not this task's code) differs from the other two: the guard's answer is printed, not
# asserted; secret_like and secret-scan give the answer here. A follow-up on check_prompt closes each one.
GUARD_DIFFERS = [
    ("slack placeholder (guard refuses it)", "SLACK_BOT_TOKEN=xo" + "xb-your-bot-token-here", False),
    ("stripe placeholder (guard refuses it)", "STRIPE_SECRET_KEY=" + "s" + "k_test_your_stripe_secret_key", False),
    ("PGP private key (guard lets it through)", BEGIN + "PGP PRIVATE KEY BLOCK-----", True),
    ("sk- and 20 to 31 letters, no digit (guard lets it through)", "the " + SK + letters(24, 80, string.ascii_lowercase) + " fixture",
     True),
    ("sk- base64url in short runs (guard lets it through)",
     "LITELLM_KEY=" + SK + "_".join((mixed(7, 90), mixed(7, 91), mixed(6, 92))), True),
]

# The kinds only one reader has: they stay its own (the owner must refuse them; the others are printed).
OWN = [
    ("secret_like", "npm token npm" + "_" + mixed(36, 100)),
    ("secret_like", "hf" + "_" + mixed(34, 101)),
    ("secret_like", "jwt " + "ey" + "J" + mixed(20, 102) + ".ey" + "J" + mixed(30, 103) + "." + mixed(43, 104)),
    ("secret_like", "DATABASE_URL=postgres" + "://app:" + "p4ss" + mixed(12, 105) + "@db.example.com/app"),
    ("secret-scan", "AWS_SECRET_ACCESS_KEY=" + mixed(40, 106)),
    ("guard", "password: hunter2!"),
]

READERS = ("guard", "secret_like", "secret-scan")


def env():
    e = os.environ.copy()
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        e.pop(k, None)
    e.update({"UAK_BLACKBOX": "", "UAK_HARNESS": "test", "GIT_CONFIG_NOSYSTEM": "1", "UAK_REMOTE": "no-such-remote",
              "LC_ALL": "C"})  # uak runs secret_like under LC_ALL=C
    return e


def run(ctx, args, cwd, stdin=None):
    return subprocess.run([ctx["bash"]] + args, input=stdin, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(cwd), env=env(), timeout=120)


def guard_refuses(ctx, text):
    out = run(ctx, [str(ctx["pkg"] / ".uak/bin/guard"), "check-prompt", text], ctx["tmp"])
    expect(out.returncode in (0, 2), "guard check-prompt: rc %d %s" % (out.returncode, out.stderr[:200]))
    return out.returncode == 2


def secret_like_source(ctx):
    """The function as core.sh defines it, alone (core.sh sources the rest of the engine)."""
    text = (ctx["pkg"] / ".uak/bin/lib/core.sh").read_text(encoding="utf-8")
    m = re.search(r"^secret_like\(\) \{\n.*?^\}\n", text, re.M | re.S)
    expect(m, "secret_like is not in core.sh")
    return m.group(0)


def secret_like_refuses(ctx, text):
    out = run(ctx, ["-c", secret_like_source(ctx) + "secret_like"], ctx["tmp"], stdin=text + "\n")
    return out.returncode == 0 and out.stdout != ""


def scan_dir(ctx, files, name):
    """secret-scan --directory over FILES ({relative path: text}); returns {path: [rules]} of its findings."""
    root = ctx["tmp"] / name
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text + "\n", encoding="utf-8", newline="\n")
    out = run(ctx, [str(ctx["pkg"] / ".uak/bin/secret-scan"), "--directory", str(root), "--decisions",
                    str(ctx["tmp"] / "no-decisions")], ctx["tmp"])
    found = {}
    for line in out.stderr.splitlines():
        m = re.match(r"^SECRET_FOUND: (.+):[0-9]+ (SEC_[A-Z_]+)$", line)
        if m:
            found.setdefault(m.group(1), []).append(m.group(2))
    expect(out.returncode in (0, 1), "secret-scan: rc %d %s" % (out.returncode, out.stderr[-400:]))
    return found


def verdicts(ctx, rows):
    """[(text, {reader: refused})] for every text, secret-scan in one run over one file per text."""
    texts = [r[1] for r in rows]
    ctx["runs"] = ctx.get("runs", 0) + 1
    found = scan_dir(ctx, {"row-%03d.txt" % i: t for i, t in enumerate(texts)}, "rows-%d" % ctx["runs"])
    return [(t, {"guard": guard_refuses(ctx, t), "secret_like": secret_like_refuses(ctx, t),
                 "secret-scan": "row-%03d.txt" % i in found, "rules": sorted(set(found.get("row-%03d.txt" % i, [])))})
            for i, t in enumerate(texts)]


# The rule secret-scan names for each shared kind: a recorded exception names it, so a key is reported under one rule.
SCAN_RULE = {"stripe": "SEC_STRIPE", "github": "SEC_GITHUB", "aws": "SEC_CLOUD_ACCESS", "google": "SEC_CLOUD_ACCESS",
             "slack": "SEC_SLACK", "private": "SEC_PRIVATE_KEY"}


def shown(text):
    s = text.replace("\n", "\\n")
    return s if len(s) <= 60 else s[:56] + "…"


def the_three_readers_agree_on_shared_kinds(ctx):
    wrong = []
    for (kind, _, want), (text, got) in zip(SHARED, verdicts(ctx, SHARED)):
        bad = [r for r in READERS if got[r] != want]
        rule = SCAN_RULE.get(kind) or ("SEC_ANTHROPIC" if SK + "ant" in text else "SEC_OPENAI")
        if want and got["rules"] != [rule]:
            wrong.append("%s %r: secret-scan names %r, want [%r]" % (kind, shown(text), got["rules"], rule))
        if bad:
            wrong.append("%s %r: want %s, %s" % (kind, shown(text), "refused" if want else "passed",
                                                 ", ".join("%s %s" % (r, "refused" if got[r] else "passed") for r in READERS)))
    for (label, _, want), (text, got) in zip(GUARD_DIFFERS, verdicts(ctx, GUARD_DIFFERS)):
        if got["secret_like"] != want or got["secret-scan"] != want:
            wrong.append("%s: secret_like %s, secret-scan %s" % (label, got["secret_like"], got["secret-scan"]))
    for (owner, _), (text, got) in zip(OWN, verdicts(ctx, OWN)):
        if not got[owner]:
            wrong.append("own kind of %s let through: %r" % (owner, shown(text)))
    refused = sum(1 for r in SHARED if r[2])
    expect(refused >= 30 and len(SHARED) - refused >= 10, "the table needs 30 keys and 10 near misses")
    expect(not wrong, "; ".join(wrong))
    return "%d shared rows agree in 3 readers (%d refused, %d passed), %d guard differences, %d own kinds" % (
        len(SHARED), refused, len(SHARED) - refused, len(GUARD_DIFFERS), len(OWN))


EXAMPLES = [".env.example", ".env.sample", ".env.template", ".env.dist", ".env.test.example", ".env.local.sample",
            ".env.production.template", ".env.staging.dist", "web/.env.development.local.example"]
REAL_ENV = [".env", ".env.local", ".env.test", ".env.production", ".env.example.bak", ".env.sample.old",
            "web/.env.local", ".env.local.example.local"]


def env_files_scan(ctx, names, label):
    """Each name through the name rule of secret-scan, from a directory and from the tracked files of a repository."""
    files = {n: "VARIABLE=" for n in names}
    by_dir = scan_dir(ctx, files, "env-" + label)
    repo = ctx["tmp"] / ("env-" + label)
    subprocess.run([ctx["git"], "-C", str(repo), "init", "-q"], check=True, capture_output=True, env=env())
    subprocess.run([ctx["git"], "-C", str(repo), "add", "-f", "--", *names], check=True, capture_output=True, env=env())
    out = run(ctx, [str(ctx["pkg"] / ".uak/bin/secret-scan"), "--tracked", "--decisions", str(ctx["tmp"] / "no-decisions")], repo)
    by_index = {}
    for line in out.stderr.splitlines():
        m = re.match(r"^SECRET_FOUND: (.+):[0-9]+ (SEC_[A-Z_]+)$", line)
        if m:
            by_index.setdefault(m.group(1), []).append(m.group(2))
    return by_dir, by_index


def a_compound_example_env_is_not_a_secret(ctx):
    by_dir, by_index = env_files_scan(ctx, EXAMPLES, "examples")
    expect(not by_dir and not by_index, "example files refused: directory %r, tracked %r" % (by_dir, by_index))
    return "%d example names pass (directory and tracked)" % len(EXAMPLES)


def a_real_env_file_is_still_refused(ctx):
    by_dir, by_index = env_files_scan(ctx, REAL_ENV, "real")
    for found, how in ((by_dir, "directory"), (by_index, "tracked")):
        missing = [n for n in REAL_ENV if "SEC_ENV" not in found.get(n, [])]
        expect(not missing, "%s scan let through %r" % (how, missing))
    return "%d .env names refused (directory and tracked)" % len(REAL_ENV)


def a_learn_word_reaches_claims(ctx):
    r = Runner(ctx["pkg"], ctx["tmp"] / "claims", ctx["bash"], ctx["git"])
    f = r.fixture("learn-word", count=1)
    f.claim(0, "HACK-001")
    note = "plan quotes " + LEARN + " as an example"
    ok = f.hack(0, "msg", "all", "--kind", "info", note, now=1000010, allowed=None)
    expect(ok.returncode == 0, "the sk-learn example was refused: " + ok.stdout + ok.stderr)
    expect(note in f.show("inbox/log.md"), "the message is on claims")
    key = "AS" + "IA" + upper(16, 110)
    bad = f.hack(0, "msg", "all", "--kind", "info", "session key " + key, now=1000011, allowed=None)
    expect(bad.returncode == 3 and "looks like a secret (an AWS key)" in bad.stderr, bad.stdout + bad.stderr)
    expect(key not in f.show("inbox/log.md"), "the key is not on claims")
    return "the example reaches claims; an AWS session key does not"


TESTS = [the_three_readers_agree_on_shared_kinds, a_compound_example_env_is_not_a_secret, a_real_env_file_is_still_refused,
         a_learn_word_reaches_claims]


def table(ctx):
    def word(b):
        return "block" if b else "pass"
    print("%-8s %-6s %-6s %-6s %-6s %s" % ("kind", "want", "guard", "claims", "files", "text"))
    for (kind, _, want), (text, got) in zip(SHARED, verdicts(ctx, SHARED)):
        print("%-8s %-6s %-6s %-6s %-6s %s" % (kind, word(want), word(got["guard"]), word(got["secret_like"]),
                                               word(got["secret-scan"]), shown(text)))
    for (label, _, want), (text, got) in zip(GUARD_DIFFERS, verdicts(ctx, GUARD_DIFFERS)):
        print("%-8s %-6s %-6s %-6s %-6s %s [%s]" % ("differs", word(want), word(got["guard"]), word(got["secret_like"]),
                                                    word(got["secret-scan"]), shown(text), label))
    for (owner, _), (text, got) in zip(OWN, verdicts(ctx, OWN)):
        print("%-8s %-6s %-6s %-6s %-6s %s [own: %s]" % ("own", "block", word(got["guard"]), word(got["secret_like"]),
                                                         word(got["secret-scan"]), shown(text), owner))
    for names, label in ((EXAMPLES, "examples"), (REAL_ENV, "real")):
        by_dir, by_index = env_files_scan(ctx, names, "table-" + label)
        for n in names:
            print("%-8s %-6s %-6s %-6s %-6s %s" % ("env", "pass" if label == "examples" else "block", "-", "-",
                                                   word("SEC_ENV" in by_dir.get(n, []) + by_index.get(n, [])), n))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--table", action="store_true", help="print what each reader does with each row")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-secret-lists-") as tmp:
        ctx = {"pkg": args.package.resolve(), "tmp": Path(tmp), "bash": resolve_binary("bash"), "git": resolve_binary("git")}
        if args.table:
            table(ctx)
            return 0
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(ctx)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
    print("SECRET_LISTS_AGREE_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
