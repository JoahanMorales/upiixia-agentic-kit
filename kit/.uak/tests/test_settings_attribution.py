#!/usr/bin/env python3
"""UAK-246: Claude Code is told not to name itself in commits and pull requests. Why (harvest of 2026-12-03): 10 of the 19
repositories that use the kit carry AI trailers in their commits, 86 commits in 4 of them since 2026-11-20; one maintainer
redid a 20-commit branch by hand to remove `Co-Authored-By: Claude ...`. Neither settings template had the setting
(docs/blackbox/chilangaton-2026-10.md row 9 reported it in October).

The key is Claude Code's `attribution` (https://code.claude.com/docs/en/settings-reference, "Git and attribution"): `commit`
and `pr` set to empty strings hide the commit trailer and the pull request text, and `sessionUrl: false` drops the session
link; the page gives this form for "a settings file that earlier versions also read" (the shorter `"attribution": false`
makes versions before v2.1.281 skip the whole file). The tests read the installed file's keys and values; they never run
the harness.

Setup and --update: a fresh install writes the key; a file the team edited gains only the key (merged by
.uak/bin/lib/settings_merge.py, every other line of theirs unchanged) and the rest of the kit's changes still come as
.uak-new; a value the team set is kept; a file that does not parse, or a machine with no Python, gets .uak-new and one line
with the command that adds the key. The settings file is written with LF whatever the kit clone's line endings are, and
.gitattributes pins it to LF. Every hook of kit/.githooks reaches .uak/githooks (UAK-247 adds commit-msg there).
Real install.sh and real Git, never the network."""
import argparse
import difflib
import json
import os
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_skills_windows_clone import repo

KIT_VALUE = {"commit": "", "pr": "", "sessionUrl": False}
SETTINGS = ".claude/settings.json"
MERGE_CMD = "settings_merge.py"


def run_install(r, root, d, *args, env=None):
    e = r.env.copy()
    e["UAK_EXTERNAL_SKILLS"] = "off"
    e.update(env or {})
    return subprocess.run([r.bash, str(root / "install.sh"), *args, str(d)], capture_output=True, text=True, errors="replace",
                          env=e, timeout=240, stdin=subprocess.DEVNULL)


def install(r, root, d, *args, env=None):
    out = run_install(r, root, d, *args, env=env)
    expect(out.returncode == 0, "install failed: " + out.stdout[-600:] + out.stderr[-600:])
    return out


def kit_root(r):
    return r.package.parent


def kit_copy(r):
    """A copy of the kit as a Windows clone with core.autocrlf=true has it: the settings templates with CRLF, plus a hook the
    installer does not name (UAK-247's commit-msg). A test never writes into the real kit."""
    if hasattr(r, "attribution_kit"):
        return r.attribution_kit
    root = r.scratch / "src-crlf"
    shutil.copytree(r.package, root / "kit", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(r.package.parent / "install.sh", root / "install.sh")
    for mode in ("sprint", "marathon"):
        p = root / ("kit/.uak/settings/settings.%s.json" % mode)
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    hook = root / "kit/.githooks/commit-msg"
    hook.write_text("#!/usr/bin/env bash\n# a hook install.sh does not name\nexit 0\n", newline="\n")
    hook.chmod(0o755)
    r.attribution_kit = root
    return root


def settings_of(d):
    return json.loads((d / SETTINGS).read_text(encoding="utf-8"))


def team_file(r, d, mode, change, indent=4, newline="\n"):
    """The project's settings as a team edits them: the kit's file of today without the attribution key, plus their own
    key and permission, saved by their editor (another indent, maybe CRLF). Returns the text written."""
    data = json.loads((r.package / (".uak/settings/settings.%s.json" % mode)).read_text(encoding="utf-8"))
    data.pop("attribution", None)
    data["teamNote"] = "Ana's café, ünïcode kept"
    data.setdefault("permissions", {}).setdefault("allow", []).append("Bash(npm test:*)")
    change(data)
    text = json.dumps(data, indent=indent, ensure_ascii=False) + "\n"
    (d / SETTINGS).write_bytes(text.replace("\n", newline).encode("utf-8"))
    return text


def installed_project(r, name, mode="sprint"):
    d = repo(r, name)
    install(r, kit_root(r), d, "--mode", mode, "--harness", "claude")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "kit")
    return d


def lines_naming(out, word):
    return [line for line in (out.stdout + out.stderr).splitlines() if word in line]


