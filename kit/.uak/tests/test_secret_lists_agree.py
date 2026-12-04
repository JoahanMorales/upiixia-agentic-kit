#!/usr/bin/env python3
"""UAK-252: three readers decide what a secret is, and on the kinds they share they give the same answer.
- `check_prompt` of the guard: a person's message (`guard check-prompt TEXT`).
- `secret_like` of lib/core.sh: what tx.sh writes to the claims branch (every clone reads it).
- `RULES` of secret-scan: the files of a commit, a merge or a directory.
Why (2026-12-03): the kit refused to publish its own plan because it quoted `sk-learn-` + ten digits + ten letters,
which `secret_like` called an API key and the other two did not; the readers disagreed on sk- keys, AWS session keys,
Stripe and Slack. And the `.env` rule of secret-scan refused example files with a compound name (`.env.test.example`).
A first version let a key glued to a letter or a digit before it (`Bearer%20`, a JSON `\\n`, `line12`) through secret-scan,
which refused it before (review of UAK-252): `nothing_main_refused_passes` runs main's two readers of 2026-12-03, kept
as data, over every row and every real key shape in 25 placements; refusing wins over agreeing. A second version let a
real Slack token followed by `-prod` through, because a "placeholder" rule read the text after the token (second review
of UAK-252): every key shape is also read with ordinary text glued after it, before it, and joined to another key, and
the texts main refused that pass now must be exactly INTENDED_PASSES.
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
    # A part of 16 letters and digits that holds a digit is the shape of a hex key, even inside a path: refused.
    ("sk", "node_modules/" + SK + "learn-extras-1234567890abcdef", True),
    # Glued to a mark before it, as in JSON, a URL or a shell line: refused by all three.
    ("sk", '{"key":"' + SK + "proj-" + mixed(48, 120) + '"}', True),
    ("sk", "curl -H Authorization=" + SK + mixed(48, 121), True),
    ("sk", "(" + SK + "ant-api03-" + mixed(93, 122) + "AA)", True),
    ("stripe", "STRIPE_SECRET_KEY=" + "s" + "k_live_51" + mixed(96, 24), True),
    ("stripe", "s" + "k_test_" + mixed(24, 25), True),
    ("stripe", "restricted " + "r" + "k_live_" + mixed(24, 26), True),
    ("stripe", "no digit " + "s" + "k_live_" + letters(24, 27), True),
    # One character repeated is a key (the kit's own tests use such keys); only x's is a placeholder.
    ("stripe", "s" + "k_test_" + "0" * 24, True),
    ("sk", "synthetic=" + SK + "ant-" + "Z" * 35, True),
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
    # ASIA + 16 capitals and digits is exactly a temporary AWS key id, even when it reads as words: it stays refused.
    ("aws", "region AS" + "IA" + "PACIFICREGION123", True),
    ("google", "maps AI" + "za" + mixed(35, 53), True),
    ("google", "AI" + "za" + letters(35, 54), True),
    ("slack", "slack xo" + "xb-" + digits(12, 60) + "-" + digits(13, 61) + "-" + mixed(24, 62), True),
    ("slack", "xo" + "xp-" + digits(12, 63) + "-" + digits(12, 64) + "-" + digits(13, 65) + "-" + hexs(32, 66), True),
    ("slack", "xo" + "xa-2-" + digits(12, 67) + "-" + mixed(30, 68), True),
    # A known false alarm: a documentation placeholder of Slack's shape is refused, as main's secret_like refused it.
    # Telling it from a real token followed by a word (`-prod`) is not safe (second review of UAK-252).
    ("slack", "SLACK_BOT_TOKEN=xo" + "xb-1234-your-token", True),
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
    ("near", "short gh" + "p_" + mixed(12, 82), False),
    ("near", "rename " + SK + "Learn-Model-Assignment-V2-2024-Final-Release", False),
    ("near", "a " + SK + "Learn" + "-v2-api03-" + "Final-Release" + "-2024-12-03 tag", False),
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
    ("sk- base64url in lower case (guard lets it through)",
     "key " + SK + "_".join(("k7" + letters(6, 93, string.ascii_lowercase + string.digits) + "q",
                            "a" + digits(2, 94) + letters(5, 95, string.ascii_lowercase), letters(6, 96, string.ascii_lowercase) + "9")),
     True),
    ("sk- and a UUID without its last part (guard lets it through)", "key " + SK + "-".join(UUID.split("-")[:4]), True),
    ("sk- and groups of digits, no word (guard lets it through)", "key " + SK + digits(10, 97) + "-" + digits(10, 98), True),
    # A key glued to a letter or a digit before it: percent-encoded, after a JSON or log escape, after glued digits.
    # The guard reads sk- at a word boundary; the other two never did for these prefixes (main, 2026-12-03).
    ("sk- key after Bearer%20 (guard lets it through)", "GET /v1?h=Bearer%20" + SK + "proj-" + mixed(48, 123), True),
    ("sk- key after api_key%3D (guard lets it through)", "/v1?api_key%3D" + SK + mixed(48, 124), True),
    ("sk- key after a JSON \\n (guard lets it through)", '{"log":"key:\\n' + SK + "ant-api03-" + mixed(93, 125) + 'AA"}', True),
    ("sk- key after a log \\t (guard lets it through)", "key\\t" + SK + "svcacct-" + mixed(40, 126), True),
    ("sk- key after glued digits (guard lets it through)", "line12" + SK + mixed(48, 127), True),
    ("sk- key after \\x20 (guard lets it through)", "\\x20" + SK + "a3" + hexs(30, 128), True),
    ("GitHub token of 20 to 29 characters (guard lets it through)", "short gh" + "p_" + mixed(24, 129), True),
    ("fine-grained GitHub token of 20 to 29 characters (guard lets it through)", "github" + "_pat_" + mixed(25, 130), True),
    # Placeholders: a body of only x's.
    ("Stripe placeholder of x's (guard refuses it)", "STRIPE_SECRET_KEY=" + "s" + "k_live_" + "x" * 20, False),
    ("sk-proj- placeholder of x's (guard refuses it)", "OPENAI_API_KEY=" + SK + "proj-" + "x" * 40, False),
    # Over 256 characters after sk- is a key: no name is that long, and the readers' loops stay short.
    ("sk- and over 256 characters of words (guard lets it through)", "x " + SK + "word-" * 52 + "1", True),
]

# The kinds only one reader has: they stay its own (the owner must refuse them; the others are printed).
OWN = [
    ("secret_like", "npm token npm" + "_" + mixed(36, 100)),
    ("secret_like", "hf" + "_" + mixed(34, 101)),
    ("secret_like", "jwt " + "ey" + "J" + mixed(20, 102) + ".ey" + "J" + mixed(30, 103) + "." + mixed(43, 104)),
    ("secret_like", "DATABASE_URL=postgres" + "://app:" + "p4ss" + mixed(12, 105) + "@db.example.com/app"),
    ("secret-scan", "AWS_SECRET_ACCESS_KEY=" + mixed(40, 106)),
    # An sk- name glued before a cloud secret: secret_like lets the name through and never read this kind (main's
    # secret_like refused the text only for the name's digit); the owner refuses it.
    ("secret-scan", SK + "Learn-V2-aws_secret_access_key=" + letters(40, 107, string.ascii_lowercase + string.digits)),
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
    """The text goes through a file, not the command line: on Windows the command line of a Git Bash program is globbed
    and its quotes and braces rewritten (CI, windows (2), 2026-12-03: a row with quotes reached the guard changed)."""
    (ctx["tmp"] / "prompt.txt").write_text(text, encoding="utf-8", newline="\n")
    out = run(ctx, ["-c", '"$1" check-prompt "$(cat prompt.txt)"', "guard", str(ctx["pkg"] / ".uak/bin/guard")], ctx["tmp"])
    expect(out.returncode in (0, 2), "guard check-prompt: rc %d %s" % (out.returncode, out.stderr[:200]))
    return out.returncode == 2


def secret_like_source(ctx):
    """The function as core.sh defines it, alone (core.sh sources the rest of the engine)."""
    text = (ctx["pkg"] / ".uak/bin/lib/core.sh").read_text(encoding="utf-8")
    m = re.search(r"^secret_like\(\) \{\n.*?^\}\n", text, re.M | re.S)
    expect(m, "secret_like is not in core.sh")
    return m.group(0)


def secret_like_many(ctx, texts):
    """[refused] for each text, in one bash process (one per text costs seconds on Windows); a text read before is not
    read again."""
    cache = ctx.setdefault("claims", {})
    todo = list(dict.fromkeys(t for t in texts if t not in cache))
    if todo:
        cache.update(zip(todo, secret_like_batch(ctx, todo)))
    return [cache[t] for t in texts]


def secret_like_batch(ctx, texts):
    ctx["runs"] = ctx.get("runs", 0) + 1
    data, fn = "texts-%d" % ctx["runs"], "secret-like-%d.sh" % ctx["runs"]
    (ctx["tmp"] / data).write_bytes(b"".join(t.encode("utf-8") + b"\0" for t in texts))
    (ctx["tmp"] / fn).write_text(secret_like_source(ctx), encoding="utf-8", newline="\n")
    drive = ('. "./$1"; while IFS= read -r -d "" t; do k=$(secret_like <<< "$t") && [ -n "$k" ] && printf 1 || printf 0; '
             'done < "$2"')
    out = run(ctx, ["-c", drive, "drive", fn, data], ctx["tmp"])
    expect(len(out.stdout) == len(texts) and set(out.stdout) <= {"0", "1"}, "secret_like batch: %r %s" % (
        out.stdout[:80], out.stderr[:300]))
    return [c == "1" for c in out.stdout]


def findings(out):
    found = {}
    for line in out.stderr.splitlines():
        m = re.match(r"^SECRET_FOUND: (.+):[0-9]+ (SEC_[A-Z_]+)$", line)
        if m:
            found.setdefault(m.group(1), []).append(m.group(2))
    expect(out.returncode in (0, 1), "secret-scan: rc %d %s" % (out.returncode, out.stderr[-400:]))
    return {k: sorted(set(v)) for k, v in found.items()}


def scan_dir(ctx, files, name):
    """secret-scan over FILES ({relative path: text}) from the directory (grep) and from the index of a repository
    (git grep), which must find the same; returns {path: [rules]} of its findings."""
    root = ctx["tmp"] / name
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text + "\n", encoding="utf-8", newline="\n")
    scan = [str(ctx["pkg"] / ".uak/bin/secret-scan")]
    no = ["--decisions", str(ctx["tmp"] / "no-decisions")]
    by_dir = findings(run(ctx, scan + ["--directory", str(root)] + no, ctx["tmp"]))
    subprocess.run([ctx["git"], "-C", str(root), "init", "-q"], check=True, capture_output=True, env=env())
    subprocess.run([ctx["git"], "-C", str(root), "add", "-f", "--", *files], check=True, capture_output=True, env=env())
    by_index = findings(run(ctx, scan + ["--tracked"] + no, root))
    expect(by_dir == by_index, "the directory scan and the tracked scan differ: %r / %r" % (by_dir, by_index))
    return by_dir


def scan_lines(ctx, texts, name):
    """{index of each text secret-scan refuses}: one tracked file, one text per line (a finding names its line; one file
    per text costs a process per finding on Windows)."""
    lines, owner = [], []
    for i, t in enumerate(texts):
        for part in t.split("\n"):
            lines.append(part)
            owner.append(i)
    root = ctx["tmp"] / name
    root.mkdir()
    (root / "lines.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    subprocess.run([ctx["git"], "-C", str(root), "init", "-q"], check=True, capture_output=True, env=env())
    subprocess.run([ctx["git"], "-C", str(root), "add", "-f", "--", "lines.txt"], check=True, capture_output=True, env=env())
    out = run(ctx, [str(ctx["pkg"] / ".uak/bin/secret-scan"), "--tracked", "--decisions", str(ctx["tmp"] / "no-decisions")], root)
    expect(out.returncode in (0, 1), "secret-scan: rc %d %s" % (out.returncode, out.stderr[-400:]))
    return set(owner[int(m.group(1)) - 1] for m in re.finditer(r"^SECRET_FOUND: lines\.txt:([0-9]+) ", out.stderr, re.M))


def verdicts(ctx, rows):
    """[(text, {reader: refused})] for every text, secret-scan in one run over one file per text."""
    texts = [r[1] for r in rows]
    ctx["runs"] = ctx.get("runs", 0) + 1
    found = scan_dir(ctx, {"row-%03d.txt" % i: t for i, t in enumerate(texts)}, "rows-%d" % ctx["runs"])
    claims = secret_like_many(ctx, texts)
    return [(t, {"guard": guard_refuses(ctx, t), "secret_like": claims[i],
                 "secret-scan": "row-%03d.txt" % i in found, "rules": found.get("row-%03d.txt" % i, [])})
            for i, t in enumerate(texts)]


# The rule secret-scan names for each shared kind: a recorded exception names it, so a key is reported under one rule.
SCAN_RULE = {"stripe": "SEC_STRIPE", "github": "SEC_GITHUB", "aws": "SEC_CLOUD_ACCESS", "google": "SEC_CLOUD_ACCESS",
             "slack": "SEC_SLACK", "private": "SEC_PRIVATE_KEY"}


def shown(text):
    s = text.replace("\n", "\\n")
    return s if len(s) <= 60 else s[:40] + "…" + s[-16:]   # the tail too: what is glued after a key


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


# Main's two readers of 2026-12-03 (the merge base of UAK-252), kept as data: the case below runs them over every row
# and over real key shapes in every placement, so that no later change lets through what they refused. A placement is
# what stands before or after a key: percent-encoding, a JSON or log escape, glued digits, a mark, a tab, nothing.
# git show at test time is not available in an installed kit: the patterns are copied here, built from pieces.
MAIN_SCAN_RULES = [  # RULES of secret-scan: a line matching any rule is a finding
    ("-E", BEGIN + "([A-Z0-9 ]+ )?PRIVATE KEY-----"),
    ("-E", "(AKIA|ASIA)[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{35}"),
    ("-E", "gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{40,}"),
    ("-E", SK + "ant-[A-Za-z0-9_-]{20,}"),
    ("-E", SK + "proj-[A-Za-z0-9_-]{20,}|" + SK + "svcacct-[A-Za-z0-9_-]{20,}|" + SK + "[A-Za-z0-9]{20,}"),
    ("-iE", "(aws_secret_access_key|aws_session_token|accountkey)[[:space:]\"'=:]+[a-z0-9+/=]{40,}"),
]
# secret_like of lib/core.sh: a text holding "-----BEGIN " and later "PRIVATE KEY", or a match of this pattern (grep -Eo
# per line) that holds a digit or "://".
MAIN_SECRET_LIKE = ("(^|[^A-Za-z0-9])(" + SK + "[A-Za-z0-9_-]{20,}|[sr]k_(live|test)_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{30,}|"
                    "github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|xox[abprs]-[0-9][A-Za-z0-9-]{10,}|"
                    "npm_[A-Za-z0-9]{36}|hf_[A-Za-z0-9]{30,}|eyJ[A-Za-z0-9_-]{10,}\\.eyJ[A-Za-z0-9_-]{10,}\\.[A-Za-z0-9_-]{10,}|"
                    "(postgres(ql)?|mysql|mongodb(\\+srv)?|redis|amqp)://[^ :/@]+:[^ @/]+@)")
# Real key shapes, each in every placement.
KEYS = [
    SK + mixed(48, 140), SK + "proj-" + mixed(48, 141) + "-" + mixed(20, 142), SK + "svcacct-" + mixed(40, 143),
    SK + "admin-" + mixed(40, 144), SK + "ant-api03-" + mixed(93, 145) + "AA", SK + "a3" + hexs(30, 146),
    SK + "lf-" + UUID, SK + "or-v1-" + hexs(64, 147), SK + UUID, SK + "-".join(UUID.split("-")[:4]),
    SK + "_".join((mixed(7, 148), mixed(7, 149), mixed(6, 150))),
    "s" + "k_live_51" + mixed(40, 151), "r" + "k_test_" + mixed(24, 152),
    "AK" + "IA" + upper(16, 153), "AS" + "IA" + upper(16, 154), "AI" + "za" + mixed(35, 155),
    "gh" + "p_" + mixed(36, 156), "gh" + "s_" + mixed(24, 157), "github" + "_pat_" + mixed(22, 158) + "_" + mixed(59, 159),
    "github" + "_pat_" + mixed(25, 160), "xo" + "xb-" + digits(12, 161) + "-" + digits(13, 162) + "-" + mixed(24, 163),
    "xo" + "xp-" + digits(12, 167) + "-" + digits(12, 168) + "-" + digits(13, 169) + "-" + hexs(32, 170),
    "xo" + "xa-2-" + digits(12, 171) + "-" + mixed(30, 172), SK + digits(10, 173) + "-" + digits(10, 174),
    "npm" + "_" + mixed(36, 164), "hf" + "_" + mixed(34, 165),
    "aws_secret_access_key=" + letters(40, 166, string.ascii_lowercase + string.digits),
]
PLACES = [("a", " x"), ("7", " x"), ("Bearer%20", ""), ("api_key%3D", ""), ("?k%3D", "&v=1"), ("x\\n", ""), ("x\\t", ""),
          ("\\x20", ""), ("line12", ""), ('"', '"'), ("'", "'"), ("=", ""), (":", ""), ("/", "/"), ("_", ""), ("-", ""),
          ("(", ")"), ("[", "]"), ("<", ">"), (",", ","), ("\t", ""), ("", ""), ("text ", ""), ("x ", "Z"), ("x ", "9")]
# secret_like costs a few processes per text (seconds on Windows), so it reads each key in four placements: the only
# placement main's secret_like reads is its boundary, a mark or nothing before the key, and every mark is alike to it.
PLACES_CLAIMS = [('"', '"'), ("\t", ""), ("", ""), ("x ", "9")]
# Ordinary text glued to a key (second review of UAK-252: a real Slack token followed by `-prod` passed): after it, before
# it, and a key joined to a key of its own kind (itself) or of another kind (the next shape), by a dash or by nothing.
# Each key is read in each of these by both readers (secret_like too: these are where a rule that reads around the
# token goes wrong).
GLUE_AFTER = ["-prod", "-token", "-a", "-bot-1", "_prod", ".prod"]
GLUE_BEFORE = ["prod-", "my-", "x-", SK + "learn-", SK + "learn"]   # words in the same run too (an sk- name)


def glued(i, key):
    other = KEYS[(i + 1) % len(KEYS)]
    return ([key + a for a in GLUE_AFTER] + [b + key for b in GLUE_BEFORE] +
            [key + "-" + key, key + key, key + "-" + other, key + other])


# The two rules that let an sk- match through (a placeholder of x's, a name of words) read only the match: a real key
# body inside the same run of letters, digits, _ and - (after words, after x's, before x's), and a glued letter before
# it, keep it a key.
REAL = mixed(48, 175)
IN_THE_RUN = [SK + "my-prod-" + REAL, SK + "learn-" + REAL, SK + "Learn-Model-" + REAL + "-prod", SK + REAL + "-xxxx",
              SK + "learn-1234567890-" + REAL] + [
    before + ph + sep + REAL for ph in (SK + "x" * 24, SK + "proj-" + "x" * 40, "s" + "k_live_" + "x" * 20)
    for sep in ("", "-", "_") for before in ("", "my", "x-")] + [
    "xxxx-" + SK + "proj-" + REAL, "xxxx-" + "s" + "k_live_" + REAL]


# What main refused and this task lets through on purpose, with the reader and the reason: one placeholder and three
# names, never a key shape. The texts main refused and a reader passes now must be exactly these, no more and no fewer.
INTENDED_PASSES = {
    "OPENAI_API_KEY=" + SK + "proj-" + "x" * 40: ("secret-scan", "a placeholder: only x's"),
    LEARN: ("secret_like", "a name: words and groups of digits"),
    "rename " + SK + "Learn-Model-Assignment-V2-2024-Final-Release": ("secret_like", "a name: words"),
    "a " + SK + "Learn" + "-v2-api03-" + "Final-Release" + "-2024-12-03 tag": ("secret_like",
                                                                             "a name: words and groups of digits"),
}
INTENDED_COUNT = 4   # a fifth intended pass must change this number too
# Not one of them, and out of this comparison: an sk- name glued before a kind only secret-scan reads (OWN, the
# `aws_secret_access_key=` row): main's secret_like refused such a text for the name, never for the secret.


def main_readers(ctx, texts):
    """[(main secret-scan refused, main secret_like refused)] for each text: main's patterns through grep, one text per
    line (both readers read line by line)."""
    lines, owner = [], []
    for i, t in enumerate(texts):
        for part in t.split("\n"):
            lines.append(part)
            owner.append(i)
    (ctx["tmp"] / "main-lines.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    def grep(flags, pattern, only=False):
        # The pattern goes through a file: on Windows a command line is globbed and {20,} brace-expanded (CI, 2026-12-03).
        (ctx["tmp"] / "main-pattern.txt").write_text(pattern + "\n", encoding="utf-8", newline="\n")
        args = ["-c", 'grep -a -n %s "$1" -f main-pattern.txt main-lines.txt || [ "$?" = 1 ]' % ("-o" if only else ""),
                "grep", flags]
        out = run(ctx, args, ctx["tmp"])
        expect(out.returncode == 0, "grep: %s" % out.stderr[:300])
        return [(owner[int(line.split(":", 1)[0]) - 1], line.split(":", 1)[1]) for line in out.stdout.splitlines()]

    per_rule = [set(i for i, _ in grep(flags, pattern)) for flags, pattern in MAIN_SCAN_RULES]
    expect(all(per_rule), "a rule of main's secret-scan matched nothing: the fixture does not run as main ran")
    scan = set().union(*per_rule)
    claims = set(i for i, m in grep("-E", MAIN_SECRET_LIKE, only=True) if re.search(r"[0-9]|://", m))
    claims |= set(i for i, t in enumerate(texts) if re.search(r"-----BEGIN .*PRIVATE KEY", t, re.S))
    return [(i in scan, i in claims) for i in range(len(texts))]


def nothing_main_refused_passes(ctx):
    rows = [r[1] for r in SHARED] + [r[1] for r in GUARD_DIFFERS] + [r[1] for r in OWN] + list(INTENDED_PASSES)
    glue = [t for i, key in enumerate(KEYS) for t in glued(i, key)] + IN_THE_RUN
    texts = list(dict.fromkeys(rows + glue + [before + key + after for key in KEYS for before, after in PLACES]))
    old = main_readers(ctx, texts)
    found = scan_lines(ctx, texts, "main-compare")
    claims_too = set(rows + glue + [before + key + after for key in KEYS for before, after in PLACES_CLAIMS])
    claims_too -= set(t for owner, t in OWN if owner != "secret_like")   # a kind secret_like never read (see OWN)
    asked = [i for i, (_, claims) in enumerate(old) if claims and texts[i] in claims_too]   # only where main refused
    now = dict(zip(asked, secret_like_many(ctx, [texts[i] for i in asked])))
    lost = {}
    for i, (scan, claims) in enumerate(old):
        for reader, before, after in (("secret-scan", scan, i in found), ("secret_like", i in now, now.get(i))):
            if before and not after:
                lost[texts[i]] = lost.get(texts[i], ()) + (reader,)
    want = {t: (r,) for t, (r, _) in INTENDED_PASSES.items()}
    expect(len(INTENDED_PASSES) == INTENDED_COUNT, "%d intended passes, %d expected" % (len(INTENDED_PASSES), INTENDED_COUNT))
    bad = ["%s let through %r" % ("+".join(lost[t]), shown(t)) for t in lost if lost[t] != want.get(t)]
    bad += ["intended pass %r is not let through by %s alone (main: %r)" % (shown(t), want[t][0], old[texts.index(t)])
            for t in want if lost.get(t) != want[t]]
    expect(sum(1 for o in old if o[0]) >= 300 and len(asked) >= 100, "too few texts main refused: the fixture is stale")
    expect(sum(1 for t in glue if old[texts.index(t)][1]) >= 200, "too few glued texts main's secret_like refused")
    expect(not bad, "; ".join(bad))
    return ("%d texts (%d glued): %d refused by main's secret-scan, %d by main's secret_like (%d read); exactly %d pass "
            "now, the intended ones" % (len(texts), len(glue), sum(1 for o in old if o[0]), sum(1 for o in old if o[1]),
                                        len(asked), len(lost)))


def a_long_line_is_read_in_time(ctx):
    """A line of 200 kB that holds sk- and a word list, and a long Slack-shaped run: the first version of UAK-252 took
    94 s on it in secret-scan (a glob over a long string is quadratic in bash); main took 0.04 s."""
    line = "x \"" + SK + "word-" * 40000 + "1\" y\n" + "xo" + "xb-1-" + "Ab1-" * 50000 + "\n"
    root = ctx["tmp"] / "long-line"
    root.mkdir()
    (root / "long.txt").write_text(line, encoding="utf-8", newline="\n")
    scan = [str(ctx["pkg"] / ".uak/bin/secret-scan"), "--directory", str(root), "--decisions", str(ctx["tmp"] / "none")]
    out = subprocess.run([ctx["bash"]] + scan, capture_output=True, text=True, cwd=str(ctx["tmp"]), env=env(), timeout=60)
    expect(sorted(re.findall(r"^SECRET_FOUND: long\.txt:([0-9]+) ", out.stderr, re.M)) == ["1", "2"], out.stderr[-300:])
    (ctx["tmp"] / "long-fn.sh").write_text(secret_like_source(ctx), encoding="utf-8", newline="\n")
    out = subprocess.run([ctx["bash"], "-c", '. ./long-fn.sh; secret_like < "$1"', "x", str(root / "long.txt")],
                         capture_output=True, text=True, cwd=str(ctx["tmp"]), env=env(), timeout=60)
    expect(out.returncode == 0 and out.stdout == "an API key", out.stdout + out.stderr[-300:])
    return "secret-scan and secret_like read it in time, and refuse it"


EXAMPLES = [".env.example", ".env.sample", ".env.template", ".env.dist", ".env.test.example", ".env.local.sample",
            ".env.production.template", ".env.staging.dist", "web/.env.development.local.example"]
REAL_ENV = [".env", ".env.local", ".env.test", ".env.production", ".env.example.bak", ".env.sample.old",
            "web/.env.local", ".env.local.example.local"]


def env_files_scan(ctx, names, label):
    """Each name through the name rule of secret-scan (from a directory and from the tracked files: the same)."""
    return scan_dir(ctx, {n: "VARIABLE=" for n in names}, "env-" + label)


def a_compound_example_env_is_not_a_secret(ctx):
    found = env_files_scan(ctx, EXAMPLES, "examples")
    expect(not found, "example files refused: %r" % found)
    return "%d example names pass (directory and tracked)" % len(EXAMPLES)


def a_real_env_file_is_still_refused(ctx):
    found = env_files_scan(ctx, REAL_ENV, "real")
    missing = [n for n in REAL_ENV if "SEC_ENV" not in found.get(n, [])]
    expect(not missing, "let through %r" % missing)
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
         a_learn_word_reaches_claims, nothing_main_refused_passes, a_long_line_is_read_in_time]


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
    texts = list(dict.fromkeys([before + key + after for key in KEYS for before, after in PLACES] + list(INTENDED_PASSES)))
    old, found = main_readers(ctx, texts), scan_lines(ctx, texts, "table-compare")
    claims = secret_like_many(ctx, texts)
    print("%-8s %-6s %-6s %-6s %-6s %s" % ("main/now", "files", "files", "claims", "claims", "text (every row where they differ)"))
    for i, t in enumerate(texts):
        if old[i] != (i in found, claims[i]):
            print("%-8s %-6s %-6s %-6s %-6s %s %s" % ("compare", word(old[i][0]), word(i in found), word(old[i][1]),
                                                     word(claims[i]), shown(t), INTENDED_PASSES.get(t, ("", ""))[1]))
    for names, label in ((EXAMPLES, "examples"), (REAL_ENV, "real")):
        found = env_files_scan(ctx, names, "table-" + label)
        for n in names:
            print("%-8s %-6s %-6s %-6s %-6s %s" % ("env", "pass" if label == "examples" else "block", "-", "-",
                                                   word("SEC_ENV" in found.get(n, [])), n))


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
