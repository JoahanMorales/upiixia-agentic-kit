#!/usr/bin/env python3
"""UAK-247: git itself refuses a commit or a push whose message names an AI tool as a co-author or as the commit's
source, whatever the harness. Why (harvest of 2026-12-03): 10 of the 19 public repositories that use the kit carry such
lines (Claude, Cursor, Devin); UAK-246 turns Claude Code's own setting off, and this is the layer under every harness.

kit/.uak/bin/lib/trailers.sh holds the one list (sourced by the hooks, the guard and CI, or run as
`trailers.sh msg FILE` and `trailers.sh range BASE HEAD`). The rule: a line counts only when it starts (after blanks) with
a trailer key, Co-authored-by, Co-developed-by or Signed-off-by, whose identity is a tool's (a known tool address, the
`[bot]` account of an AI tool (other bots, dependabot or renovate, pass), an exact tool or model name; a bare first name that is also a tool's, Claude, Devin, Jules, Kiro, only
with no address or a noreply one), or with Claude-Session, or is a whole "Generated with TOOL" line. Prose that mentions a
tool, and people whose name merely contains one (Claude Monet), pass.

commit-msg refuses at commit time (line number and line); pre-push refuses the commits it is about to send that no
remote-tracking ref has (so old history never blocks a push), for every identity, before the early exits, and says a way
out that needs no force-push. UAK_KEEP_AI_LINE=1 keeps a line on purpose and is logged. Real Git, local bare remotes.

Round 2 (review of round 1): every row goes through both hooks; invisible characters and Cyrillic/Greek look-alikes are
read through; the session link alone, an address without <>, Claude (Anthropic) and friends are refused; a common word
a person can be called (Amp, Gemini, Cascade …) needs more than the name; what a hook prints of a message passes an
allow-list (no control byte reaches the terminal) and is capped at 20 lines; the way out is true for a tag and says what
a squash loses; a fresh install with no backlog is checked at push."""
import argparse
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_direct_main import with_hook

# The lines are data built here; the messages that carry them are written at run time.
ROBOT = "\U0001F916 "
MUST_REFUSE = [
    "Co-Authored-By: Claude <noreply@anthropic.com>",
    "co-authored-by: claude <noreply@anthropic.com>",
    "CO-AUTHORED-BY: CLAUDE <NOREPLY@ANTHROPIC.COM>",
    "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>",
    "Co-Authored-By: Claude Sonnet 4.5 <noreply@anthropic.com>",
    "Co-authored-by: Claude Sonnet <sonnet@example.com>",
    "Co-authored-by: Claude Opus 5.5",
    "Co-Authored-By: Claude Code <noreply@anthropic.com>",
    "Co-Authored-By: Claude",
    "Co-Authored-By: Claude <noreply@example.com>",
    "Co-Authored-By: Anyone <noreply@anthropic.com>",
    "Signed-off-by: Claude <noreply@anthropic.com>",
    "    Co-Authored-By: Claude <noreply@anthropic.com>",
    "Claude-Session: https://claude.ai/code/session_01AbCdEfGh",
    "claude-session: https://claude.ai/code/session_01AbCdEfGh",
    "Co-authored-by: Cursor <cursoragent@cursor.com>",
    "co-authored-by: cursor agent <CURSORAGENT@CURSOR.COM>",
    "Co-authored-by: Cursor <someone@example.com>",
    "Generated with [Devin](https://devin.ai/)",
    "generated with [devin](https://app.devin.ai/sessions/1)",
    ROBOT + "Generated with [Claude Code](https://claude.com/claude-code)",
    ROBOT + "GENERATED WITH [CLAUDE CODE](https://claude.com/claude-code)",
    "Generated with Claude Code",
    "Co-authored-by: Copilot <175728472+Copilot@users.noreply.github.com>",
    "Co-authored-by: copilot-swe-agent[bot] <198982749+Copilot@users.noreply.github.com>",
    "Co-authored-by: devin-ai-integration[bot] <158243242+devin-ai-integration[bot]@users.noreply.github.com>",
    "Co-authored-by: Codex <codex@openai.com>",
    "Co-authored-by: GPT-5 Codex <noreply@openai.com>",
    "Co-authored-by: gemini-code-assist[bot] <176961590+gemini-code-assist[bot]@users.noreply.github.com>",
    "Co-authored-by: aider (anthropic/claude-sonnet-4) <aider@aider.chat>",
]
# The GitHub [bot] accounts of AI coding tools (trailers.sh BOT), each with where it was seen (2026-12-03): "app" is the
# owner GET /apps/NAME gives; "commit" a public commit that carries the account next to the tool's own line.
GH = "@users.noreply.github.com>"
AI_BOTS = [
    "Co-authored-by: claude[bot] <209825114+claude[bot]" + GH,                    # app: anthropics
    "Co-authored-by: claude[bot] <41898282+claude[bot]" + GH,                     # commit search, a wrong id
    "Co-authored-by: cursor[bot] <206951365+cursor[bot]" + GH,                    # app: cursor
    "Co-authored-by: cursoragent[bot] <106554669+cursoragent[bot]" + GH,          # commit, next to cursoragent@cursor.com
    "Co-authored-by: copilot[bot] <167198135+copilot[bot]" + GH,                  # account apps/copilot (private app)
    "Co-authored-by: github-copilot[bot] <github-copilot[bot]" + GH,              # commit search (no such account)
    "Signed-off-by: devin-ai-integration[bot] <158243242+devin-ai-integration[bot]" + GH,  # app: usacognition
    "Co-authored-by: chatgpt-codex-connector[bot] <199175422+chatgpt-codex-connector[bot]" + GH,  # app: openai
    "Co-authored-by: google-labs-jules[bot] <161369871+google-labs-jules[bot]" + GH,  # app: google-labs-code
    "Co-authored-by: kiro-agent[bot] <245459735+kiro-agent[bot]" + GH,            # app: kiro-agent
    "Co-authored-by: amazon-q-developer[bot] <208079219+amazon-q-developer[bot]" + GH,  # app: Amazon-Q-Developer
    "Co-authored-by: coderabbitai[bot] <136622811+coderabbitai[bot]" + GH,        # app: coderabbitai
    "Co-authored-by: codegen-sh[bot] <131295404+codegen-sh[bot]" + GH,            # app: codegen-sh
    "Co-authored-by: factory-droid[bot] <138933559+factory-droid[bot]" + GH,      # app: Factory-AI
    "Co-authored-by: openhands-ai[bot] <188912522+openhands-ai[bot]" + GH,        # app: All-Hands-AI
    "Co-authored-by: windsurf-bot[bot] <189301087+windsurf-bot[bot]" + GH,        # app: Exafunction
    "Co-authored-by: sweep-ai[bot] <128439645+sweep-ai[bot]" + GH,                # commit; app sweep-ai-deprecated: sweepai
    "Co-authored-by: aider[bot] <aider@github-actions>",                          # commit, next to aider@aider.chat
    "Co-authored-by: amp[bot] <noreply@ampcode.com>",                             # commit, next to amp@ampcode.com
    "Co-authored-by: Amp <amp@ampcode.com>",
    "Co-authored-by: Amp Agent <amp@ampcode.com>",                                # the address alone
    "Co-authored-by: Agent <noreply@ampcode.com>",
    "Co-authored-by: Helper <209825114+claude[bot]" + GH,                         # the account in the address only
    "CO-AUTHORED-BY: CURSOR[BOT] <206951365+CURSOR[BOT]" + GH.upper(),
]
MUST_REFUSE += AI_BOTS
# Bots that are not AI tools pass: a developer who rebases a Dependabot branch and pushes it must not be refused.
OTHER_BOTS = [
    "Signed-off-by: dependabot[bot] <support@github.com>",
    "Co-authored-by: dependabot[bot] <49699333+dependabot[bot]" + GH,
    "Co-authored-by: renovate[bot] <29139614+renovate[bot]" + GH,
    "Signed-off-by: Renovate Bot <bot@renovateapp.com>",
    "Co-authored-by: github-actions[bot] <41898282+github-actions[bot]" + GH,
    "Co-authored-by: release-please[bot] <55107282+release-please[bot]" + GH,
    "Co-authored-by: pre-commit-ci[bot] <66853113+pre-commit-ci[bot]" + GH,
    "Co-authored-by: my-release-bot[bot] <1+my-release-bot[bot]" + GH,
    "Co-authored-by: [bot] <bot@example.com>",
]
MUST_PASS = [
    "Co-Authored-By: Ana Pérez <ana@example.com>",
    "Co-Authored-By: Claude Monet <monet@example.com>",
    "Co-authored-by: Claude Dupont <claude.dupont@example.org>",
    "Co-authored-by: Claude <claude.dupont@example.org>",
    "Co-authored-by: Claude-Marie Dupont <cm@example.org>",
    "Co-authored-by: Devin Smith <devin@example.com>",
    "Co-authored-by: Jules Verne <jules@example.org>",
    "Co-authored-by: Paul Copilotti <paul@example.com>",
    "Co-authored-by: Ana <12345+ana@users.noreply.github.com>",
    "Signed-off-by: Ana Pérez <ana@example.com>",
    "docs: how to use Claude Code",
    "The hook refuses a line like Co-Authored-By: Claude <noreply@anthropic.com> in a commit.",
    "- refuse \"" + ROBOT + "Generated with [Claude Code]\" in pull request bodies",
    "Generated with love by the team",
    "Fix the cursor at the end of a line",
    "# Co-Authored-By: Claude <noreply@anthropic.com>",
]
MUST_PASS += OTHER_BOTS
AI = MUST_REFUSE[0]
SESSION = MUST_REFUSE[13]