def both_templates_turn_attribution_off(r):
    for mode in ("sprint", "marathon"):
        data = json.loads((r.package / (".uak/settings/settings.%s.json" % mode)).read_text(encoding="utf-8"))
        expect(data.get("attribution") == KIT_VALUE, "settings.%s.json: attribution is %r, wanted %r" % (mode, data.get("attribution"), KIT_VALUE))
        d = repo(r, "fresh-" + mode)
        install(r, kit_root(r), d, "--mode", mode, "--harness", "claude")
        got = settings_of(d)
        expect(got.get("attribution") == KIT_VALUE, "a fresh %s install writes the key: %r" % (mode, got.get("attribution")))
        expect(got.get("includeCoAuthoredBy") is not True, "and does not turn the old key back on")
    return "sprint and marathon: attribution %s" % json.dumps(KIT_VALUE)


def an_edited_settings_file_gains_only_the_key(r):
    d = installed_project(r, "edited")
    before = team_file(r, d, "sprint", lambda data: None)
    out = install(r, kit_root(r), d, "--mode", "sprint", "--harness", "claude", "--update")
    after = (d / SETTINGS).read_text(encoding="utf-8")
    got = json.loads(after)
    want = dict(json.loads(before), attribution=KIT_VALUE)
    expect(got == want, "the team's file gains the key and nothing else: %r" % sorted(set(got) ^ set(want)))
    expect([k for k in got if k != "attribution"] == list(json.loads(before)), "their keys keep their order")
    diff = [line for line in difflib.ndiff(before.splitlines(), after.splitlines()) if line[:2] in ("- ", "+ ")]
    removed = [line for line in diff if line.startswith("- ")]
    added = [line[2:] for line in diff if line.startswith("+ ")]
    expect(not removed, "no line of theirs changed: %r" % removed[:5])
    expect(len(added) == 5 and '"attribution": {' in added[0] and added[0].startswith("    \""),
           "only the key's five lines, in their indent: %r" % added)
    new = d / (SETTINGS + ".uak-new")
    expect(new.is_file(), "the rest of the kit's changes still come as .uak-new")
    expect(json.loads(new.read_text(encoding="utf-8")) == json.loads((r.package / ".uak/settings/settings.sprint.json").read_text(encoding="utf-8")),
           ".uak-new is the kit's file")
    said = lines_naming(out, SETTINGS)
    expect(any("attribution" in line for line in said), "the install says the key was added: %r" % said)
    # an update with nothing new leaves the merged file alone
    again = install(r, kit_root(r), d, "--mode", "sprint", "--harness", "claude", "--update")
    expect((d / SETTINGS).read_text(encoding="utf-8") == after, "a second update changes nothing in their file")
    expect(not any("added" in line for line in lines_naming(again, "attribution")), "and adds nothing: %r" % lines_naming(again, "attribution"))
    return "%d keys of theirs kept, 5 lines added" % (len(got) - 1)


def a_team_value_for_the_key_is_kept(r):
    kept = []
    for name, change in (("commit", lambda data: data.update(attribution={"commit": "Made by Ana and Luis"})),
                         ("false", lambda data: data.update(attribution=False)),
                         ("legacy", lambda data: data.update(includeCoAuthoredBy=True))):
        d = installed_project(r, "team-" + name)
        team_file(r, d, "sprint", change)
        before = (d / SETTINGS).read_bytes()
        out = install(r, kit_root(r), d, "--mode", "sprint", "--harness", "claude", "--update")
        expect((d / SETTINGS).read_bytes() == before, "%s: the team's value is kept, the file untouched" % name)
        expect((d / (SETTINGS + ".uak-new")).is_file(), "%s: the kit's changes come as .uak-new" % name)
        expect(not lines_naming(out, MERGE_CMD), "%s: no line asks to add a key the team set: %r" % (name, lines_naming(out, MERGE_CMD)))
        kept.append(name)
    return "kept: " + ", ".join(kept)


