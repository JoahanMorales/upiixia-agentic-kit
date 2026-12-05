#!/usr/bin/env python3
"""UAK-294: every message that says who records a merged pull request says the condition (UAK-287).

`integrate` records a merged task for an agent only when the merged commit has a valid approval; otherwise only a human
records it, with `--reason`; a task not on the base is recorded by nobody. Review of UAK-260 (2026-12-03): three places
said "any agent" without it. Each is read here as the kit prints it, from one shared bash harness (no git, no forge).

  the_dependency_refusal_says_the_condition   check_dependencies and claim_ahead_check, a dependency in REVIEW: the agent's way needs an approval
                                              of the merged commit, the human's line with --reason follows, the first
                                              words and the code (dependency-in-review) stay
  the_human_queue_says_the_condition          rm_human_hint, with and without `land`: the same condition, `land` first
  the_registry_row_says_the_condition         the integrate row of commands.tsv and its generated row of CLI.md
Run: python3 kit/.uak/tests/test_integrate_condition_words.py [--case NAME] [--package KIT]."""
import argparse
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, expect, resolve_binary  # noqa: E402

HUMAN = 'UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate %s --reason "…"'
CONDITION = "when the merged commit has an approval"
HARNESS = r'''UAK_BIN=$1; WORK=$2; MODE=$3
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/done.sh lib/claim.sh; do . "$UAK_BIN/$l" || exit 9; done
conflict() { printf 'CODE=%s\n%s\n' "${UAK_CODE:-}" "$*"; exit 3; }
case "$MODE" in
  dep) TX=$WORK ID=HACK-002 DEPENDS=HACK-001 UAK_PROBE=1; mkdir -p "$TX/tasks"; printf 'State: REVIEW\n' > "$TX/tasks/HACK-001.md"
       check_dependencies;;
  ahead) ID=HACK-002 AHEAD_ON=HACK-001 BRANCH=feat/hack-002 BASE=main WORKTREE=$WORK/none TXROOT=$WORK TX=$WORK; mkdir -p "$TX/tasks"
       printf 'ID: HACK-002\n' > "$TX/tasks/HACK-002.md"; task_file() { printf '%s\n' "$TX/tasks/HACK-002.md"; }
       uak_cfg_var() { CFG=1; }; ahead_target() { AT_TIP=0123456789abcdef AT_BRANCH=feat/hack-001; return 0; }
       claim_ahead_check;;
  hint|land) ID=HACK-001; printf 'PR: https://github.com/org/repo/pull/7\n' > "$WORK/task.md"; task_file() { printf '%s\n' "$WORK/task.md"; }
       RM_QUEUE_REASON='Scope check failed'; RM_GEN_HINT= RM_ROW_HINT= RM_CONFLICT_WITH=
       if [ "$MODE" = land ]; then gh() { :; }; REMOTE_URL=https://github.com/org/repo.git; RM_CI_REQ=build; fi
       rm_human_hint;;
esac
'''


def run(package, work, mode):
    script = work / "harness.sh"
    script.write_text(HARNESS, encoding="utf-8")
    out = subprocess.run([resolve_binary("bash"), script.as_posix(), (package / ".uak/bin").as_posix(), work.as_posix(), mode],
                         cwd=(package / ".uak/bin").as_posix(), capture_output=True, text=True, timeout=120)
    expect(out.returncode in (0, 3), "%s: the harness ran: %s%s" % (mode, out.stdout, out.stderr))
    return out.stdout.splitlines()


def says_it(text, id_):
    """The condition, then the human's whole line with --reason, in this order."""
    expect(CONDITION in text, "the agent's way names its condition (%r): %s" % (CONDITION, text))
    expect("otherwise a human" in text and HUMAN % id_ in text, "a human's line with --reason follows: %s" % text)
    expect(text.index(CONDITION) < text.index(HUMAN % id_), "the condition comes before the human's line: %s" % text)
    expect("any agent" not in text, "no unconditional 'any agent': %s" % text)


def the_dependency_refusal_says_the_condition(package, work):
    lines = run(package, work, "dep")
    expect(lines[0] == "CODE=dependency-in-review", "the code stays: %s" % lines)
    text = lines[1]
    expect(text.startswith("HACK-002 depends on HACK-001 (REVIEW). If its PR is already merged, "), "the first words stay: %s" % text)
    says_it(text, "HACK-001")
    expect(text.endswith("do not retry the claim: take other work, or wait once: uak wait HACK-001 --for integrated"),
           "the advice for a PR not merged stays: %s" % text)
    ahead = run(package, work, "ahead")
    expect(ahead[0] == "CODE=ahead-base" and ahead[1].startswith("HACK-002 depends on HACK-001 (REVIEW, not merged): it can start now"),
           "the ahead-base code and first words stay: %s" % ahead)
    expect(ahead[1].endswith("(it makes the branch from that commit). If HACK-001's PR is already merged, an agent can run: uak integrate HACK-001 "
                             + CONDITION[:0] + 'when the merged commit has an approval; otherwise a human records it: ' + HUMAN % "HACK-001" + "."),
           "ahead-base says the condition: %s" % ahead)
    says_it(ahead[1], "HACK-001")
    return "ok"


def the_human_queue_says_the_condition(package, work):
    plain = run(package, work, "hint")
    expect(len(plain) == 1 and plain[0].startswith("HUMAN: review the reason; if the PR is fine, merge "), "main's first words: %s" % plain)
    expect("on the forge, then record it: " in plain[0], "it says what is recorded: %s" % plain)
    says_it(plain[0], "HACK-001")
    land = run(package, work, "land")
    expect(len(land) == 2 and "uak land HACK-001 --reason" in land[0] and land[0].startswith(
        "HUMAN: review the reason; if the PR is fine, one command merges it"), "the land line stays first: %s" % land)
    expect(land[1].startswith("HUMAN: by hand instead, merge https://github.com/org/repo/pull/7 on the forge, then record it: "),
           "the by-hand line: %s" % land)
    says_it(land[1], "HACK-001")
    return "ok"


def the_registry_row_says_the_condition(package, work):
    tsv = [l for l in (package / ".uak/bin/lib/commands.tsv").read_text(encoding="utf-8").splitlines() if l.startswith("integrate\t")]
    expect(len(tsv) == 1, "one integrate row: %s" % tsv)
    usage = tsv[0].split("\t")[5]
    cli = [l for l in (package / ".uak/docs/CLI.md").read_text(encoding="utf-8").splitlines() if l.startswith("| `integrate` |")]
    expect(len(cli) == 1 and usage.replace("`", "'") in cli[0], "CLI.md has the row of the registry: %s" % cli)
    expect(usage.startswith("integrate ID"), "the usage starts with the command: %s" % usage)
    expect("an agent records" in usage and "when the merged commit has an approval" in usage, "the agent's condition: %s" % usage)
    expect("otherwise a human" in usage and "--reason" in usage, "the human's way: %s" % usage)
    expect("any agent" not in usage and "approved SHA is already in main" not in usage, "the old sentence is gone: %s" % usage)
    return "ok"


TESTS = [the_dependency_refusal_says_the_condition, the_human_queue_says_the_condition, the_registry_row_says_the_condition]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-condition-words-") as tmp:
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            work = Path(tmp) / test.__name__
            work.mkdir()
            try:
                print("PASS %s (%s, %.2fs)" % (test.__name__, test(args.package.resolve(), work), time.monotonic() - started))
            except (Failure, Exception) as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:4000]))
    print("INTEGRATE_CONDITION_WORDS_RESULT %s passed=%d failed=%d" % ("PASS" if not failed else "FAIL", len(TESTS) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