# Round 2 (review of round 1, every row reproduced with real commits). A neutral address, so only the rule under test
# can refuse the line; each list has its passing neighbours.
K = "Co-Authored-By: "
N = " <pair@example.com>"
# Invisible characters: Unicode spaces read as a space, zero-width, BOM, soft hyphen and bidi controls removed.
INVISIBLE = [K + "Claude" + sp + "Opus 5.5" + N for sp in "\u00a0\u202f\u2000\u2003\u200a\u205f\u3000"]
INVISIBLE += [K + "Cl" + c + "aude Opus 5.5" + N for c in
              "\u200b\u200c\u200d\u2060\u2061\ufeff\u00ad\u180e\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"]
INVISIBLE += [
    "Co-Authored-By:\u00a0Claude Opus 5.5" + N,
    "Co-Auth\u200bored-By: Claude <noreply@anthropic.com>",
    "\ufeffCo-Authored-By: Claude Opus 5.5" + N,
    "Claude-Ses\u200dsion: https://claude.ai/code/session_01AbCdEfGh",
    "Generated\u00a0with [Claude Code](https://claude.com/claude-code)",
    "Generated with [Claude\u00a0Code](https://claude.com/claude-code)",
    "\u202eGenerated with [Devin](https://devin.ai/)",
    K + "Cursor\u00a0Agent" + N,
    K + "Cl\u200baude",
]
# Look-alikes: a word that mixes ASCII letters with Cyrillic or Greek ones that look Latin, read as Latin; any tool name
# so spelled is refused whatever the address. A name written fully in another script, or with accents, passes.
HOMOGLYPHS = [
    K + "Cl\u0430ude" + N, K + "Cl\u0430ude Opus 5.5" + N, K + "Copil\u043et" + N, K + "\u0441ursor" + N,
    K + "Dev\u0456n" + N, K + "Gemin\u0456" + N, K + "\u0421laude Code" + N, K + "Cl\u03b1ude" + N, K + "Cl\u0430ud\u0435" + N,
    K + "Claude <noreply@\u0430nthropic.com>", K + "Anthr\u043epic" + N,
    "Generated with [Cl\u0430ude Code](https://claude.com/claude-code)",
]
HOMOGLYPHS_PASS = [
    K + "\u041a\u043b\u0430\u0432\u0434\u0438\u044f <k@example.com>",                 # Klavdiya, all Cyrillic
    K + "\u0421\u0435\u0440\u0433\u0435\u0439 <s@example.com>",                       # Sergey: look-alikes, no ASCII
    K + "\u0395\u03bb\u03ad\u03bd\u03b7 <e@example.com>",                              # Eleni
    K + "\u0391\u03bb\u03ad\u03be\u03b1\u03bd\u03b4\u03c1\u03bf\u03c2 <a@example.com>",
    K + "S\u00f8ren Kierkegaard <s@example.com>", K + "Jos\u00e9 P\u00e9rez <j@example.com>",
    K + "Cl\u00e1udio <c@example.com>",
]
# A Claude Code session link alone on a line (it writes exactly that under "Generated with"); only that form.
SESSION_ALONE = ["https://claude.ai/code/session_01AbCdEfGh", "  https://claude.ai/code/session_01AbCdEfGh  ",
                 "<https://claude.ai/code/session_01AbCdEfGh>", "HTTPS://CLAUDE.AI/CODE/SESSION_01ABCDEFGH"]
SESSION_PASS = ["https://claude.ai/share/0123abcd", "The run is at https://claude.ai/code/session_01AbCdEfGh for review.",
                "https://claude.ai/code", "https://example.com/claude.ai/code/session_01"]
# The address written without angle brackets.
NO_BRACKETS = [K + "Claude noreply@anthropic.com", K + "noreply@anthropic.com", "Signed-off-by: noreply@anthropic.com",
               "Co-authored-by: Helper cursoragent@cursor.com", "Co-authored-by: Helper (cursoragent@cursor.com)"]
NO_BRACKETS_PASS = [K + "Ana ana@example.com", K + "Claude claude.dupont@example.org"]
# Names refused alone: product names nobody is called.
NAMES = [K + n + N for n in ("Claude (Anthropic)", "Claude by Anthropic", "Claude AI", "Anthropic", "Anthropic Claude",
                             "claude.ai", "Claude Haiku", "Claude 3.5 Sonnet", "Cursor", "Cursor Agent", "Devin AI",
                             "GitHub Copilot", "Copilot", "Codex", "ChatGPT", "Windsurf", "Gemini Pro", "GPT-5")]
# Every address rule of trailers.sh ai_addr, each next to a neutral name: removing a rule leaves its row refused by
# nothing else (a review mutation of round 1: the cursor.com rule went and the tests stayed green).
TOOL_DOMAINS = ("anthropic.com", "cursor.com", "cursor.sh", "openai.com", "cognition.ai", "cognition-labs.com", "devin.ai",
                "aider.chat", "ampcode.com")
ADDRESSES = ["Co-authored-by: Helper <noreply@%s>" % d for d in TOOL_DOMAINS] + ["Co-authored-by: Helper <" + a + ">" for a in (
    "no-reply@cursor.com", "12345+Copilot@users.noreply.github.com", "1+cursor[bot]@users.noreply.github.com", "amp[bot]",
    "amp@ampcode.com", "claude-code@anthropic.com", "cursoragent@cursor.com", "cursoragent@cursor.sh", "codex@openai.com",
    "devin@cognition.ai", "devin-ai@cognition-labs.com", "devin@devin.ai", "aider@aider.chat")]
ADDRESSES_PASS = ["Co-authored-by: Helper <ana@%s>" % d for d in TOOL_DOMAINS] + [
    "Co-authored-by: Helper <12345+ana@users.noreply.github.com>", "Co-authored-by: Helper <noreply@example.com>"]
