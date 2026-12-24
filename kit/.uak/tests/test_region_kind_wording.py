#!/usr/bin/env python3
"""UAK-464: a region kind the plan misspells is said as a misspelling, with the kinds this uak knows.
Why (2026-12-16): `PATH#region:titulo` was refused with "the plan needs a newer uak: update the kit". No uak has that kind,
so an orchestrator went looking for an update. Read here: what `uak plan FILE --check` prints. Real Git, a local bare remote."""
import argparse
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config

KINDS = "is not one of block:, new:, row: or NAME:item: (a function or class is PATH#NAME): see the Paths row of CLI.md."
FILES = {"app/core.py": 'KEYS = ["one", "two"]\n\n\ndef alpha():\n    return 1\n\n\n# uak-region:begin top\nX = 1\n# uak-region:end top\n',
         "notes.md": "# Notes\n\n| name | what |\n|---|---|\n| claim | takes a task |\n"}


def check(f, entry):
    """`uak plan FILE --check` of a plan whose one task has `entry` in its Paths: (exit code, its text)."""
    plan = f.worktrees[0] / "plan-kind.md"
    plan.write_text("# Plan\n\n## HACK-010 — kinds\n\n- **Priority:** P0\n- **Paths:** %s\n- **Depends on:** None\n"
                    "- **Acceptance:** alpha changes\n- **Verify:** echo ok\n" % entry, encoding="utf-8")
    out = f.r.run([f.r.bash, ".uak/bin/uak", "plan", plan.name, "--check"], cwd=f.worktrees[0], allowed=None,
                  env={"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": ""})
    return out.returncode, out.stdout + out.stderr


def an_unknown_kind_lists_the_known_ones(r):
    f = r.fixture("region-kind", count=1)
    config(f, Plan_Channel="claims")
    for name, text in FILES.items():
        (f.seed / name).parent.mkdir(parents=True, exist_ok=True)
        (f.seed / name).write_text(text, encoding="utf-8")
    r.g(f.seed, "add", *FILES)
    r.g(f.seed, "commit", "-m", "files the plan names")
    r.g(f.seed, "push", "origin", "main")
    for entry, kind in (("app/core.py#region:x", "region:"), ("app/core.py#func:alpha", "func:"), ("notes.md#rows:claim", "rows:")):
        code, text = check(f, entry)
        expect(code != 0 and "%s: the region kind %s %s" % (entry, kind, KINDS) in text, "%s: %s %s" % (entry, code, text[-900:]))
        expect("update the kit" not in text and "newer uak" not in text, "%s sends to an update: %s" % (entry, text[-900:]))
    # Every kind the sentence names is one this uak takes, and so is the plain name.
    known = ["app/core.py#block:top", "app/core.py#new:beta", "notes.md#row:claim", "app/core.py#KEYS:item:one", "app/core.py#alpha"]
    for entry in known:
        code, text = check(f, entry)
        expect(code == 0 and "region kind" not in text, "%s is taken: %s %s" % (entry, code, text[-900:]))
    return "3 unknown kinds refused, %d known forms taken" % len(known)


TESTS = [an_unknown_kind_lists_the_known_ones]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak kínd-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, ascii(str(exc))[:2500]))
    print("REGION_KIND_WORDING_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
