#!/usr/bin/env python3
"""UAK-338: in an adopted project the kit's CI workflow does not repeat the team's CI, and secrets already tracked are
listed (path, line, rule, never a value) before the first pull request.
  the_kits_workflow_is_unchanged_outside_the_region  the markers sit once each; the bytes outside them are the ones of main
                                                      (frozen sha256 of 2026-12-16, 0349420e1), so a plain install changes nothing
  the_adopted_workflow_runs_no_product_checks        no setup- action, no smoke-project; the four kit gates stay; one comment line
  existing_findings_are_listed_without_values        a committed key-shaped fixture: path, line, rule, exact exception command, no
                                                      value; the project's fsmonitor/filter never run; nothing in the project changes
  a_clean_history_lists_nothing                      no fixture: scan clean, empty list
The key-shaped value is built from pieces at run time. Run: python3 kit/.uak/tests/test_adopt_ci.py [--case NAME] [--package KIT]"""
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from test_hack import resolve_binary

OUTSIDE_SHA = "2c70082f83e75aabfb844818f24c0c39a9f99b6f46c4f9943eb9a912cfebea4c"   # the file before the region
INSIDE_SHA = "e1ae745af452270c2eb60700799f87e290d36cd576a62b3586c3ba18b43f89bb"    # the region's lines, markers not counted
BEGIN = b"      # uak-region:begin product-checks\n"
END = b"      # uak-region:end product-checks\n"


def expect(ok, msg):
    if not ok:
        raise AssertionError(msg)


def key_value():
    return "AK" + "IA" + "IOSFODNN7" + "EXAMPLE"


def slack_value():
    return "xo" + "xb-" + "1234567890" + "-abcdefghij"


def git(root, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    return subprocess.run([resolve_binary("git"), "-C", str(root), *args], env=env, capture_output=True, text=True, check=True)


def project(base, name, fixtures):
    root = Path(base) / name
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("# team project\n", encoding="utf-8")
    (root / "CLAUDE.md").write_text("team rules\n", encoding="utf-8")
    (root / ".github/workflows").mkdir(parents=True)
    (root / ".github/workflows/ci.yml").write_text("name: ci\non: push\njobs:\n  t:\n    runs-on: ubuntu-latest\n"
                                                    "    steps:\n      - run: npm test\n", encoding="utf-8")
    hook = root / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    hook.chmod(0o755)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    for rel, text in fixtures.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if fixtures:
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "fixtures")
    return root