# Names that need more than the name (a first name or a common word a person can be called): no address, a noreply
# address, a tool's address, the [bot] account or the "Generated with" form. With a person's own address they pass.
NEED = ("Claude", "Devin", "Jules", "Kiro", "Gemini", "Aider", "Amp", "Cascade", "Sweep", "Qodo", "Cline", "Codegen")
NEED_PASS = [K + n + " <" + n.lower().replace(" ", ".") + ".r@example.com>" for n in NEED + ("Claudia", "Claudio", "Devin Smith")]
NEED_REFUSE = [K + n for n in NEED] + [K + n + " <noreply@example.com>" for n in NEED] + [
    "Generated with [Amp](https://ampcode.com)", "Generated with Gemini", "Generated with cursor",
    "Generated with [Sweep](https://sweep.dev)", "Generated with Cascade."]
# Refused in round 1 and passing now, on purpose: a common word a person can be called, with a person's address.
MOVED = ["Co-authored-by: Gemini <gemini@example.com>"]
# Where: a trailer-shaped line anywhere, indented or in a code block too (see the head of trailers.sh); inside a
# sentence or after a quote mark it passes.
POSITION = ["    Claude-Session: refused by the hook", "\tCo-Authored-By: Claude <noreply@anthropic.com>",
            "        " + K + "Claude Opus 5.5" + N, "Co-Authored-By : Claude Opus 5.5" + N]
POSITION_PASS = ["The hook refuses a Claude-Session: line too.", "> " + AI, "- " + AI, "`" + AI + "`"]
ROUND2_REFUSE = INVISIBLE + HOMOGLYPHS + SESSION_ALONE + NO_BRACKETS + NAMES + ADDRESSES + NEED_REFUSE + POSITION
ROUND2_PASS = HOMOGLYPHS_PASS + SESSION_PASS + NO_BRACKETS_PASS + ADDRESSES_PASS + NEED_PASS + MOVED + POSITION_PASS
MUST_REFUSE += ROUND2_REFUSE
MUST_PASS += ROUND2_PASS

# What a hook may print of a message: printable ASCII and valid UTF-8 as is, a tab as a space, every other control
# character (C0, DEL, C1, also as UTF-8), the invisible and bidi characters and every invalid byte as "?", 200 at most.
HIDDEN = set("\u00a0\u202f\u205f\u3000\u00ad\u180e\ufeff\u2028\u2029") | {chr(c) for c in range(0x2000, 0x200b)} | {
    chr(c) for c in range(0x200b, 0x2010)} | {chr(c) for c in range(0x202a, 0x202f)} | {chr(c) for c in range(0x2060, 0x2065)} | {
    chr(c) for c in range(0x2066, 0x206a)}


