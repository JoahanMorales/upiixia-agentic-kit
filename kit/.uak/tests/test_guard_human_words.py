#!/usr/bin/env python3
"""UAK-295: the guard's question before a human-only command is true and complete, and an agent cannot set the two
variables that let the kit's hooks wave a commit or a push through.
(1) UAK_HUMAN: the question lists `land` (UAK-276: `uak land`, a human's merge) in the same sentence as the others.
(2) UAK_KEEP_AI_LINE=1 makes the commit-msg and pre-push hooks keep a line that names an AI tool (UAK-247); a command
    that sets it is the human's, as one that sets UAK_HUMAN is: asked in Claude Code, refused where nobody can be asked.
(3) UAK_DIRECT_MAIN=1 lets a commit on the base branch and a push to it past pre-commit and pre-push (found by the author
    of UAK-265 on 2026-12-04: `UAK_DIRECT_MAIN=1 git push` passed the guard); the same rule.
A command that only names a variable (a search, an echo) passes. The guard reads the forms of `assigns`: a prefix,
`env NAME=1 …`, `export`, `declare -x`, inside `bash -c`, in ( ) and after `&&`.
Every command goes through `guard bash HARNESS` with a JSON payload on stdin from a file (Git Bash expands arguments a
native program passes). The AI line of one row is built from pieces here."""
import argparse
import itertools
import json
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

BLOCK, ASK, ALLOW = 2, 3, 0
TAIL = " Run it only if the human asked for exactly this."
HUMAN = ("UAK_HUMAN is human authority (plan, allow, retire, register-reviewer, land, handover of another agent's task, "
         "a human integrate).")
CANNOT = "This harness cannot ask the human, so the human runs it in their own terminal."
# A line UAK-247's list refuses, built at run time (never one literal in a file of the kit).
AI = "Co-" + "Authored-By: Claude <noreply" + "@" + "anthropic.com>"
CALLS = itertools.count()


def repo(r, name):
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q")
    return d


def hook(r, d, cmd, harness="claude"):
    """guard bash HARNESS, the payload on stdin from a file. Returns (verdict, text): ASK with the question's reason
    (Claude Code's JSON, parsed), BLOCK with stderr, ALLOW with stdout."""
    n = next(CALLS)
    src = r.scratch / ("p295-%d.json" % n)
    src.write_bytes(json.dumps({"session_id": "uak295", "tool_name": "Bash", "tool_input": {"command": cmd}}).encode("utf-8"))
    script = 'exec < "$1"; shift; exec "$@"'
    guard = str(r.package / ".uak" / "bin" / "guard")
    out = r.run([r.bash, "-c", script, "_", src.as_posix(), r.bash, guard, "bash", harness], cwd=d, allowed=None)
    if out.returncode == 0 and out.stdout.strip():
        body = json.loads(out.stdout)["hookSpecificOutput"]
        expect(body["permissionDecision"] == "ask", "%r: %s" % (cmd, out.stdout))
        return ASK, body["permissionDecisionReason"]
    return out.returncode, out.stderr if out.returncode else out.stdout


def expect_all(r, d, cases):
    seen = []
    for cmd, want in cases:
        got, text = hook(r, d, cmd)
        expect(got == want, "%r: expected %d, got %d (%s)" % (cmd, want, got, text.strip()[-300:]))
        seen.append((cmd, got, text))
    return seen


def the_human_question_names_land(r):
    d = repo(r, "g295-land")
    got, text = hook(r, d, "UAK_HUMAN=ana bash .uak/bin/uak land UAK-1 --reason ok")
    expect(got == ASK, "UAK_HUMAN land: expected a question, got %d (%s)" % (got, text))
    expect(text == "UAK_GUARD: " + HUMAN + TAIL, "the question is not the one sentence that lists land:\n%s" % text)
    # The command the sentence names exists in the package, and it is the human's.
    rows = [line for line in (r.package / ".uak" / "bin" / "lib" / "commands.tsv").read_text(encoding="utf-8").splitlines()
            if line.startswith("land\t")]
    expect(len(rows) == 1 and "UAK_HUMAN" in rows[0], "no `uak land` row for the human in commands.tsv: %r" % rows)
    # A harness that cannot ask: refused, with the same reason.
    got, text = hook(r, d, "UAK_HUMAN=ana bash .uak/bin/uak land UAK-1 --reason ok", harness="codex")
    expect(got == BLOCK and HUMAN in text and CANNOT in text, "codex: %d %s" % (got, text))
    return "land, one sentence"


