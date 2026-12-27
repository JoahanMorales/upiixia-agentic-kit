#!/usr/bin/env python3
"""UAK-388: a task whose title holds `<` is a task. With `## UAK-001 · Support <video> tags` in .uak/TASKS.md the guard
refused `git push origin main` with "This project has no task yet … a person pushes to main", and pre-commit let product
work through on main: both counted a heading only when it held no `<` anywhere (review of UAK-265). Only the template's
own heading is no task: `## HACK-001 · <one visible result>`, a title that is one placeholder and nothing else. The guard
and pre-commit read the backlog by the same pattern; one table runs through both. Real git; both files from the package."""
import argparse
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

WAY = "main takes work through tasks"
NO_TASK = "This project has no task yet"
GATE = "Push your feat/ branch; bash .uak/bin/uak merge ID lands it on main."
HEAD = "# TASKS\n\n"
# (backlog text, holds a task). Titles with angle brackets in every place, then what is no task.
TASKS = [
    "## UAK-001 · Support <video> tags\n",
    "## UAK-001 · <video> tags play\n",
    "## UAK-001 · Play a <video>\n",
    "## UAK-001 · <video> and <audio>\n",
    "## UAK-001 · Answer in < 200 ms\n",
    "## UAK-001 · Swap a -> b, b <- a\n",
    "## UAK-001 Support <video>\n",
    "## UAK-001 · 動画 <video>\n",
    "## UAK-001 · Página <inicio>\n",
    "## A1-12345 · Support <video> tags\n",
    "## UAK-001 · Support <video> tags\r\n",
    "## UAK-001 · Support video tags\n",
    # The template's example left in place above or below a planned task does not hide it.
    "## HACK-001 · <one visible result>\n\n## UAK-002 · Support <video> tags\n",
    "## UAK-002 · Support <video> tags\n\n## HACK-001 · <one visible result>\n",
]
PLACEHOLDERS = [
    "## HACK-001 · <one visible result>\n",
    "## HACK-001 · <one visible result>\r\n",
    "## HACK-001 · <one visible result>  \n",
    "## HACK-001 - <one visible result>\n",
    "## HACK-001 — <one visible result>\n",
    "## HACK-001 <one visible result>\n",
    "## HACK-001 · <one visible result>\n\n## HACK-002 · <another result>\n",
    "## UAK-01 · Support <video> tags\n",      # two digits: valid_id refuses it
    "## uak-001 · Support <video> tags\n",
    "### UAK-001 · Support <video> tags\n",
    "No heading at all\n",
]


def project(r, name):
    """A repository on main with one commit and one staged product file; the package's scanner is installed in it."""
    d = r.scratch / name
    (d / ".uak").mkdir(parents=True)
    r.g(d, "init", "-q", "-b", "main")
    r.run(["cp", "-R", str(r.package / ".uak" / "bin"), str(d / ".uak" / "bin")])
    (d / "README.md").write_text("# app\n", encoding="utf-8")
    r.g(d, "add", "README.md")
    r.g(d, "commit", "-q", "-m", "init")
    (d / "app.txt").write_text("work\n", encoding="utf-8")
    r.g(d, "add", "app.txt")
    return d


def says_task(r, d, backlog):
    """What each reader takes the backlog for: (guard, pre-commit), True for "it has a task"; None for neither answer."""
    (d / ".uak" / "TASKS.md").write_bytes((HEAD + backlog).encode("utf-8"))
    env = {"UAK_DIRECT_MAIN": "", "UAK_BASE": ""}
    out = r.run([r.bash, str(r.package / ".uak" / "bin" / "guard"), "push-ref", "refs/heads/main"], cwd=d, env=env, allowed=None)
    msg = out.stdout + out.stderr
    guard = None
    if out.returncode == 2 and (GATE in msg) != (NO_TASK in msg):
        guard = GATE in msg
    out = r.run([r.bash, str(r.package / ".githooks" / "pre-commit")], cwd=d, env=env, allowed=None)
    msg = out.stdout + out.stderr
    hook = None
    if out.returncode == 1 and WAY in msg:
        hook = True
    elif out.returncode == 0 and WAY not in msg:
        hook = False
    return guard, hook


def a_title_with_angle_brackets_is_a_task(r):
    d = project(r, "ft-task")
    wrong = ["%r -> %r" % (b, got) for b in TASKS for got in [says_task(r, d, b)] if got != (True, True)]
    expect(not wrong, "(guard, pre-commit) must both see a task: " + "; ".join(wrong))
    return "%d titles" % len(TASKS)


def the_template_heading_is_no_task(r):
    d = project(r, "ft-none")
    template = (r.package / ".uak" / "templates" / "TASKS.template.md").read_text(encoding="utf-8")
    expect(re.search(r"^## [A-Z]+-\d{3} · <[^<>]+>$", template, re.M), "the template still writes its example as one placeholder")
    rows = PLACEHOLDERS + [template]
    wrong = ["%r -> %r" % (b[-80:], got) for b in rows for got in [says_task(r, d, b)] if got != (False, False)]
    expect(not wrong, "(guard, pre-commit) must both see no task: " + "; ".join(wrong))
    return "%d backlogs" % len(rows)


def guard_and_pre_commit_agree(r):
    """The same two patterns, byte for byte, in both files: the table above cannot hold every title."""
    found = {}
    for rel in (".uak/bin/guard", ".githooks/pre-commit"):
        text = (r.package / rel).read_text(encoding="utf-8")
        found[rel] = re.findall(r"grep -E '(\^## \[A-Z\][^']*)'[^\n|]*\| *(?:LC_ALL=C )?grep -E?qv '([^']*)'", text)
        expect(len(found[rel]) == 1, "%s reads the headings once: %r" % (rel, found[rel]))
    expect(found[".uak/bin/guard"] == found[".githooks/pre-commit"], "one pattern in both: %r" % found)
    expect(found[".uak/bin/guard"][0][1] != "<", "a `<` anywhere no longer hides a task")
    # Whatever the locale of the terminal is, the answers are the same.
    d = project(r, "ft-locale")
    for loc in ("C", "C.UTF-8"):
        for backlog, want in ((TASKS[0], True), (TASKS[7], True), (PLACEHOLDERS[0], False)):
            r.env["LC_ALL"] = loc
            try:
                got = says_task(r, d, backlog)
            finally:
                r.env.pop("LC_ALL")
            expect(got == (want, want), "LC_ALL=%s %r -> %r" % (loc, backlog, got))
    return "one pattern"


TESTS = [a_title_with_angle_brackets_is_a_task, the_template_heading_is_no_task, guard_and_pre_commit_agree]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-first-task-titles-") as tmp:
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
    print("FIRST_TASK_TITLES_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
