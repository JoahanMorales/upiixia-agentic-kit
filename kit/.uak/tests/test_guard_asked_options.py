#!/usr/bin/env python3
"""UAK-378: pass command text to the guard as data, never execute the command it describes."""
import argparse
import json
import tempfile
from pathlib import Path

from test_guard_command_words import BLOCK, COUNT, PATHS, WINDOWS, ansi, bs, guard, repo
from test_hack import Runner, expect, resolve_binary


# The ask entries in both settings files, expanded to the command and the actual option.
# A setting can match a prefix such as --ou. The guard's reason must name the full option.
GH_READ = ("pr view", "pr list", "pr checks", "issue view", "issue list", "repo view", "search repos",
           "run list", "run view", "release list", "release view")
OPTIONS = [("git " + sub, "--output", "=result HEAD") for sub in ("log", "show", "diff", "blame", "rev-list")]
OPTIONS += [
    ("git blame", "--contents", "=notes README.md"),
    ("git blame", "-S", " revisions README.md"),
    ("git blame", "--ignore-revs-file", " revisions README.md"),
    ("git fetch", "--upload-pack", "=helper origin"),
    ("git ls-files", "-X", " patterns"),
    ("git ls-files", "--exclude-from", "=patterns"),
    ("git ls-files", "--exclude-per-directory", " patterns"),
    ("git diff", "--no-index", " left right"),
    ("rg", "--pre", "=helper needle docs"),
    ("wc", "--files0-from", "=files"),
    ("du", "--files0-from", " files"),
]
OPTIONS += [("gh " + sub, opt, " .") for sub in GH_READ for opt in ("-q", "--jq")]


def check(r, name, rows):
    d = repo(r, "asked-" + name)
    then = COUNT[0]
    for i, (cmd, option) in enumerate(rows):
        # Git Bash starts a process for each hook. Keep every spelling on Windows, and exercise
        # both readers and both harnesses on a sample from each case there. Else run every pair.
        for path in PATHS:
            for harness in ("claude", None):
                if WINDOWS and i % 8 and (path == "awk" or harness is None):
                    continue
                # Bash 3.2 defaults to awk, so request the short reader explicitly on macOS too.
                env = {"UAK_TEST_SHORT": "1024" if path == "short" else "0"}
                rc, out, err = guard(r, d, cmd, path, harness, env=env)
                detail = "%r (%s, %s) rc=%d: %s%s" % (cmd, path, harness or "no ask", rc, out[-350:], err[-350:])
                if option is None:
                    expect(rc == 0 and not out.strip() and not err.strip(), "expected allow: " + detail)
                elif harness:
                    expect(rc == 0 and out.strip(), "expected a question naming %s: %s" % (option, detail))
                    hook = json.loads(out)["hookSpecificOutput"]
                    expect(hook["permissionDecision"] == "ask" and option in hook["permissionDecisionReason"],
                           "expected a question naming %s: %s" % (option, detail))
                else:
                    expect(rc == BLOCK and option in err and "cannot ask" in err,
                           "expected a refusal naming %s: %s" % (option, detail))
    return "%d rows, %d guard calls" % (len(rows), COUNT[0] - then)


def a_quote_split_option_is_asked(r):
    rows = []
    for cmd, option, tail in OPTIONS:
        at = 2 if option.startswith("--") else 1
        rows.append((cmd + " " + option[:at] + '""' + option[at:] + tail, option))
    rows += [
        ('git blame --c""ontents=notes README.md', "--contents"),
        ("git rev-list " + bs("--output", 3) + "=result HEAD", "--output"),
        ("git ls-files -" + ansi("X", "hex") + "patterns", "-X"),
        ("gh pr view --j" + ansi("q", "hex") + " .", "--jq"),
        ("rg --p''re helper needle", "--pre"),
        ('echo --output && git rev-list --o""utput=result HEAD', "--output"),
    ]
    rows += [
        ('gh run list -a""q .', "-q"), ('gh run view -v""q .', "-q"),
        ('git blame -w""S notes README.md', "-S"), ('git ls-files -oi""X patterns', "-X"),
        ('git log --pretty --out""put=report', "--output"),
        ('git log --output=one && git log --out""put=two', "--output"),
        ('git log --out""put=--output', "--output"),
        ('git log --out""put=one --output=two', "--output"),
    ]
    return check(r, "split", rows)


def a_plain_option_is_left_to_the_settings(r):
    rows = [(cmd + " " + option + tail, None) for cmd, option, tail in OPTIONS]
    rows += [('git log --output="two words" HEAD', None), ("gh pr view --jq '.title'", None)]
    rows += [(cmd, None) for cmd in ("gh run list -aq '.'", "gh run view -vq '.'",
                                      "git blame -wS 'notes' README.md", "git ls-files -oiX 'patterns'")]
    return check(r, "plain", rows)


def rg_hostname_bin_is_asked(r):
    # UAK-378 explicitly asks for this option even when it is spelled literally.
    rows = [("rg " + word + tail, "--hostname-bin") for word, tail in (
        ("--hostname-bin", " helper needle"), ('--h""ostname-bin', "=helper needle"),
        (bs("--hostname-bin", 3), " helper needle"), ("--" + ansi("hostname", "hex") + "-bin", "=helper needle"))]
    rows += [("rg -e " + pattern + " --hostname-bin helper", "--hostname-bin")
             for pattern in ("''", "'a pattern with spaces'")]
    return check(r, "hostname", rows)


def commands_without_the_options_pass(r):
    commands = [
        "gh pr create --title \'--jq\' --body text", "gh pr list -S \'--jq\'", "rg --pre-glob \'*.txt\' word",
        "git blame README.md", "git log -Sneedle", "git show --stat HEAD", "git diff --name-only",
        "git rev-list --count HEAD", "git fetch --quiet origin", "git ls-files --others",
        "rg --pretty needle docs", "wc -l README.md", "du -sh docs", "gh pr view --json title",
        "gh issue list --limit 2", "gh run view --log", "gh release list", "gh search repos toolkit",
        'g""it blam""e README.md', "r''g --files", "git log --grep=--o''utput",
        'git diff -- --o""utput', "rg -- --hostname-bin docs", "rg -e '--hostname-bin' docs",
        'git commit -m "explain git blame --contents and rg --hostname-bin"',
        "printf '%s' 'git rev-list --output=result HEAD'", "echo 'rg --hostname-bin helper needle'",
        'git log HEAD && echo --o""utput', "rg needle # --hostname-bin helper",
    ]
    return check(r, "controls", [(cmd, None) for cmd in commands])


TESTS = [a_quote_split_option_is_asked, a_plain_option_is_left_to_the_settings,
         rg_hostname_bin_is_asked, commands_without_the_options_pass]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-asked-options-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH", "UAK_TEST_SHORT"):
            runner.env.pop(key, None)
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)), flush=True)
            except Exception as exc:
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:1800]), flush=True)
    print("GUARD_ASKED_OPTIONS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