def keep_reason(cmd, text):
    expect(text.startswith("UAK_GUARD: ") and text.endswith(TAIL), "%r: %s" % (cmd, text))
    expect("UAK_KEEP_AI_LINE=1" in text and "names an AI tool" in text, "%r: the question does not say what the variable does: %s" % (cmd, text))


def an_agent_setting_keep_ai_line_is_asked(r):
    d = repo(r, "g295-keep")
    asked = [
        "UAK_KEEP_AI_LINE=1 git commit -m fix",
        "UAK_KEEP_AI_LINE=1 git push origin feat/x",
        "A=1 UAK_KEEP_AI_LINE=1 git commit -m fix",
        "env UAK_KEEP_AI_LINE=1 git commit -m fix",
        "env -i UAK_KEEP_AI_LINE=1 git commit --amend --no-edit",
        "export UAK_KEEP_AI_LINE=1",
        "UAK_KEEP_AI_LINE=1; export UAK_KEEP_AI_LINE",
        "declare -x UAK_KEEP_AI_LINE=1",
        "bash -c 'UAK_KEEP_AI_LINE=1 git commit -m fix'",
        "cd sub && UAK_KEEP_AI_LINE=1 gh pr create --title t --body b",
        "(UAK_KEEP_AI_LINE=1 git commit -F msg.txt)",
        # A backslash only keeps the next character: the shell's env and export get the name whole.
        "env UAK_KEEP_AI_\\LINE=1 git commit -m fix",
        "export U\\AK_KEEP_AI_LINE=1",
    ]
    for cmd, _got, text in expect_all(r, d, [(c, ASK) for c in asked]):
        keep_reason(cmd, text)
        expect("UAK_HUMAN" not in text, "%r: the question names UAK_HUMAN, which the command does not set: %s" % (cmd, text))
    # The line itself, in the command, is refused before any question (UAK-248), with the variable or without it.
    expect_all(r, d, [("UAK_KEEP_AI_LINE=1 git commit -m '%s'" % AI, BLOCK)])
    # Both variables: one question, both reasons.
    got, text = hook(r, d, "UAK_HUMAN=ana UAK_KEEP_AI_LINE=1 git commit -m fix")
    expect(got == ASK and HUMAN in text, "both: %d %s" % (got, text))
    keep_reason("both", text)
    # A harness that cannot ask: refused, with the reason.
    got, text = hook(r, d, "UAK_KEEP_AI_LINE=1 git commit -m fix", harness="codex")
    expect(got == BLOCK and "UAK_KEEP_AI_LINE=1" in text and "names an AI tool" in text and CANNOT in text, "codex: %d %s" % (got, text))
    return "%d forms asked" % len(asked)


def searching_for_the_name_passes(r):
    d = repo(r, "g295-search")
    expect_all(r, d, [
        ("rg UAK_KEEP_AI_LINE", ALLOW),
        ("rg -n UAK_KEEP_AI_LINE= kit/.uak/bin", ALLOW),
        ("grep -rn 'UAK_KEEP_AI_LINE=1' kit/.githooks", ALLOW),
        ("git log --grep=UAK_KEEP_AI_LINE", ALLOW),
        ("echo UAK_KEEP_AI_LINE=1", ALLOW),
        ("git commit -m 'docs: a human sets UAK_KEEP_AI_LINE=1 on purpose'", ALLOW),
        ("git commit -m fix", ALLOW),
        ("git add a.txt && git commit -m fix && git push -u origin feat/x", ALLOW),
    ])
    return "searches and a plain commit pass"


