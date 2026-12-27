#!/usr/bin/env python3
"""UAK-352: the commits of `bb flush` and `tokens --publish` on claims name the checkout's person.
Why (Devin, v6.13, 2026-12-15): both signed them with the agent's name and uak@localhost, while every claims
transaction (lib/tx.sh remote_setup) takes the checkout's user.name and user.email, so a project that requires commits
only in the human's name had to export GIT_AUTHOR_* and GIT_COMMITTER_*. They now read the identity the same way, with
the same fallback. A real identity would also let commit.gpgsign pick the person's key and ask for its passphrase from
a background hook, so these two commits are never signed.
Real Git, a local bare remote, a HOME of its own per case and no GIT_* of the machine: no global config is touched."""
import argparse
import copy
import os
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_tokens_coverage import remove_tree, spend, tokens

LINE = "2026-11-10T10:00Z | agent | kit | error | uak claim | boom | - | - | - | v6.4\n"
AGENT = "agent-1"
STATE = {}


def project(r):
    """One throwaway project for every case: a clone, its bare remote and transcripts to publish."""
    if "f" not in STATE:
        STATE["f"] = r.fixture("signer", count=1)
        STATE["cfg"] = spend(r, STATE["f"], "signer", 800000, 100000)
    return STATE["f"], STATE["cfg"]


def person(r, case, local=None, home_config=""):
    """A runner whose Git sees only the checkout's config and the config file of a HOME made for this case."""
    f, cfg = project(r)
    clone = f.clones[0]
    for key in ("user.name", "user.email"):
        r.g(clone, "config", "--unset-all", key, allowed=(0, 5))
    for key, value in zip(("user.name", "user.email"), local or ()):
        r.g(clone, "config", key, value)
    home = r.scratch / ("home-" + case)
    home.mkdir()
    (home / ".gitconfig").write_text(home_config, encoding="utf-8")
    mine = copy.copy(r)
    mine.env = {k: v for k, v in r.env.items() if not k.startswith("GIT_") and k != "EMAIL"}
    mine.env.update({"HOME": str(home), "XDG_CONFIG_HOME": str(home / "xdg"),
                     "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"})
    return mine, f, cfg


def signers(r, f):
    """Author and committer of the newest commit on the remote's claims, or why there is none."""
    shown = r.run([r.git, "log", "-1", "--format=%an <%ae>|%cn <%ce>", "refs/heads/claims-box"], cwd=f.remote, allowed=None)
    return shown.stdout.strip().split("|") if shown.returncode == 0 else ["no commit reached claims"]


def fresh_claims(r, f):
    r.g(f.remote, "update-ref", "-d", "refs/heads/claims-box")