def tree_state(root):
    out = {}
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and p.name != "index":
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def run_script(pkg, root, out):
    r = subprocess.run([resolve_binary("bash"), str(pkg / ".uak/bin/lib/adopt_ci.sh"), str(root), str(out)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    return r


def the_kits_workflow_is_unchanged_outside_the_region(pkg, tmp):
    data = (pkg / ".github/workflows/uak.yml").read_bytes().replace(b"\r\n", b"\n")   # a Windows checkout may hold CRLF
    expect(data.count(BEGIN) == 1 and data.count(END) == 1, "each marker must sit once, on its own line")
    b, e = data.index(BEGIN), data.index(END)
    expect(b < e and data.endswith(END), "begin comes first and the end marker closes the file")
    outside = data[:b] + data[e + len(END):]
    inside = data[b + len(BEGIN):e]
    expect(hashlib.sha256(outside).hexdigest() == OUTSIDE_SHA, "bytes outside the region differ from main's")
    expect(hashlib.sha256(inside).hexdigest() == INSIDE_SHA, "the region's own lines differ from main's")
    for name in ("Python toolchain (uv)", "Node toolchain", "Java toolchain", "Go toolchain", "Web dependencies", "Product smoke"):
        expect(("- name: " + name).encode() in inside, name + " is not inside the region")
    return "markers once, outside and inside frozen"


def the_adopted_workflow_runs_no_product_checks(pkg, tmp):
    root = project(tmp, "adopted", {})
    out = Path(tmp) / "adopted-uak.yml"
    r = run_script(pkg, root, out)
    expect(r.returncode == 0, "rc %d: %s" % (r.returncode, r.stderr))
    expect(out.exists(), "no workflow was written")
    text = out.read_text(encoding="utf-8")
    expect("setup-" not in text, "a setup- action is left")
    expect("smoke-project" not in text and "Product smoke" not in text, "the product smoke is left")
    expect("uak-region" not in text, "a marker is left")
    for step in ("Secrets in tracked files", "No AI attribution lines", "Kit syntax", "Backlog graph"):
        expect("- name: " + step in text, step + " is gone")
    comments = [l for l in text.splitlines() if "team" in l and "CI runs the product checks" in l]
    expect(len(comments) == 1, "exactly one comment line about the team's CI: %r" % comments)
    again = run_script(pkg, root, out)
    expect(again.returncode == 2 and "never written over" in again.stderr, "an existing output is refused")
    expect(out.read_text(encoding="utf-8") == text, "the refusal left the file alone")
    return "no setup-, no smoke, gates kept"


def existing_findings_are_listed_without_values(pkg, tmp):
    key, slack = key_value(), slack_value()
    root = project(tmp, "findings", {"test/fixtures/aws.txt": "aws_key=%s\n" % key,
                                     "docs/slack.txt": "\n\nt=%s\n" % slack,
                                     "odd name.txt": "k=%s\n" % key})
    marker = Path(tmp) / "marker-ran"
    probe = Path(tmp) / "probe.sh"
    probe.write_text("#!/bin/sh\ntouch '%s'\n" % marker.as_posix(), encoding="utf-8")
    probe.chmod(0o755)
    (root / ".gitattributes").write_text("*.txt filter=probe diff=probe\n", encoding="utf-8")
    git(root, "add", ".gitattributes")
    git(root, "commit", "-q", "-m", "attrs")
    git(root, "config", "core.fsmonitor", probe.as_posix())
    git(root, "config", "filter.probe.clean", probe.as_posix())
    git(root, "config", "diff.probe.textconv", probe.as_posix())
    before = tree_state(root)
    out = Path(tmp) / "findings-uak.yml"
    r = run_script(pkg, root, out)
    expect(r.returncode == 0, "rc %d: %s" % (r.returncode, r.stderr))
    lines = r.stdout.strip().splitlines()
    expect(len(lines) == 1, "one JSON line, got %d" % len(lines))
    data = json.loads(lines[0])
    expect("workflow" in data and "secrets" in data, "the JSON line lacks its keys: " + lines[0])
    expect(data["workflow"].replace("\\", "/").endswith(out.name) and Path(data["workflow"]).name == out.name,
           "the output path is shown whole: %r" % data["workflow"])
    expect(data["version"] == 1 and data["scan"] == "findings", lines[0])
    by = {s["path"]: s for s in data["secrets"]}
    aws = by.get("test/fixtures/aws.txt")
    expect(aws and aws["line"] == 1 and aws["rule"] == "SEC_CLOUD_ACCESS", "aws finding: %r" % data["secrets"])
    expect(aws["exception"] == 'bash .uak/bin/uak secret-exception TASK-ID --path test/fixtures/aws.txt --rule SEC_CLOUD_ACCESS '
                               '--reason "why it is a false positive"', aws["exception"])
    sl = by.get("docs/slack.txt")
    expect(sl and sl["line"] == 3 and sl["rule"] == "SEC_SLACK" and sl["exception"] is None, "slack has no exception: %r" % sl)
    expect(data["odd_names"] == 1 and "odd name.txt" not in r.stdout, "the odd name is counted, not shown")
    expect("rotated" in data["advice"] and "false positive" in data["advice"], "advice says rotate, not except")
    expect(key not in r.stdout + r.stderr and slack not in r.stdout + r.stderr, "a value was printed")
    expect(not marker.exists(), "a filter, textconv or fsmonitor of the project ran")
    expect(tree_state(root) == before, "the project changed")
    expect(out.exists(), "the workflow was written as well")
    return "path, line, rule listed; no value; project untouched"


def a_clean_history_lists_nothing(pkg, tmp):
    root = project(tmp, "clean", {})
    out = Path(tmp) / "clean-uak.yml"
    r = run_script(pkg, root, out)
    expect(r.returncode == 0, "rc %d: %s" % (r.returncode, r.stderr))
    data = json.loads(r.stdout.strip())
    expect(data.get("scan") == "clean" and data["secrets"] == [] and data["odd_names"] == 0, r.stdout)
    notgit = Path(tmp) / "plain"
    notgit.mkdir()
    r2 = run_script(pkg, notgit, Path(tmp) / "plain-uak.yml")
    expect(r2.returncode == 3 and json.loads(r2.stdout.strip() or "{}").get("scan") == "unverified", "a folder that is not a repository is unverified, not clean: " + r2.stdout)
    return "empty list; no repository is unverified"


TESTS = [the_kits_workflow_is_unchanged_outside_the_region, the_adopted_workflow_runs_no_product_checks,
         existing_findings_are_listed_without_values, a_clean_history_lists_nothing]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-adopt-ci-") as tmp:
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            sub = tempfile.mkdtemp(dir=tmp)
            try:
                print("PASS %s (%s)" % (test.__name__, test(args.package.resolve(), sub)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("ADOPT_CI_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