# (command, verdict on main before UAK-295, verdict after, does it assign UAK_DIRECT_MAIN). Before was read with
# main's guard at f9ddb17 (2026-12-05).
DIRECT = [
    ("UAK_DIRECT_MAIN=1 git push", ALLOW, ASK, True),
    ("UAK_DIRECT_MAIN=1 git push origin HEAD", ALLOW, ASK, True),
    ("export UAK_DIRECT_MAIN=1", ALLOW, ASK, True),
    ("UAK_DIRECT_MAIN=1 git commit -m x", ALLOW, ASK, True),
    ("env UAK_DIRECT_MAIN=1 git push", ALLOW, ASK, True),
    ("bash -c 'UAK_DIRECT_MAIN=1 git push'", ALLOW, ASK, True),
    ('sh -c "UAK_DIRECT_MAIN=1 git push origin HEAD"', ALLOW, ASK, True),
    ("cd sub && UAK_DIRECT_MAIN=1 git push -u origin feat/x", ALLOW, ASK, True),
    ("UAK_DIRECT_MAIN=1; export UAK_DIRECT_MAIN", ALLOW, ASK, True),
    ("(UAK_DIRECT_MAIN=1 git commit -m x)", ALLOW, ASK, True),
    ("A=1 UAK_DIRECT_MAIN=1 git push", ALLOW, ASK, True),
    ("declare -x UAK_DIRECT_MAIN=1", ALLOW, ASK, True),
    # Refused before any question, as before: the push names the base, or forces.
    ("UAK_DIRECT_MAIN=1 git push origin main", BLOCK, BLOCK, True),
    ("UAK_DIRECT_MAIN=1 git push --force origin feat/x", BLOCK, BLOCK, True),
    ("echo UAK_DIRECT_MAIN", ALLOW, ALLOW, False),
    ("echo UAK_DIRECT_MAIN=1", ALLOW, ALLOW, False),
    ("grep -rn UAK_DIRECT_MAIN kit/.githooks", ALLOW, ALLOW, False),
    ("rg UAK_DIRECT_MAIN=1", ALLOW, ALLOW, False),
    ("git log --grep UAK_DIRECT_MAIN", ALLOW, ALLOW, False),
    ("git commit -m 'docs: a human sets UAK_DIRECT_MAIN=1 for a hotfix'", ALLOW, ALLOW, False),
    ("echo $UAK_DIRECT_MAIN", ALLOW, ALLOW, False),
    ("printenv UAK_DIRECT_MAIN", ALLOW, ALLOW, False),
    ("unset UAK_DIRECT_MAIN", ALLOW, ALLOW, False),
    ("cat .githooks/pre-push | grep UAK_DIRECT_MAIN", ALLOW, ALLOW, False),
    ("git push", ALLOW, ALLOW, False),
    ("git push origin HEAD", ALLOW, ALLOW, False),
    ("git commit -m x", ALLOW, ALLOW, False),
    ("git push origin main", BLOCK, BLOCK, False),
    ("git push origin $BRANCH", ASK, ASK, False),
    ("UAK_HUMAN=ana bash .uak/bin/uak plan p.md", ASK, ASK, False),
]


def an_agent_cannot_set_direct_main(r):
    expect(len(DIRECT) == 30, "the table has %d commands" % len(DIRECT))
    # Only a command that assigns the variable changes verdict.
    for cmd, before, after, sets in DIRECT:
        expect(before == after or sets, "%r changes verdict and does not assign UAK_DIRECT_MAIN" % cmd)
    d = repo(r, "g295-direct")
    for cmd, got, text in expect_all(r, d, [(c, after) for c, _b, after, _s in DIRECT]):
        sets = dict((c, s) for c, _b, _a, s in DIRECT)[cmd]
        if got == ASK and sets:
            expect(text.startswith("UAK_GUARD: ") and text.endswith(TAIL) and "UAK_DIRECT_MAIN=1" in text and "base branch" in text,
                   "%r: the question does not say what the variable does: %s" % (cmd, text))
            expect("UAK_HUMAN" not in text and "AI tool" not in text, "%r: the question names what the command does not set: %s" % (cmd, text))
        elif got == ASK:
            expect("UAK_DIRECT_MAIN" not in text, "%r: %s" % (cmd, text))
    for cmd in ("env UAK_DIRECT_M\\AIN=1 git push", "export UAK_DIRECT_\\MAIN=1"):
        got, text = hook(r, d, cmd)
        expect(got == ASK and "UAK_DIRECT_MAIN=1" in text, "%r: %d %s" % (cmd, got, text))
    # A ref the guard cannot read as well: one question says both.
    got, text = hook(r, d, "UAK_DIRECT_MAIN=1 git push origin $B")
    expect(got == ASK and "UAK_DIRECT_MAIN=1" in text and "dynamic" in text, "with a dynamic ref: %d %s" % (got, text))
    got, text = hook(r, d, "UAK_DIRECT_MAIN=1 git push", harness="codex")
    expect(got == BLOCK and "UAK_DIRECT_MAIN=1" in text and CANNOT in text, "codex: %d %s" % (got, text))
    return "30 commands, %d changed" % sum(1 for _c, b, a, _s in DIRECT if b != a)


TESTS = [the_human_question_names_land, an_agent_setting_keep_ai_line_is_asked, searching_for_the_name_passes,
         an_agent_cannot_set_direct_main]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-words-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("GUARD_HUMAN_WORDS_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
