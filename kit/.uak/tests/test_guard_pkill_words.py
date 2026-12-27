#!/usr/bin/env python3
"""UAK-468: the refusal of pkill -f and killall names no project.

Why (harvest of 2026-12-16, main 2f26f717b): its first sentence ended with the name of the project where the incident
happened, in parentheses, so every project's agents read another project's name (15 times). The incident stays in
.uak/docs/WHY.md; the rest of the sentence is main's, byte for byte. Which commands are refused did not change.

Every row goes through `guard bash claude` with a JSON payload and through `guard check`. No command is ever run."""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect, resolve_binary
from test_prompt_block_words import env, guard

WANT = ("UAK_GUARD: blocked · pkill -f/killall match by pattern and can kill your own shell or other agents' servers. "
        "Kill exact PIDs: bash .uak/bin/wt stop, or kill $(lsof -ti tcp:$UAK_PORT).\n")
REFUSED = ["pkill -f node", "pkill --full vite", "pkill -9 -f 'next dev'", "killall node", "cd app && pkill -f node"]
PASSES = ["pkill -x node", "pgrep -f node", "bash .uak/bin/wt stop"]


def pkill_refusal_names_no_project(ctx):
    wrong = []
    for cmd in REFUSED + PASSES:
        payload = json.dumps({"session_id": "s468", "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}})
        for args, sent in ((["bash", "claude"], payload), (["check", cmd], "")):
            out = subprocess.run([ctx["bash"], guard(ctx)] + args, input=sent.encode("utf-8"), capture_output=True,
                                 cwd=str(ctx["tmp"]), env=env(ctx["tmp"]), timeout=120)
            err = out.stderr.decode("utf-8", "replace")
            if cmd in PASSES:
                if out.returncode != 0 or err:
                    wrong.append("%s %r passes on main: %d %r" % (args[0], cmd, out.returncode, err[:200]))
            elif out.returncode != 2 or err != WANT:
                wrong.append("%s %r: %d %r" % (args[0], cmd, out.returncode, err[:300]))
    why = (ctx["pkg"] / ".uak/docs/WHY.md").read_text(encoding="utf-8")
    if not re.search(r"^\| No `pkill -f` \| [^|]*pattern kill", why, re.M):
        wrong.append("WHY.md no longer tells the incident")
    expect(not wrong, "; ".join(wrong[:6]))
    return "%d refused, %d pass, each through both entries" % (len(REFUSED), len(PASSES))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    ok = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-pkill-") as tmp:
        ctx = {"pkg": args.package.resolve(), "tmp": Path(tmp), "bash": resolve_binary("bash")}
        try:
            print("PASS pkill_refusal_names_no_project (%s)" % pkill_refusal_names_no_project(ctx))
        except Exception as exc:  # noqa: BLE001
            ok = False
            print("FAIL pkill_refusal_names_no_project (%s)" % str(exc)[:2500])
    print("GUARD_PKILL_WORDS_RESULT " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
