#!/usr/bin/env python3
"""UAK-353: warn about Cursor's commit trailers before an agent's first refusal."""
import argparse
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_skills_windows_clone import doctor, installer, repo


def cursor_lines(r, harness):
    d = repo(r, "attribution-" + harness)
    installer(r)("--mode", "marathon", "--harness", harness, d)
    expect((d / ".cursor").is_dir() == (harness == "cursor"), "unexpected harness folders")
    out = doctor(r, d)
    expect("DOCTOR " in out.stdout, "doctor did not finish: " + out.stdout[-400:] + out.stderr[-400:])
    return [line for line in out.stdout.splitlines() if "Cursor" in line and
            ("co-author" in line.lower() or "attribution" in line.lower())]


def doctor_names_the_cursor_setting(r):
    lines = cursor_lines(r, "cursor")
    expect(len(lines) == 1 and lines[0].startswith("WARN "), "Expected: one Cursor warning, got %r" % lines)
    line = lines[0]
    expect("Attribution" in line and "co-author" in line and "agent" in line and "commit" in line,
           "name the setting and what it adds: " + line)
    expect("kit refuses" in line and "human" in line and "turn off" in line,
           "explain the refusal and who can fix it: " + line)


def no_cursor_folder_no_line(r):
    lines = cursor_lines(r, "codex")
    expect(not lines, "no Cursor advice in a Codex-only project: %r" % lines)


def the_cursor_rule_says_what_to_do(r):
    rules = (r.package / ".cursor/rules/uak.mdc").read_text(encoding="utf-8").splitlines()
    expect(len(rules) <= 16 and "alwaysApply: true" in rules, "keep the always-on rule short")
    hits = [line.lower() for line in rules if "co-author" in line.lower()]
    expect(len(hits) == 1, "Expected: one co-author instruction, got %r" % hits)
    expect(all(word in hits[0] for word in ("did not write", "attribution", "message", "human", "never", "work around")),
           "explain the unexpected trailer, who to tell and the limit: " + hits[0])


TESTS = [doctor_names_the_cursor_setting, no_cursor_folder_no_line, the_cursor_rule_says_what_to_do]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-cursor-attribution-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                test(runner)
                print("PASS %s" % test.__name__)
            except Exception as exc:
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:1500]))
    print("CURSOR_ATTRIBUTION_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