def shown(data):
    """The reference of the allow-list (trailers.sh clean), byte by byte."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    out, i, chars = [], 0, 0
    while i < len(data):
        if chars >= 200:
            out.append("...")
            break
        b, chars = data[i], chars + 1
        if 32 <= b < 127:
            out.append(chr(b))
            i += 1
            continue
        if b == 9:
            out.append(" ")
            i += 1
            continue
        need = 1 if 0xC2 <= b < 0xE0 else 2 if 0xE0 <= b < 0xF0 else 3 if 0xF0 <= b <= 0xF4 else 0
        try:
            c = data[i:i + need + 1].decode("utf-8") if need else None
        except UnicodeDecodeError:
            c = None
        if c is None or len(c) != 1:
            out.append("?")
            i += 1
            continue
        i += need + 1
        out.append("?" if 0x80 <= ord(c) <= 0x9F or c in HIDDEN else c)
    return "".join(out)


def terminal_safe(data):
    """No byte below 0x20 but a newline, no DEL, valid UTF-8, no C1 and no hidden or bidi character. A CRLF line end
    (Git for Windows) counts as a newline."""
    data = data.replace(b"\r\n", b"\n")
    bad = sorted({b for b in data if (b < 0x20 and b != 0x0A) or b == 0x7F})
    if bad:
        return "control bytes %r" % bad
    try:
        said = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return "not UTF-8: %s" % exc
    odd = sorted({hex(ord(c)) for c in said if 0x80 <= ord(c) <= 0x9F or c in HIDDEN})
    return "hidden characters %r" % odd if odd else ""


def raw(r, command, cwd, env=None, stdin=None):
    """Bytes in, bytes out: what reaches a terminal, unchanged."""
    effective = r.env.copy()
    effective.update(env or {})
    out = subprocess.run([str(c) for c in command], cwd=cwd, env=effective, input=stdin, capture_output=True, timeout=240)
    if out.returncode and "push" in command and b"hung up unexpectedly" in out.stderr:
        out = subprocess.run([str(c) for c in command], cwd=cwd, env=effective, input=stdin, capture_output=True, timeout=240)
    return out


def batches(rows, size=20):
    return [rows[i:i + size] for i in range(0, len(rows), size)]


def import_commits(r, repo, branch, base, messages):
    """One commit per message on a new branch from base, with exactly these bytes (no hook runs); their short SHAs."""
    stream = []
    for i, msg in enumerate(messages):
        msg = msg.encode("utf-8") if isinstance(msg, str) else msg
        stream.append(b"commit refs/heads/%s\ncommitter Ana <ana@example.com> %d +0000\ndata %d\n%s\n" % (
            branch.encode(), 1700000000 + i, len(msg), msg))
        if i == 0:
            stream.append(b"from " + base.encode() + b"\n")
    subprocess.run([r.git, "fast-import", "--quiet", "--force"], cwd=repo, env=r.env, input=b"".join(stream), check=True, capture_output=True)
    out = r.g(repo, "log", "--reverse", "--format=%h", base + ".." + branch).stdout.split()
    expect(len(out) == len(messages), "imported %d of %d" % (len(out), len(messages)))
    return out


def text(out):
    return out.stdout + out.stderr


def lib(r):
    return r.package / ".uak/bin/lib/trailers.sh"


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    return path


def project(r, name):
    """A project as install.sh leaves it: the kit's hooks in .uak/githooks (core.hooksPath), the lib next to the kit's
    commands, a backlog. Only commit-msg and pre-push are copied: pre-commit's secret scan is not under test here."""
    d = r.scratch / name
    remote, repo = d / "remote.git", d / "repo"
    d.mkdir(parents=True)
    r.g(d, "init", "-q", "--bare", remote)
    r.g(remote, "config", "core.hooksPath", str(remote / "hooks"))
    r.g(d, "init", "-q", repo)
    r.g(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    (repo / ".uak/githooks").mkdir(parents=True)
    for hook in ("commit-msg", "pre-push"):
        src = r.package / ".githooks" / hook
        if src.is_file():
            shutil.copy2(src, repo / ".uak/githooks" / hook)
    put(repo / ".uak/bin/lib/trailers.sh", lib(r).read_bytes())
    shutil.copy2(r.package / ".uak/bin/guard", repo / ".uak/bin/guard")
    put(repo / ".uak/TASKS.md", "# TASKS\n")
    r.g(repo, "config", "user.name", "Ana")
    r.g(repo, "config", "user.email", "ana@example.com")
    r.g(repo, "config", "core.hooksPath", ".uak/githooks")
    r.g(repo, "add", "-A")
    r.g(repo, "commit", "-q", "-m", "start")
    r.g(repo, "remote", "add", "origin", remote)
    r.g(repo, "push", "-q", "-u", "origin", "main")
    return repo, remote


_n = [0]


def commit(r, repo, message, *flags, env=None, change=True):
    """A commit with exactly these message bytes (-F), so CRLF and emoji reach git as written."""
    _n[0] += 1
    msg = put(r.scratch / "msgs" / ("m%d.txt" % _n[0]), message)
    if change:
        put(repo / "work" / ("f%d.txt" % _n[0]), "%d\n" % _n[0])
        r.g(repo, "add", "-A")
    return r.run([r.git, "commit", "-q", *flags, "-F", str(msg)], cwd=repo, env=env, allowed=None)


def head(r, repo, rev="HEAD"):
    return r.g(repo, "rev-parse", rev).stdout.strip()


def short(r, repo, rev="HEAD"):
    return r.g(repo, "rev-parse", "--short", rev).stdout.strip()


def push(r, repo, *args, env=None):
    return r.run([r.git, "push", "-q", *args], cwd=repo, env=env, allowed=None)


def remote_ref(r, remote, ref):
    out = r.g(remote, "rev-parse", "-q", "--verify", ref, allowed=(0, 1))
    return out.stdout.strip()


def scan_msg(r, cwd, message):
    path = put(r.scratch / "msgs" / "scan.txt", message)
    return r.run([r.bash, str(lib(r)), "msg", str(path)], cwd=cwd, allowed=None)


def the_table_of_lines_is_held(r):
    """Every line of MUST_REFUSE is refused by the project's commit-msg hook, named with its number as shown (cleaned);
    every line of MUST_PASS passes. Twenty lines a message: each is named on its own line, so each is checked alone."""
    repo, _ = project(r, "c-table")
    hook = repo / ".uak/githooks/commit-msg"
    for k, chunk in enumerate(batches(MUST_REFUSE)):
        path = put(r.scratch / "msgs" / ("table%d.txt" % k), "a subject\n\n" + "\n".join(chunk) + "\n")
        out = raw(r, [r.bash, hook, path], repo)
        said = out.stderr.decode("utf-8", "replace")
        expect(out.returncode == 1 and not terminal_safe(out.stderr), "batch %d: rc %d %s" % (k, out.returncode, terminal_safe(out.stderr)))
        for i, line in enumerate(chunk):
            expect("  line %d: %s\n" % (i + 3, shown(line)) in said, "refused and named %r: %s" % (line, said[-600:]))
    for k, chunk in enumerate(batches(MUST_PASS)):
        path = put(r.scratch / "msgs" / ("pass%d.txt" % k), "a subject\n\n" + "\n".join(chunk) + "\n")
        out = raw(r, [r.bash, hook, path], repo)
        expect(out.returncode == 0, "passes %r: %s" % (chunk, out.stderr.decode("utf-8", "replace")[-600:]))
    cwd = r.scratch
    together = "\r\n".join(["docs: how to use Claude Code", ""] + MUST_PASS) + "\r\n"
    out = scan_msg(r, cwd, together)
    expect(out.returncode == 0, "all the passing lines in one CRLF message: " + text(out)[-300:])
    out = scan_msg(r, cwd, together + MUST_REFUSE[16] + "\r\n")
    n = len(MUST_PASS) + 3
    expect(out.returncode == 1 and ("line %d: %s" % (n, MUST_REFUSE[16])) in text(out) and "\r" not in text(out), "CRLF: the line and its number: " + text(out)[-300:])
    return "%d refused (%d of round 2), %d pass" % (len(MUST_REFUSE), len(ROUND2_REFUSE), len(MUST_PASS))


def the_table_is_held_at_push(r):
    """The same rows through pre-push: one commit per row (exact bytes), twenty commits a push; every commit is named
    with its short SHA and its line as shown, nothing reaches the remote; the passing rows push."""
    repo, remote = project(r, "c-table-push")
    base = head(r, repo)
    for k, chunk in enumerate(batches(MUST_REFUSE)):
        branch = "t%d" % k
        shas = import_commits(r, repo, branch, base, ["a subject\n\n" + line + "\n" for line in chunk])
        out = raw(r, [r.git, "push", "-q", "origin", branch], repo)
        said = out.stderr.decode("utf-8", "replace")
        expect(out.returncode != 0 and not terminal_safe(out.stderr), "push %d: rc %d %s" % (k, out.returncode, terminal_safe(out.stderr)))
        for sha, line in zip(shas, chunk):
            expect("  %s line 3: %s\n" % (sha, shown(line)) in said, "refused at push %r: %s" % (line, said[-600:]))
        expect(remote_ref(r, remote, "refs/heads/" + branch) == "", branch + " did not reach the remote")
    import_commits(r, repo, "passing", base, ["a subject\n\n" + line + "\n" for line in MUST_PASS])
    out = raw(r, [r.git, "push", "-q", "origin", "passing"], repo)
    expect(out.returncode == 0, "the passing rows push: " + out.stderr.decode("utf-8", "replace")[-600:])
    return "%d pushes refused, %d passing commits pushed" % (len(batches(MUST_REFUSE)), len(MUST_PASS))


# Lines that are refused and carry what a terminal acts on. Bytes, as a fetched branch can hold them.
EVIL = [
    ("ESC", AI.encode() + b" \x1b[2J\x1b[31mred"),
    ("BEL", SESSION.encode() + b"\x07"),
    ("OSC title and link", b"Claude-Session: \x1b]0;owned\x07\x1b]8;;https://evil.example/\x1b\\link\x1b]8;;\x1b\\"),
    ("CR", AI.encode() + b"\rCo-Authored-By: Ana <ana@example.com>"),
    ("C1 byte", SESSION.encode() + b" \x9b31m \x9d0;t\x9c"),
    ("C1 as UTF-8", SESSION.encode() + " \u009b31m \u0085".encode()),
    ("DEL and NUL-free C0", SESSION.encode() + b"\x7f\x01\x08\x0b\x0c\x1f"),
    ("invalid UTF-8", b"Claude-Session: \xff\xfe\xc3( \xe2\x82 \xed\xa0\x80 \xf0\x82\x82\xac"),
    ("bidi", "Claude-Session: \u202eevil\u2066x".encode()),
    ("long", b"Claude-Session: " + b"x" * 5000),
]


def what_is_shown_is_cleaned(r):
    """A commit message is untrusted text: commit-msg (through git) and pre-push print it through the allow-list, the
    log of UAK_KEEP_AI_LINE=1 too; no byte below 0x20 but a newline reaches the terminal, and a line is cut at 200."""
    repo, remote = project(r, "c-clean")
    base = head(r, repo)
    for label, line in EVIL:
        msg = b"a subject\n\n" + line + b"\n"
        path = put(r.scratch / "msgs" / "evil.txt", msg)
        put(repo / "work" / "evil.txt", label + "\n")
        r.g(repo, "add", "-A")
        out = raw(r, [r.git, "commit", "-q", "-F", path], repo)
        bad = terminal_safe(out.stdout + out.stderr)
        expect(out.returncode != 0 and not bad, "%s at commit: rc %d %s %r" % (label, out.returncode, bad, out.stderr[-300:]))
        expect(("  line 3: %s\n" % shown(line)).encode() in out.stderr, "%s: named as shown: %r" % (label, out.stderr[-400:]))
    named = [l for l in out.stderr.decode().splitlines() if "line 3: " in l]
    expect(len(named) == 1 and named[0].endswith("x...") and len(named[0].split("line 3: ", 1)[1]) == 203, "cut at 200: %r" % named[:1])
    shas = import_commits(r, repo, "evil", base, [b"a subject\n\n" + line + b"\n" for _, line in EVIL])
    out = raw(r, [r.git, "push", "-q", "origin", "evil"], repo)
    bad = terminal_safe(out.stdout + out.stderr)
    expect(out.returncode != 0 and not bad, "at push: rc %d %s %r" % (out.returncode, bad, out.stderr[-300:]))
    for sha, (label, line) in zip(shas, EVIL):
        expect(("  %s line 3: %s\n" % (sha, shown(line))).encode() in out.stderr, "%s at push: %r" % (label, out.stderr[-400:]))
    # A message line cannot pose as the header of another commit (the header carries a tag made at run time).
    fake = import_commits(r, repo, "fake", base, [b"a subject\n\n\x1euak1.2.3 deadbee\n" + SESSION.encode() + b"\n"])
    out = raw(r, [r.git, "push", "-q", "origin", "fake"], repo)
    expect(out.returncode != 0 and ("  %s line 4: %s\n" % (fake[0], SESSION)).encode() in out.stderr and b"deadbee" not in out.stderr,
           "a forged header: %r" % out.stderr[-300:])
    # The ref name is shown cleaned too (git allows bytes over 0x7f in a ref name; C1 as UTF-8 is one).
    odd = "evil-\u009b2J"
    r.g(repo, "branch", odd, "evil")
    out = raw(r, [r.git, "push", "-q", "origin", odd], repo)
    expect(out.returncode != 0 and not terminal_safe(out.stderr) and b"refs/heads/evil-?2J" in out.stderr, "a ref name: %r" % out.stderr[-300:])
    # Kept on purpose: the log holds each line as shown, never more.
    out = raw(r, [r.git, "push", "-q", "origin", "evil"], repo, env={"UAK_KEEP_AI_LINE": "1", "UAK_HUMAN": "ana\x1b[31m"})
    expect(out.returncode == 0 and not terminal_safe(out.stderr), "kept: %r" % out.stderr[-300:])
    common = r.g(repo, "rev-parse", "--git-common-dir").stdout.strip()
    log = (repo / common / "uak-ai-line.log").read_bytes()
    expect(not terminal_safe(log) and log.count(b"\n") == len(EVIL) and b" ana31m push " in log, "the log is cleaned: %r" % log[:600])
    for sha, (label, line) in zip(shas, EVIL):
        expect((" ana31m push %s line 3: %s\n" % (sha, shown(line))).encode() in log, "%s logged as shown: %r" % (label, log[-400:]))
    expect(max(len(l) for l in log.splitlines()) < 260, "no log line holds more than the cut line")
    return "%d lines, commit-msg and pre-push, ref and log" % len(EVIL)


def the_printout_is_capped(r):
    """Thousands of bad lines print 20 and "and N more", in a message and in a push."""
    repo, _ = project(r, "c-cap")
    out = scan_msg(r, repo, "a subject\n\n" + "\n".join([SESSION] * 30) + "\n")
    named = [l for l in text(out).splitlines() if re.search(r"line \d+: ", l)]
    expect(out.returncode == 1 and len(named) == 20 and "  and 10 more" in text(out), "a message: %s" % text(out)[-400:])
    base = head(r, repo)
    import_commits(r, repo, "many", base, ["c %d\n\n%s\n" % (i, SESSION) for i in range(25)])
    out = push(r, repo, "origin", "many")
    named = [l for l in text(out).splitlines() if re.search(r"line \d+: ", l)]
    expect(out.returncode != 0 and len(named) == 20 and "  and 5 more" in text(out), "a push: %s" % text(out)[-400:])
    return "capped"


def a_trailer_line_is_refused_wherever_it_is(r):
    """In a code block or indented the line is refused too (GitHub credits a Co-authored-by line it finds in the
    message; a rule by position would let an agent keep one by indenting it); the refusal says how to quote one."""
    repo, _ = project(r, "c-where")
    msg = "docs: the trailer rule\n\nAn example:\n\n```\n" + AI + "\n```\n\n    " + SESSION + "\n"
    out = commit(r, repo, msg)
    said = " ".join(text(out).split())
    expect(out.returncode != 0 and "line 6: " + AI in text(out) and "line 9: " + SESSION in said, "fenced and indented: " + text(out)[-400:])
    expect("refused wherever it is in the message, indented or in a code block too" in said and "put it inside a sentence" in said, "how to quote one: " + said[-600:])
    out = commit(r, repo, "docs: the trailer rule\n\nA line like " + AI + " is refused.\n", change=False)
    expect(out.returncode == 0, "inside a sentence it passes: " + text(out)[-300:])
    return "strict"


def the_way_out_is_true_for_each_ref(r):
    """A branch: the reword way keeps authors and dates, the squash says it loses them. A tag: no "On refs/tags/…",
    the tag is moved to the rewritten commit. A fresh install without .uak/TASKS.md is checked at push too."""
    repo, remote = project(r, "c-ways")
    r.g(repo, "checkout", "-q", "-b", "feat/w")
    expect(commit(r, repo, "w: one\n\n" + AI + "\n", "--no-verify").returncode == 0, "commit")
    out = push(r, repo, "origin", "feat/w")
    said = " ".join(text(out).split())
    expect(out.returncode != 0 and "On feat/w:" in said and "(each commit keeps its author and date)" in said
           and "a squash: the commits' own authors and dates are lost" in said, "a branch: " + said[-700:])
    r.g(repo, "tag", "v9")
    out = push(r, repo, "origin", "v9")
    said = " ".join(text(out).split())
    expect(out.returncode != 0 and "On refs/tags" not in said and "The tag points at these commits, which are not on the remote yet" in said
           and "git tag -f v9 <new commit>" in said and "reset --soft" not in said and "push -f" not in said, "a tag: " + said[-700:])
    # A project with the kit and no backlog yet: the trailer check runs before that early exit.
    r.g(repo, "checkout", "-q", "main")
    r.g(repo, "rm", "-q", ".uak/TASKS.md")
    expect(commit(r, repo, "no backlog yet\n").returncode == 0, "commit")
    expect(push(r, repo, "origin", "main").returncode == 0, "a clean push without a backlog")
    expect(commit(r, repo, "fresh\n\n" + SESSION + "\n", "--no-verify").returncode == 0, "commit")
    out = push(r, repo, "origin", "main", env={"UAK_DIRECT_MAIN": ""})
    expect(out.returncode != 0 and SESSION in text(out), "no .uak/TASKS.md, still checked: " + text(out)[-400:])
    return "true for a branch, a tag and a fresh install"


def an_ai_coauthor_line_is_refused_at_commit(r):
    repo, _ = project(r, "c-refuse")
    before = head(r, repo)
    out = commit(r, repo, "feat: a change\n\nBody text.\n\n" + AI + "\n")
    expect(out.returncode != 0 and "line 5: " + AI in text(out), "refused, naming the line and its number: " + text(out)[-500:])
    expect("Remove the line and commit again" in text(out) and "UAK_KEEP_AI_LINE=1" in text(out), "says how to commit without it: " + text(out)[-500:])
    expect(head(r, repo) == before, "no commit was made")
    said = " ".join(text(out).split())
    expect("turn its attribution off in the tool's settings" in said and "\"attribution\" in .claude/settings.json" in said
           and "this hook refuses it then too" in said, "names the setting the kit installs, true for other tools: " + said[-600:])
    out = commit(r, repo, "feat: a change\r\n\r\n" + MUST_REFUSE[3] + "\r\n", change=False)
    expect(out.returncode != 0 and "line 3: " + MUST_REFUSE[3] in text(out), "a CRLF message is read: " + text(out)[-300:])
    # --amend cannot add it either.
    ok = commit(r, repo, "feat: a change\n", change=False)
    expect(ok.returncode == 0, "the same change without the line commits: " + text(ok)[-300:])
    out = commit(r, repo, "feat: a change\n\n" + MUST_REFUSE[15] + "\n", "--amend", change=False)
    expect(out.returncode != 0 and MUST_REFUSE[15] in text(out), "amend refused: " + text(out)[-300:])
    # A task worktree made by `wt new` runs the same hooks (core.hooksPath is shared and resolved in the worktree).
    f = r.fixture("c-wt", paths={"HACK-001": "src/one.txt"}, count=1)
    env = {"UAK_AGENT": "", "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_NOW": "1000100"}
    out = r.run([r.bash, ".uak/bin/wt", "new", "HACK-001", "--agent", "c-a"], cwd=f.clones[0], env=env, allowed=None)
    m = re.search(r"WT_READY: .* worktree (.+)$", text(out), re.M)
    expect(out.returncode == 0 and m, "wt new: " + text(out)[-500:])
    wt = Path(m.group(1).strip())
    tip = head(r, wt)
    out = commit(r, wt, "HACK-001: work\n\n" + AI + "\n", env={"UAK_AGENT": "c-a"})
    expect(out.returncode != 0 and "line 3: " + AI in text(out) and head(r, wt) == tip, "refused in the task worktree: " + text(out)[-400:])
    ok = commit(r, wt, "HACK-001: work\n\n" + MUST_PASS[0] + "\n", env={"UAK_AGENT": "c-a"}, change=False)
    expect(ok.returncode == 0, "a human co-author commits there: " + text(ok)[-300:])
    return "refused"


def a_human_coauthor_passes(r):
    repo, _ = project(r, "c-human")
    out = commit(r, repo, "feat: pair work\n\nDone with Ana.\n\n" + "\n".join(MUST_PASS[:10]) + "\n")
    expect(out.returncode == 0, "human co-authors and sign-offs commit: " + text(out)[-400:])
    out = commit(r, repo, "docs: how to use Claude Code\n\n" + MUST_PASS[11] + "\n")
    expect(out.returncode == 0, "Claude Code as a topic, the rule quoted in prose: " + text(out)[-400:])
    # Comment lines and everything under the scissors line (a `commit -v` diff whose context holds the line) are not
    # the message. The file below already holds an AI line, so its diff shows it as a context line.
    put(repo / "notes.txt", "one\n" + AI + "\nthree\n")
    r.g(repo, "add", "notes.txt")
    r.g(repo, "commit", "-q", "-m", "notes")
    put(repo / "notes.txt", "one changed\n" + AI + "\nthree changed\n")
    r.g(repo, "add", "notes.txt")
    msg = put(r.scratch / "msgs" / "verbose.txt", "edit the notes\n\n# " + AI + "\n")
    out = r.run([r.git, "commit", "-q", "-v", "-e", "-F", str(msg)], cwd=repo, env={"GIT_EDITOR": "true"}, allowed=None)
    expect(out.returncode == 0, "comments and the verbose diff are not read: " + text(out)[-400:])
    body = r.g(repo, "log", "-1", "--format=%B").stdout
    expect("anthropic" not in body, "git stripped the comment: %r" % body)
    out = r.run([r.git, "commit", "-q", "--allow-empty", "--allow-empty-message", "-m", ""], cwd=repo, allowed=None)
    expect(out.returncode == 0, "an empty message is not ours to refuse: " + text(out)[-300:])
    # The hook is on: the same people next to one AI line, and only that line is named.
    out = commit(r, repo, "feat: pair work\n\n" + "\n".join(MUST_PASS[:3]) + "\n" + MUST_REFUSE[3] + "\n")
    named = [l for l in text(out).splitlines() if re.search(r"line \d+: ", l)]
    expect(out.returncode != 0 and len(named) == 1 and "line 6: " + MUST_REFUSE[3] in named[0], "only the AI line is named: " + text(out)[-400:])
    return "passes"


def ordinary_git_operations_pass(r):
    """merge, merge --squash, revert, cherry-pick, rebase, fixup/autosquash: none breaks, also over an old commit that
    carries a line (made before the kit, --no-verify here)."""
    repo, _ = project(r, "c-ops")
    r.g(repo, "checkout", "-q", "-b", "side")
    old = commit(r, repo, "side: before the kit\n\n" + AI + "\n", "--no-verify")
    expect(old.returncode == 0, "setup")
    expect(commit(r, repo, "side: more\n").returncode == 0, "side commit")
    r.g(repo, "checkout", "-q", "main")
    expect(commit(r, repo, "main: work\n").returncode == 0, "main commit")
    premerge = head(r, repo)
    out = r.run([r.git, "merge", "-q", "--no-ff", "--no-edit", "side"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a merge of a branch with an old line: " + text(out)[-300:])
    out = r.run([r.git, "revert", "--no-edit", "side~1"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a revert of the old commit (its message keeps the subject only): " + text(out)[-300:])
    out = r.run([r.git, "revert", "--no-edit", "HEAD"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a revert of the revert: " + text(out)[-300:])
    r.g(repo, "checkout", "-q", "-b", "picks", premerge)
    out = r.run([r.git, "cherry-pick", "side"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a cherry-pick: " + text(out)[-300:])
    # A squash quotes every message it squashes: an old line there is named, and a message of one's own commits.
    r.g(repo, "checkout", "-q", "-b", "squashed", premerge)
    r.g(repo, "merge", "--squash", "-q", "side")
    out = r.run([r.git, "commit", "-q", "--no-edit"], cwd=repo, allowed=None)
    expect(out.returncode != 0 and AI in text(out), "the squash message quotes the old line, named: " + text(out)[-400:])
    out = r.run([r.git, "commit", "-q", "-m", "side, squashed"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "the squash with its own message: " + text(out)[-300:])
    # rebase (the old commit is replayed as is: pre-push is where a rewritten commit is checked) and autosquash.
    r.g(repo, "checkout", "-q", "side")
    out = r.run([r.git, "rebase", "-q", "main"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a rebase over an old line: " + text(out)[-300:])
    expect(commit(r, repo, "side: fix\n").returncode == 0, "commit")
    put(repo / "work" / "fixup.txt", "f\n")
    r.g(repo, "add", "work/fixup.txt")
    out = r.run([r.git, "commit", "-q", "--fixup", "HEAD"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a fixup commit: " + text(out)[-300:])
    out = r.run([r.git, "rebase", "-q", "-i", "--autosquash", "HEAD~3"], cwd=repo, env={"GIT_SEQUENCE_EDITOR": "true", "GIT_EDITOR": "true"}, allowed=None)
    expect(out.returncode == 0, "autosquash: " + text(out)[-300:])
    return "unbroken"


def a_session_link_is_refused(r):
    repo, remote = project(r, "c-session")
    out = commit(r, repo, "feat: x\n\n" + SESSION + "\n")
    expect(out.returncode != 0 and "line 3: " + SESSION in text(out), "refused at commit: " + text(out)[-300:])
    out = commit(r, repo, "feat: x\n\n" + MUST_REFUSE[14] + "\n", change=False)
    expect(out.returncode != 0, "in lower case too: " + text(out)[-300:])
    ok = commit(r, repo, "feat: x\n\n" + SESSION + "\n", "--no-verify", change=False)
    expect(ok.returncode == 0, "setup: --no-verify skips commit-msg")
    before = remote_ref(r, remote, "main")
    out = push(r, repo, "origin", "main")
    expect(out.returncode != 0 and short(r, repo) in text(out) and SESSION in text(out), "refused at push: " + text(out)[-400:])
    expect(remote_ref(r, remote, "main") == before, "the remote did not move")
    return "refused"


def a_pushed_range_with_an_ai_line_is_refused(r):
    repo, remote = project(r, "c-range")
    main0 = head(r, repo)
    # A new branch (no remote ref yet): only what no remote has is read.
    r.g(repo, "checkout", "-q", "-b", "feat/a")
    expect(commit(r, repo, "a: one\n").returncode == 0, "commit")
    expect(commit(r, repo, "a: two\n\n" + MUST_REFUSE[15] + "\n", "--no-verify").returncode == 0, "commit")
    bad = short(r, repo)
    out = push(r, repo, "-u", "origin", "feat/a")
    expect(out.returncode != 0 and ("%s line 3: %s" % (bad, MUST_REFUSE[15])) in text(out), "new branch refused, naming the commit: " + text(out)[-500:])
    expect(remote_ref(r, remote, "refs/heads/feat/a") == "", "the branch was not created")
    # The same check as a command (the guard and CI call it): `range BASE HEAD`.
    out = r.run([r.bash, ".uak/bin/lib/trailers.sh", "range", main0, "feat/a"], cwd=repo, allowed=None)
    expect(out.returncode == 1 and bad in text(out) and MUST_REFUSE[15] in text(out), "range names it: " + text(out)[-300:])
    out = r.run([r.bash, ".uak/bin/lib/trailers.sh", "range", main0, "feat/a~1"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a clean range passes: " + text(out)[-300:])
    # An update of a branch the remote has.
    r.g(repo, "reset", "-q", "--soft", "HEAD~1")
    expect(commit(r, repo, "a: two\n", change=False).returncode == 0, "clean")
    expect(push(r, repo, "-u", "origin", "feat/a").returncode == 0, "clean branch pushes")
    expect(commit(r, repo, "a: three\n\n" + MUST_REFUSE[21] + "\n", "--no-verify").returncode == 0, "commit")
    out = push(r, repo, "origin", "feat/a")
    expect(out.returncode != 0 and short(r, repo) in text(out), "an update refused: " + text(out)[-300:])
    # A tag on that commit is refused too; deleting a remote branch reads nothing.
    r.g(repo, "tag", "-a", "-m", "v1", "v1", "HEAD")
    out = push(r, repo, "origin", "v1")
    expect(out.returncode != 0 and short(r, repo) in text(out), "a tag on it refused: " + text(out)[-300:])
    expect(push(r, repo, "origin", "main:refs/heads/tmp").returncode == 0, "setup tmp")
    out = push(r, repo, "origin", ":tmp")
    expect(out.returncode == 0 and remote_ref(r, remote, "refs/heads/tmp") == "", "a deletion passes: " + text(out)[-300:])
    # History the remote already has never blocks: an old commit with a line, pushed before the kit (--no-verify).
    out = push(r, repo, "--no-verify", "origin", "feat/a")
    expect(out.returncode == 0, "setup: old history on the remote")
    expect(commit(r, repo, "a: four\n").returncode == 0, "commit")
    out = push(r, repo, "origin", "feat/a")
    expect(out.returncode == 0, "a clean commit on top of old lines pushes: " + text(out)[-300:])
    # A force push sends the rewritten commits: read like any other.
    expect(commit(r, repo, "a: five\n\n" + AI + "\n", "--no-verify", "--amend", change=False).returncode == 0, "amend")
    out = push(r, repo, "--force", "origin", "feat/a")
    expect(out.returncode != 0 and AI in text(out), "a force push of a rewritten commit is read: " + text(out)[-300:])
    # A thousand commits, one of them with a line: one read of the range, not a process per commit.
    stream = []
    for i in range(1000):
        msg = ("change %d\n" % i).encode()
        if i == 700:
            msg += b"\n" + AI.encode() + b"\n"
        stream.append(b"commit refs/heads/big\ncommitter Ana <ana@example.com> %d +0000\ndata %d\n%s\n" % (1700000000 + i, len(msg), msg))
        if i == 0:
            stream.append(b"from " + main0.encode() + b"\n")
    feed = put(r.scratch / "msgs" / "big.fi", b"".join(stream))
    with open(feed, "rb") as fh:
        subprocess.run([r.git, "fast-import", "--quiet"], cwd=repo, env=r.env, stdin=fh, check=True, capture_output=True)
    started = time.monotonic()
    out = push(r, repo, "origin", "big")
    spent = time.monotonic() - started
    expect(out.returncode != 0 and short(r, repo, "big~299") in text(out), "the 701st of 1000 named: " + text(out)[-300:])
    expect(spent < 30, "a push of 1000 commits is read in %.1fs" % spent)
    expect(push(r, repo, "--no-verify", "origin", "big").returncode == 0, "setup: those 1000 on the remote")
    r.g(repo, "checkout", "-q", "big")
    expect(commit(r, repo, "big: next\n").returncode == 0, "commit")
    started = time.monotonic()
    out = push(r, repo, "origin", "big")
    again = time.monotonic() - started
    expect(out.returncode == 0, "the remote's history is not read again: " + text(out)[-300:])
    return "refused; 1000 commits in %.1fs, the next push in %.1fs" % (spent, again)


def a_direct_main_push_is_still_checked(r):
    f = with_hook(r, "c-direct", count=1)
    clone = f.clones[0]
    before = remote_ref(r, f.remote, "main")
    put(clone / "hotfix.txt", "fix\n")
    r.g(clone, "add", "hotfix.txt")
    msg = put(r.scratch / "msgs" / "direct.txt", "hotfix\n\n" + AI + "\n")
    out = r.run([r.git, "commit", "-q", "--no-verify", "-F", str(msg)], cwd=clone, env={"UAK_DIRECT_MAIN": "1"}, allowed=None)
    expect(out.returncode == 0, "setup: " + text(out)[-300:])
    bad = short(r, clone)
    for label, env in (("UAK_DIRECT_MAIN=1", {"UAK_DIRECT_MAIN": "1"}),
                       ("no identity", {"UAK_DIRECT_MAIN": ""}),
                       ("a human who says so", {"UAK_HUMAN": "ana", "UAK_AGENT": "", "UAK_DIRECT_MAIN": ""})):
        out = push(r, clone, "origin", "main", env=env)
        expect(out.returncode != 0 and bad in text(out) and AI in text(out), label + " is checked: " + text(out)[-400:])
        expect(remote_ref(r, f.remote, "main") == before, label + ": the remote did not move")
    # An agent's push of a branch: the trailer is named, not the guard's branch rule.
    out = push(r, clone, "origin", "HEAD:refs/heads/feat/c-one", env={"UAK_AGENT": "agent-1", "UAK_DIRECT_MAIN": ""})
    expect(out.returncode != 0 and AI in text(out) and remote_ref(r, f.remote, "refs/heads/feat/c-one") == "", "an agent's branch push: " + text(out)[-400:])
    # Without the line, the human's hotfix goes as before (and the agent's push to main is still the guard's).
    out = r.run([r.git, "commit", "-q", "--amend", "--no-verify", "-m", "hotfix"], cwd=clone, env={"UAK_DIRECT_MAIN": "1"}, allowed=None)
    expect(out.returncode == 0, "amend")
    out = push(r, clone, "origin", "main", env={"UAK_AGENT": "agent-1", "UAK_DIRECT_MAIN": ""})
    expect(out.returncode != 0 and "a push to main skips the merge gate" in text(out), "the guard's refusal is unchanged: " + text(out)[-300:])
    out = push(r, clone, "origin", "main", env={"UAK_DIRECT_MAIN": "1"})
    expect(out.returncode == 0 and remote_ref(r, f.remote, "main") == head(r, clone), "the clean hotfix pushes: " + text(out)[-300:])
    return "checked"


def the_refusal_needs_no_force_push(r):
    repo, remote = project(r, "c-way-out")
    r.g(repo, "checkout", "-q", "-b", "feat/b")
    expect(commit(r, repo, "b: one\n").returncode == 0, "commit")
    expect(push(r, repo, "-u", "origin", "feat/b").returncode == 0, "the branch is on the remote")
    expect(commit(r, repo, "b: two\n\n" + AI + "\n", "--no-verify").returncode == 0, "commit")
    expect(commit(r, repo, "b: three\n").returncode == 0, "commit")
    for branch, setup in (("feat/b", None), ("feat/c", "main")):
        if setup:
            r.g(repo, "checkout", "-q", "-b", branch, setup)
            expect(commit(r, repo, "c: one\n\n" + MUST_REFUSE[18] + "\n", "--no-verify").returncode == 0, "commit")
        out = push(r, repo, "origin", branch)
        said = text(out)
        expect(out.returncode != 0, branch + " refused: " + said[-300:])
        expect("--force" not in said and "push -f" not in said and "needs no force-push" in said, "no force-push in the way out: " + said[-600:])
        m = re.search(r"git reset --soft (\S+) && git commit", said)
        expect(m and "git rebase" not in said and ("git commit --amend " if setup else "git filter-branch ") in said, "the way out names its base and rebases nothing: " + said[-600:])
        r.g(repo, "reset", "-q", "--soft", m.group(1))
        expect(r.run([r.git, "commit", "-q", "-m", branch + ": the work"], cwd=repo, allowed=None).returncode == 0, "one clean commit")
        out = push(r, repo, "origin", branch)
        expect(out.returncode == 0 and remote_ref(r, remote, "refs/heads/" + branch) == head(r, repo), branch + " pushes without force: " + text(out)[-300:])
        log = r.g(remote, "log", "--format=%B", "refs/heads/" + branch).stdout
        expect("anthropic" not in log and "Devin" not in log, "and the remote has no line")
    return "no force"


def the_escape_is_explicit_and_logged(r):
    repo, remote = project(r, "c-keep")
    for value in ("", "yes", "true"):
        out = commit(r, repo, "feat: x\n\n" + AI + "\n", env={"UAK_KEEP_AI_LINE": value})
        expect(out.returncode != 0, "UAK_KEEP_AI_LINE=%r is not the escape" % value)
    out = commit(r, repo, "feat: x\n\n" + AI + "\n", env={"UAK_KEEP_AI_LINE": "1", "UAK_HUMAN": "ana"})
    expect(out.returncode == 0 and "UAK_KEEP_AI_LINE" in text(out), "kept on purpose, and said: " + text(out)[-300:])
    out = push(r, repo, "origin", "main")
    expect(out.returncode != 0, "the push still asks")
    out = push(r, repo, "origin", "main", env={"UAK_KEEP_AI_LINE": "1", "UAK_HUMAN": "ana"})
    expect(out.returncode == 0, "and passes on purpose: " + text(out)[-300:])
    common = r.g(repo, "rev-parse", "--git-common-dir").stdout.strip()
    log = (repo / common / "uak-ai-line.log").read_text(encoding="utf-8")
    expect(log.count(AI) == 2 and " commit " in log and " push " in log and "ana" in log, "both are logged: %r" % log)
    return "logged"


def only_the_bots_of_ai_tools_are_refused(r):
    """A Dependabot branch rebased by hand and pushed (its commits sign off as dependabot[bot]) goes through, and so do
    renovate, github-actions and a release bot; claude[bot] or cursor[bot] in the same place are refused."""
    repo, remote = project(r, "c-bots")
    r.g(repo, "checkout", "-q", "-b", "dependabot/npm/left-pad-2")
    for i, line in enumerate(OTHER_BOTS[:7]):
        out = commit(r, repo, "build(deps): bump %d\n\n%s\n" % (i, line))
        expect(out.returncode == 0, "%r commits: %s" % (line, text(out)[-300:]))
    r.g(repo, "rebase", "-q", "main")
    out = push(r, repo, "-u", "origin", "dependabot/npm/left-pad-2")
    expect(out.returncode == 0 and remote_ref(r, remote, "refs/heads/dependabot/npm/left-pad-2") == head(r, repo), "the bots' branch pushes: " + text(out)[-300:])
    for line in (AI_BOTS[0], AI_BOTS[2], AI_BOTS[6]):
        out = commit(r, repo, "feat: by a bot\n\n" + line + "\n")
        expect(out.returncode != 0 and "line 3: " + line in text(out), "%r refused at commit: %s" % (line, text(out)[-300:]))
        expect(commit(r, repo, "feat: by a bot\n\n" + line + "\n", "--no-verify", change=False).returncode == 0, "setup")
        bad = short(r, repo)
        out = push(r, repo, "origin", "dependabot/npm/left-pad-2")
        expect(out.returncode != 0 and ("%s line 3: %s" % (bad, line)) in text(out), "%r refused at push: %s" % (line, text(out)[-300:]))
        r.g(repo, "reset", "-q", "--soft", "HEAD~1")
    return "%d AI bots refused, %d other bots pass" % (len(AI_BOTS), len(OTHER_BOTS))


def a_replayed_line_is_refused_at_push(r):
    """git 2.34 runs commit-msg neither for cherry-pick nor for revert (even revert -e) nor for a rebase pick: pre-push is
    what reads the commits they make. Each case is pushed and must be refused, naming the new commit."""
    repo, remote = project(r, "c-replay")
    r.g(repo, "checkout", "-q", "-b", "old")
    expect(commit(r, repo, "old: before the kit\n\n" + AI + "\n", "--no-verify").returncode == 0, "setup")
    expect(push(r, repo, "--no-verify", "-u", "origin", "old").returncode == 0, "setup: the old line is on the remote")
    r.g(repo, "checkout", "-q", "main")
    expect(commit(r, repo, "main: work\n").returncode == 0, "commit")
    expect(push(r, repo, "origin", "main").returncode == 0, "main pushes")
    seen = []
    empty = r.scratch / "no-hooks"
    empty.mkdir(exist_ok=True)

    def replay(label, args, env=None):
        out = r.run([r.git, *args], cwd=repo, env=env, allowed=None)
        if out.returncode != 0:
            # A newer git ran commit-msg here and refused: that is the first look; replay without it for the second.
            expect(AI in text(out), label + ": failed for another reason: " + text(out)[-300:])
            seen.append(label + " stopped by commit-msg")
            for abort in (["cherry-pick", "--abort"], ["revert", "--abort"], ["rebase", "--abort"]):
                r.run([r.git, *abort], cwd=repo, allowed=None)
            out = r.run([r.git, "-c", "core.hooksPath=" + str(empty), *args], cwd=repo, env=env, allowed=None)
            expect(out.returncode == 0, label + " without hooks: " + text(out)[-300:])
        else:
            seen.append(label + " not read by commit-msg")
        expect(AI in r.g(repo, "log", "-1", "--format=%B").stdout, label + ": the new commit carries the line")

    replay("cherry-pick", ["cherry-pick", "old"])
    bad = short(r, repo)
    out = push(r, repo, "origin", "main")
    expect(out.returncode != 0 and ("%s line 3: %s" % (bad, AI)) in text(out), "a cherry-pick is refused at push: " + text(out)[-400:])
    r.g(repo, "reset", "-q", "--keep", "HEAD~1")  # dropped: a rebase of old below must still have its commit to replay
    # revert -e: the editor appends the line (a shell command, as git runs GIT_EDITOR).
    editor = "printf '\\n%s\\n' '" + AI + "' >>"
    replay("revert -e", ["revert", "-e", "HEAD"], env={"GIT_EDITOR": editor})
    bad = short(r, repo)
    out = push(r, repo, "origin", "main")
    expect(out.returncode != 0 and bad in text(out) and AI in text(out), "a revert is refused at push: " + text(out)[-400:])
    r.g(repo, "reset", "-q", "--keep", "HEAD~1")
    # A rebase replays the old commit as a new one: pushed under a new name, it is read.
    r.g(repo, "checkout", "-q", "-b", "replay", "old")
    replay("rebase", ["rebase", "-q", "main"])
    bad = short(r, repo)
    out = push(r, repo, "origin", "replay")
    expect(out.returncode != 0 and ("%s line 3: %s" % (bad, AI)) in text(out), "a rebased commit is refused at push: " + text(out)[-400:])
    expect(remote_ref(r, remote, "refs/heads/replay") == "", "the branch was not created")
    return "; ".join(seen)


TESTS = [the_table_of_lines_is_held, the_table_is_held_at_push, what_is_shown_is_cleaned, the_printout_is_capped,
         a_trailer_line_is_refused_wherever_it_is, the_way_out_is_true_for_each_ref, an_ai_coauthor_line_is_refused_at_commit, a_human_coauthor_passes,
         ordinary_git_operations_pass, a_session_link_is_refused, a_pushed_range_with_an_ai_line_is_refused,
         a_direct_main_push_is_still_checked, the_refusal_needs_no_force_push, the_escape_is_explicit_and_logged,
         only_the_bots_of_ai_tools_are_refused, a_replayed_line_is_refused_at_push]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-trailers-") as tmp:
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
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("COMMIT_MSG_TRAILERS_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