def an_unparsable_settings_file_gets_uak_new(r):
    cases = [("broken", None)]
    if os.name != "nt":  # the stand-in interpreters are POSIX scripts
        shim = r.scratch / "no-python"
        shim.mkdir(exist_ok=True)
        for name in ("python3", "python", "py"):
            p = shim / name
            p.write_text("#!/bin/sh\nexit 127\n", newline="\n")
            p.chmod(0o755)
        cases.append(("no-python", {"PATH": str(shim) + os.pathsep + r.env.get("PATH", "")}))
    for name, env in cases:
        d = installed_project(r, "unparsable-" + name)
        team_file(r, d, "sprint", lambda data: None)
        if name == "broken":
            text = (d / SETTINGS).read_text(encoding="utf-8").replace('"teamNote"', '"teamNote",,', 1)
            (d / SETTINGS).write_bytes(text.encode("utf-8"))
        before = (d / SETTINGS).read_bytes()
        out = install(r, kit_root(r), d, "--mode", "sprint", "--harness", "claude", "--update", env=env)
        expect((d / SETTINGS).read_bytes() == before, "%s: the file is left as it was" % name)
        expect((d / (SETTINGS + ".uak-new")).is_file(), "%s: .uak-new as today" % name)
        said = lines_naming(out, MERGE_CMD)
        expect(len(said) == 1, "%s: one line with the command that adds the key: %r" % (name, said))
        expect("attribution" in said[0] and "python3 .uak/bin/lib/settings_merge.py .uak/settings/settings.sprint.json .claude/settings.json" in said[0],
               "%s: it names the key and the command: %s" % (name, said[0]))
    return ", ".join(name for name, _ in cases)


def settings_are_written_with_lf(r):
    root = kit_copy(r)
    expect(b"\r\n" in (root / "kit/.uak/settings/settings.sprint.json").read_bytes(), "the fixture kit has CRLF templates")
    d = repo(r, "lf-fresh")
    r.g(d, "config", "core.autocrlf", "true")
    install(r, root, d, "--mode", "sprint", "--harness", "claude")
    expect(b"\r" not in (d / SETTINGS).read_bytes(), "a fresh install writes LF from a CRLF kit")
    expect(settings_of(d).get("attribution") == KIT_VALUE, "with the key")
    attrs = (d / ".gitattributes").read_text(encoding="utf-8").splitlines()
    expect(".claude/settings.json text eol=lf" in attrs, ".gitattributes pins it to LF: %r" % attrs)
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "kit")
    team_file(r, d, "sprint", lambda data: None, indent=2, newline="\r\n")
    install(r, root, d, "--mode", "sprint", "--harness", "claude", "--update")
    merged = (d / SETTINGS).read_bytes()
    expect(b"\r" not in merged, "the merged file is LF")
    expect(json.loads(merged.decode("utf-8")).get("attribution") == KIT_VALUE, "and has the key")
    expect(b"\r" not in (d / (SETTINGS + ".uak-new")).read_bytes(), ".uak-new is LF too")
    return "fresh, merged and .uak-new: LF"


def every_kit_hook_is_copied(r):
    root = kit_copy(r)
    names = sorted(p.name for p in (root / "kit/.githooks").iterdir() if p.is_file())
    expect({"pre-commit", "pre-push", "commit-msg"} <= set(names), "the fixture kit has the hooks: %r" % names)
    d = repo(r, "hooks")
    install(r, root, d, "--mode", "sprint", "--harness", "claude")
    for name in names:
        got = d / ".uak/githooks" / name
        expect(got.is_file(), "%s reaches .uak/githooks" % name)
        expect(got.read_bytes() == (root / "kit/.githooks" / name).read_bytes(), "%s is the kit's" % name)
        if os.name != "nt":
            expect(got.stat().st_mode & stat.S_IXUSR, "%s is executable" % name)
    expect(r.g(d, "config", "--get", "core.hooksPath").stdout.strip() == ".uak/githooks", "hooksPath is the kit's")
    # a team's own .githooks stays, as today
    own = repo(r, "own-hooks")
    (own / ".githooks").mkdir()
    (own / ".githooks/pre-commit").write_text("#!/bin/sh\necho ours\n", newline="\n")
    (own / ".githooks/post-merge").write_text("#!/bin/sh\necho ours too\n", newline="\n")
    r.g(own, "config", "core.hooksPath", ".githooks")
    install(r, root, own, "--mode", "sprint", "--harness", "claude")
    expect((own / ".githooks/pre-commit").read_text(encoding="utf-8") == "#!/bin/sh\necho ours\n", "their pre-commit stays")
    expect((own / ".githooks/post-merge").is_file(), "and their other hook")
    expect(r.g(own, "config", "--get", "core.hooksPath").stdout.strip() == ".githooks", "hooksPath stays .githooks")
    expect((own / ".uak/githooks/commit-msg").is_file(), "the kit's hooks are still placed under .uak/githooks")
    return "%d hooks: %s" % (len(names), ", ".join(names))


TESTS = [both_templates_turn_attribution_off, an_edited_settings_file_gains_only_the_key, a_team_value_for_the_key_is_kept,
         an_unparsable_settings_file_gets_uak_new, settings_are_written_with_lf, every_kit_hook_is_copied]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-settings-attribution-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("SETTINGS_ATTRIBUTION_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