def flush(r, f, **env):
    fresh_claims(r, f)
    common = Path(r.g(f.clones[0], "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
    (common / "uak-blackbox.pending").write_text(LINE, encoding="utf-8")
    out = r.run([r.bash, ".uak/bin/bb", "flush"], cwd=f.clones[0], allowed=None, timeout=90,
                env={"UAK_AGENT": AGENT, "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_BLACKBOX": "", **env})
    return out, signers(r, f)


def publish(r, f, cfg, **env):
    fresh_claims(r, f)
    out = tokens(r, f, cfg, "--publish", **env)
    return out, signers(r, f)


def both(r, f, cfg, who, **env):
    for label, (out, got) in (("bb flush", flush(r, f, **env)), ("tokens --publish", publish(r, f, cfg, **env))):
        expect(got == [who, who], "%s: author and committer must be %s, got %s\n%s" % (label, who, got, out.stdout + out.stderr))


def bb_flush_signs_as_the_checkout(r):
    mine, f, _ = person(r, "bb", local=("Ada Checkout", "ada@example.invalid"))
    out, got = flush(mine, f)
    expect(got == ["Ada Checkout <ada@example.invalid>"] * 2, "bb flush signed as %s\n%s" % (got, out.stdout + out.stderr))
    return "checkout"


def tokens_publish_signs_as_the_checkout(r):
    mine, f, cfg = person(r, "tokens", local=("Ada Checkout", "ada@example.invalid"))
    out, got = publish(mine, f, cfg)
    expect(got == ["Ada Checkout <ada@example.invalid>"] * 2, "tokens signed as %s\n%s" % (got, out.stdout + out.stderr))
    return "checkout"


def no_identity_falls_back_to_the_agent(r):
    mine, f, cfg = person(r, "none")
    both(mine, f, cfg, AGENT + " <uak@localhost>")
    both(mine, f, cfg, "uak <uak@localhost>", UAK_AGENT="")
    # An empty value is no identity either.
    mine, f, cfg = person(r, "empty", local=("", ""))
    both(mine, f, cfg, AGENT + " <uak@localhost>")
    return "agent, then uak"


def an_identity_only_in_the_global_config_is_used(r):
    mine, f, cfg = person(r, "global", home_config="[user]\n\tname = Grace Global\n\temail = grace@example.invalid\n")
    both(mine, f, cfg, "Grace Global <grace@example.invalid>")
    return "global"


def a_quote_and_an_accent_arrive_whole(r):
    mine, f, cfg = person(r, "quote", local=("Jos\u00e9 \"Pepe\" O'Brien", "jos\u00e9.o'brien@example.invalid"))
    both(mine, f, cfg, "Jos\u00e9 \"Pepe\" O'Brien <jos\u00e9.o'brien@example.invalid>")
    return "whole"


def the_environment_still_wins(r):
    mine, f, cfg = person(r, "env", local=("Ada Checkout", "ada@example.invalid"))
    env = {"GIT_AUTHOR_NAME": "Env Author", "GIT_AUTHOR_EMAIL": "author@example.invalid",
           "GIT_COMMITTER_NAME": "Env Committer", "GIT_COMMITTER_EMAIL": "committer@example.invalid"}
    want = ["Env Author <author@example.invalid>", "Env Committer <committer@example.invalid>"]
    for label, (out, got) in (("bb flush", flush(mine, f, **env)), ("tokens --publish", publish(mine, f, cfg, **env))):
        expect(got == want, "%s: GIT_AUTHOR_* and GIT_COMMITTER_* win, got %s\n%s" % (label, got, out.stdout + out.stderr))
    return "environment"


def commit_signing_is_never_started(r):
    mine, f, cfg = person(r, "gpg", local=("Ada Checkout", "ada@example.invalid"))
    home = Path(mine.env["HOME"])
    asked = home / "asked-to-sign"
    # Stands for gpg asking for a passphrase: it records that it was started and signs nothing.
    stub = home / "gpg-stub.sh"
    stub.write_bytes(('#!/bin/sh\n: > "%s"\nexit 1\n' % asked.as_posix()).encode("utf-8"))
    os.chmod(stub, 0o755)
    (home / ".gitconfig").write_text("[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = %s\n" % stub.as_posix(), encoding="utf-8")
    both(mine, f, cfg, "Ada Checkout <ada@example.invalid>")
    expect(not asked.exists(), "the signing program was started by a publish")
    return "not signed"


TESTS = [bb_flush_signs_as_the_checkout, tokens_publish_signs_as_the_checkout, no_identity_falls_back_to_the_agent,
         an_identity_only_in_the_global_config_is_used, a_quote_and_an_accent_arrive_whole, the_environment_still_wins,
         commit_signing_is_never_started]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    tmp = tempfile.mkdtemp(prefix="uak-signer-")
    failed = 0
    try:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            try:
                print("PASS %s (%s, %.2fs)" % (test.__name__, test(runner), time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, ascii(str(exc)[:1500])))
    finally:
        remove_tree(tmp)
    print("CLAIMS_SIGNER_IDENTITY_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
