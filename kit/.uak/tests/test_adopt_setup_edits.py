#!/usr/bin/env python3
"""UAK-470, second half: what the setup commit does with files edited after the adoption, with a damaged record, with
staged work, CRLF checkouts, submodules and clean filters. The fixtures are those of test_adopt_setup_commit.py.
"""
import json
import os
import re
import time

from test_adopt_setup_commit import (CANARY, COMMAND, GIT, BASH, PLACED, decisions, exact, expect, main,
                                     publication, put)

SAYS = "Changed after the adoption and not committed: "


def staged_work_stays_out_of_the_commit(p):
    d = p.new("staged")
    bare = p.remote(d)
    p.install(d, "--adopt", "--no-check")
    put(d, "src/app.txt", "staged edit\n")
    put(d, ".env", CANARY + "\n")
    p.git(d, "add", ".env", "src/app.txt")
    put(d, "src/app.txt", "unstaged edit\n")
    index = p.git(d, "ls-files", "-s", "--", ".env", "src/app.txt")
    publication(p, d)
    expect(p.git(d, "ls-files", "-s", "--", ".env", "src/app.txt") == index, "unrelated index changed")
    exact(set(p.git(d, "diff", "--cached", "--name-only").splitlines()), {".env", "src/app.txt"})
    expect((d / "src/app.txt").read_bytes() == b"unstaged edit\n", "worktree changed")
    expect(p.git(bare, "show", "main:src/app.txt") == "team code\n", "the staged edit escaped")
    expect(not p.git(bare, "ls-tree", "--name-only", "main", ".env").strip(), "staged .env escaped")


def missing_placed_files_stop_both_views(p):
    d = p.new("deleted")
    p.remote(d)
    p.install(d, "--adopt", "--no-check")
    for missing in (".cursor/rules/uak.mdc", ".uak/PROJECT.md"):
        data = (d / missing).read_bytes()
        (d / missing).unlink()
        for args in ((), ("--steps",)):
            out = p.start(d, *args)
            expect(missing in out and "git add" not in out,
                   "name the missing file without a staging command: %s %s" % (missing, args))
        (d / missing).write_bytes(data)
    expect(not p.git(d, "diff", "--cached", "--name-only").strip(), "a diagnostic staged files")


def a_file_removed_in_a_commit_asks_for_nothing(p):
    d = p.new("removed", hook=False)
    p.remote(d)
    p.install(d, "--adopt", "--no-check")
    spec, gone = "--pathspec-from-file=" + PLACED, ".cursor/rules/uak.mdc"
    p.git(d, "add", spec)
    p.git(d, "commit", spec, "-qm", "publish kit")
    p.git(d, "push", "-qu", "origin", "HEAD:main")
    p.git(d, "fetch", "-q", "origin")

    def views():
        return p.start(d), p.start(d, "--steps")

    (d / gone).unlink()
    for out in views():
        expect(gone in out, "a removal nobody committed is still named: " + out[-900:])
    p.git(d, "commit", "-qam", "we do not use Cursor")
    p.git(d, "push", "-q", "origin", "HEAD:main")
    gate, steps = views()
    expect(gone not in gate + steps, "a removal the project committed was asked back: " + gate[-900:] + steps)
    expect(re.search(r"\[x\] \d+\. Publish the kit", steps), "the kit is published: " + steps)
    # A second file gone, not committed: that one is named, not the first.
    other = "AGENTS.md"
    (d / other).unlink()
    for out in views():
        expect("recorded file " + other in out and gone not in out, "name the file that is missing: " + out[-900:])


def a_changed_record_cannot_publish_a_team_file(p):
    d = p.new("changed-record")
    p.remote(d)
    p.install(d, "--adopt", "--no-check")
    put(d, ".env", CANARY + "\n")
    with (d / PLACED).open("ab") as record:
        record.write(b".env\n")
    for args in ((), ("--steps",)):
        out = p.start(d, *args)
        expect(PLACED in out and "git add" not in out, "a changed path list must not authorize the team file")


def an_ignore_rule_after_publication_keeps_the_tracked_project(p):
    d = p.new("tracked-after-ignore", hook=False)
    p.install(d, "--adopt", "--no-check")
    spec = "--pathspec-from-file=" + PLACED
    p.git(d, "add", spec)
    p.git(d, "commit", spec, "-qm", "publish kit")
    project = ".uak/PROJECT.md"
    first = (d / project).read_text(encoding="utf-8") + "\nFirst edit\n"
    put(d, project, first)
    put(d, ".gitignore", "ignored/\n" + project + "\n")
    p.git(d, "commit", "-qm", "edit a tracked project and ignore new copies", "--", project, ".gitignore")
    p.install(d, "--update", "--no-check")
    expect((d / project).read_text(encoding="utf-8") == first, "update overwrote a team edit")
    expect(p.git(d, "ls-files", "--", project).strip() == project, "the project must already be tracked")
    listed = project in (d / PLACED).read_text(encoding="utf-8").splitlines()
    put(d, project, first + "Second edit\n")
    p.git(d, "add", spec)
    staged = project in p.git(d, "diff", "--cached", "--name-only").splitlines()
    expect(listed and staged, "tracked PROJECT.md after --update: listed=%s, staged=%s" % (listed, staged))
    p.git(d, "commit", spec, "-qm", "publish the second edit")
    expect("Second edit" in p.git(d, "show", "HEAD:" + project), "the second edit did not reach HEAD")


def git_add_respects_a_personal_excludes_file(p):
    d = p.new("personal-excludes")
    home = p.tmp / "personal-home"
    ignore = put(home, "ignored-by-user", ".claude/\n")
    config = put(home, ".gitconfig", '[core]\n    excludesFile = "' + ignore.as_posix() + '"\n')
    env = dict(HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home), GIT_CONFIG_GLOBAL=str(config))
    output = p.run(d, BASH, p.pkg.parent / "install.sh", "--adopt", "--no-check", d, env=env)
    sample = ".claude/settings.json"
    expect((d / sample).is_file(), "the kit must install the ignored file")
    expect(p.git(d, "check-ignore", "--", sample, env=env).strip() == sample, "global exclude did not match")
    listed = sample in (d / PLACED).read_text(encoding="utf-8").splitlines()
    expect(not listed, "the publication record lists a file Git will ignore: " + sample)
    p.git(d, "add", "--pathspec-from-file=" + PLACED, env=env)
    expect(not p.git(d, "ls-files", "--", sample, env=env).strip(), "staged an ignored file")
    for text in (output, decisions(d)):
        expect(sample in text and "ignor" in text.lower(), "the ignored path was not reported")


def crlf_project(p, name):
    """A clean checkout under core.autocrlf, the default of Git for Windows: it differs from HEAD only in line endings."""
    d = p.new(name, hook=False)
    p.git(d, "config", "core.autocrlf", "true")
    texts = {"AGENTS.md": "# Team rules\n\nKeep it small.\n", ".claude/settings.json": '{\n  "env": {"TEAM": "yes"}\n}\n',
             ".gitignore": "ignored/\n*.log\n"}
    for path, text in texts.items():
        put(d, path, text)
    p.git(d, "add", "--", *texts)
    p.git(d, "commit", "-qm", "team rules")
    for path in texts:
        (d / path).unlink()
    p.git(d, "checkout", "--", ".")
    for path in texts:  # older than the index: Git trusts its record of the file and does not read it again
        os.utime(d / path, (time.time() - 60,) * 2)
    p.git(d, "update-index", "-q", "--refresh")
    before = {path: (d / path).read_bytes() for path in texts}
    expect(all(before[n] == t.replace("\n", "\r\n").encode() for n, t in texts.items()), "the fixture needs CRLF files")
    expect(not p.git(d, "status", "--porcelain").strip(), "the fixture starts clean")
    return d, before


def a_crlf_checkout_keeps_its_proposals(p):
    d, before = crlf_project(p, "crlf")
    p.install(d, "--adopt", "--no-check")
    patch = d / ".uak/adopt/proposed.patch"
    expect(patch.is_file(), "a clean CRLF checkout got no proposal")
    content = patch.read_bytes()
    exact({n for n in before if ("a/%s b/%s" % (n, n)).encode() in content}, set(before))
    expect("by hand" not in decisions(d), "no manual merge for a file HEAD has: " + decisions(d))
    expect(all((d / n).read_bytes() == before[n] for n in before), "adoption changed a team file")
    p.git(d, "apply", ".uak/adopt/proposed.patch")
    rules = (d / ".gitignore").read_text(encoding="utf-8").splitlines()
    expect({"ignored/", "*.log", ".env"} <= set(rules), "the kit's ignore rules: %r" % rules)
    settings = json.loads((d / ".claude/settings.json").read_text(encoding="utf-8"))
    expect(settings.get("env", {}).get("TEAM") == "yes" and settings.get("hooks"), "the settings were not merged")
    expect(".uak/AGENTS.kit.md" in (d / "AGENTS.md").read_text(encoding="utf-8"), "AGENTS.md has no pointer")


def a_private_edit_of_a_crlf_checkout_is_not_proposed(p):
    d, before = crlf_project(p, "crlf-private")
    p.git(d, "update-index", "--assume-unchanged", "AGENTS.md")
    (d / "AGENTS.md").write_bytes(before["AGENTS.md"] + CANARY.encode() + b"\r\n")
    p.install(d, "--adopt", "--no-check")
    patch = d / ".uak/adopt/proposed.patch"
    expect(patch.is_file(), "the two files HEAD has get their proposal")
    content = patch.read_bytes()
    expect(CANARY.encode() not in content and b"a/AGENTS.md b/AGENTS.md" not in content, "a private edit was proposed")
    expect("AGENTS.md is yours" in decisions(d), "name the file to merge by hand")


def an_uncommitted_edit_of_a_kit_file_is_not_published(p):
    d = p.new("edited", hook=False)
    bare = p.remote(d)
    p.install(d, "--adopt", "--no-check")
    name, rules = ".claude/settings.json", (d / "AGENTS.md").read_bytes()
    says = "Changed after the adoption and not committed: "
    settings = json.loads((d / name).read_text(encoding="utf-8"))
    settings["env"] = {"K": CANARY}
    put(d, name, json.dumps(settings))
    (d / "AGENTS.md").write_bytes(rules + b"\nOne more rule.\n")
    for args in ((), ("--steps",)):
        out = p.start(d, *args)
        both = re.search(re.escape(says) + r"([^\n]*)\. Commit each", out)
        expect(both and set(both[1].split(", ")) == {name, "AGENTS.md"}, "name each edited file: " + out[-900:])
        expect("git add" not in out and CANARY not in out, "no line and no content: " + out[-900:])
    # A file the kit's own steps write (init-smoke, the plan) is no reason to stop, and neither are CRLF line endings.
    put(d, name, json.dumps({k: v for k, v in settings.items() if k != "env"}))
    p.git(d, "add", name)
    p.git(d, "commit", "-qm", "our settings", "--", name)
    put(d, ".uak/bin/smoke-project", "#!/bin/sh\ntrue\n")
    (d / "AGENTS.md").write_bytes(rules.replace(b"\n", b"\r\n"))
    expect(COMMAND in p.start(d), "a committed edit does not stop the line")
    spec = "--pathspec-from-file=" + PLACED
    p.git(d, "add", spec)
    p.git(d, "commit", spec, "-qm", "chore: uak setup")
    p.git(d, "push", "-qu", "origin", "HEAD:main")
    p.run(bare, GIT, "grep", "-l", "-F", "-e", CANARY, "main", "--", allowed=(1,))
    # Published: an edit in progress asks for nothing until there is something to publish again.
    put(d, name, json.dumps(settings))
    gate, steps = p.start(d), p.start(d, "--steps")
    expect(says not in gate + steps and re.search(r"\[x\] \d+\. Publish the kit", steps), "a TODO for work in progress: " + gate[-900:])
    put(d, ".uak/PROJECT.md", (d / ".uak/PROJECT.md").read_text(encoding="utf-8") + "\nnote\n")
    out = p.start(d)
    expect(says in out and "git add" not in out, "the next line would publish the edit: " + out[-900:])


def each_refusal_has_its_own_spanish(p):
    text = (p.pkg / ".uak/bin/lib/workspace.js").read_text(encoding="utf-8")
    rows = json.loads(re.sub(r",\s*\]", "]", re.search(r"var GATE = (\[[\s\S]*?\n  \]);", text).group(1)))
    source = (p.pkg / ".uak/bin/start").read_text(encoding="utf-8")
    refusals = [m.replace("$absent", "AGENTS.md") for m in re.findall(r'push_cmd="([^"]*before publishing\.)"', source)]
    expect(len(refusals) == 4, "the refusals of start: %r" % refusals)
    for line in refusals:
        for shown in (line, "the kit cannot be published yet: " + line):
            hit = [es for rx, es in rows if re.fullmatch(rx, shown)]
            expect(hit and "antes de publicar" in hit[0], "no whole Spanish sentence for " + shown)


def files_in_a_submodule_are_left_out(p):
    """.claude is a submodule, .cursor one with nothing checked out, .codex a repository of its own that Git does not know."""
    d = p.new("submodule", hook=False)
    bare, other = p.remote(d), p.new("other", hook=False)
    p.git(d, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", other.as_posix(), ".claude")
    commit = p.git(other, "rev-parse", "HEAD").strip()
    p.git(d, "update-index", "--add", "--cacheinfo", "160000," + commit + ",.cursor")
    p.git(d, "commit", "-qm", "two submodules")
    (d / ".cursor").mkdir()
    p.git(d, "clone", "-q", other.as_posix(), (d / ".codex").as_posix())
    out = p.run(d, BASH, p.pkg.parent / "install.sh", "--adopt", "--no-check", d, allowed=(0, 1))
    expect("Next: cd " in out and not (d / ".uak/ADOPTING").exists(), "the adoption must finish: " + out[-500:])
    folders = (".claude", ".codex", ".cursor")
    expect((d / ".claude/settings.json").is_file(), "the files are installed there, as before")
    names = (d / PLACED).read_text(encoding="utf-8").splitlines()
    expect("AGENTS.md" in names and not [n for n in names if n.startswith(folders)], "the record holds only the project's own files")
    for text in (out, decisions(d)):
        said = [line for line in text.splitlines() if "submodule" in line and "not be published" in line]
        expect(len(said) == 1 and all("`" + f + "`" in said[0] for f in folders), "one line that names the folders: %r" % said)
    publication(p, d)
    tree = p.git(bare, "ls-tree", "-r", "main").splitlines()
    expect(any(line.endswith("\t.uak/PROJECT.md") for line in tree), "the kit was not published")
    exact({line for line in tree if line.split("\t")[1].startswith(folders)},
          {"160000 commit %s\t%s" % (commit, f) for f in (".claude", ".cursor")})


def an_update_says_only_what_is_missing(p):
    d = p.new("true-words", hook=False, tracked_ignore=False)
    p.install(d, "--adopt", "--no-check")
    settings, rules, codex = ".claude/settings.json", ".gitignore", ".codex/hooks.json"
    team = json.loads((d / settings).read_text(encoding="utf-8"))
    team["env"] = {"K": CANARY}
    team["hooks"]["PreToolUse"][0]["matcher"] += "|Write"
    put(d, settings, json.dumps(team))
    kit_rules = (d / rules).read_text(encoding="utf-8")
    put(d, rules, (kit_rules + "# " + CANARY + "\n").replace("\n", "\r\n"))
    hooks = json.loads((d / codex).read_text(encoding="utf-8"))
    hooks["hooks"]["Stop"] = []
    put(d, codex, json.dumps(hooks))
    put(d, "AGENTS.md", CANARY + "\nRead .uak/AGENTS.kit.md\n")
    put(d, ".claude/CLAUDE.md", CANARY + "\r\n@../.uak/AGENTS.kit.md\r\n")
    before = {n: (d / n).read_bytes() for n in (settings, rules, codex, "AGENTS.md", ".claude/CLAUDE.md")}
    for text in (p.install(d, "--update", "--no-check"), decisions(d)):
        expect("NOT active" not in text, "the guard's hooks are in each file: " + text[-900:])
        expect("missing rules" not in text and "AGENTS.md is yours" not in text and "CLAUDE.md is yours" not in text,
               "nothing is missing there: " + text[-900:])
        expect(codex + " is yours" in text, "a hook of the kit is missing in " + codex)
        expect(settings + " is yours" in text, "the kit's matcher was changed in " + settings)
        expect(CANARY not in text, "a content was printed")
    # Now the guard and one rule are really gone.
    team["hooks"]["PreToolUse"] = team["hooks"]["PreToolUse"][1:]
    put(d, settings, json.dumps(team))
    lines = kit_rules.splitlines()
    gone = next(line for line in lines if line == ".env")
    put(d, rules, "\n".join(line for line in lines if line != gone) + "\n# " + CANARY + "\n")
    for text in (p.install(d, "--update", "--no-check"), decisions(d)):
        expect("NOT active in Claude Code" in text and "NOT active in Codex" not in text, "only Claude Code lost it: " + text[-900:])
        expect("missing rules" in text and "\n      " + gone + "\n" in text, "name the missing rule: " + text[-900:])
        expect(len(re.findall(r"(?m)^      \S", text.split("missing rules", 1)[1].split("\n- ", 1)[0])) == 1, "only the missing rule")
        expect(CANARY not in text, "a content was printed")
    # A key of the team's alone asks for nothing.
    team = json.loads((p.pkg / ".uak/settings/settings.marathon.json").read_text(encoding="utf-8"))
    team["cleanupPeriodDays"] = 30
    put(d, settings, json.dumps(team))
    for text in (p.install(d, "--update", "--no-check"), decisions(d)):
        expect(settings not in text, "nothing of the kit is missing in " + settings + ": " + text[-900:])
    expect(all((d / n).read_bytes() == before[n] for n in before if n not in (settings, rules)), "the update changed a team file")


def named(p, d, *names):
    """Both views name exactly these files and print no line."""
    for args in ((), ("--steps",)):
        out = p.start(d, *args)
        both = re.search(re.escape(SAYS) + r"([^\n]*)\. Commit each", out)
        expect(both and set(both[1].split(", ")) == set(names), "name %r: %s" % (names, out[-900:]))
        expect("git add" not in out and CANARY not in out, "no line and no content: " + out[-900:])


def an_edit_of_the_sums_is_named(p):
    d = p.new("sums", hook=False)
    p.remote(d)
    p.install(d, "--adopt", "--no-check")
    sums = ".uak/adopt/installed.sha"
    data = (d / sums).read_bytes()
    for more in (b"# " + CANARY.encode() + b"\n", b"0" * 64 + b"  " + CANARY.encode() + b"\n"):
        (d / sums).write_bytes(data + more)
        named(p, d, sums)
    (d / sums).write_bytes(data.replace(b"\n", b"\r\n"))
    expect(COMMAND in p.start(d), "line endings are no edit")
    # An edited list is named alone: the sums are as the adoption wrote them.
    (d / sums).write_bytes(data)
    listed = ".uak/installed-files.txt"
    put(d, listed, (d / listed).read_text(encoding="utf-8") + CANARY + "\n")
    named(p, d, listed)


def a_committed_edit_under_a_clean_filter_is_committed(p):
    d = p.new("filter", hook=False)
    p.remote(d)
    put(d, ".gitattributes", "AGENTS.md filter=up\n")
    p.git(d, "add", ".gitattributes")
    p.git(d, "commit", "-qm", "attributes")
    p.git(d, "config", "filter.up.clean", "tr a-z A-Z")
    p.install(d, "--adopt", "--no-check")
    rules = (d / "AGENTS.md").read_text(encoding="utf-8") + "\nour rule\n"
    put(d, "AGENTS.md", rules)
    named(p, d, "AGENTS.md")
    p.git(d, "add", "AGENTS.md")
    p.git(d, "commit", "-qm", "our rule", "--", "AGENTS.md")
    expect("OUR RULE" in p.git(d, "show", "HEAD:AGENTS.md"), "the fixture's filter ran")
    out = p.start(d)
    expect(COMMAND in out and SAYS not in out, "the edit is committed: " + out[-900:])
    # Git's own answer is not enough: it does not look at a file marked assume-unchanged, and git add publishes it.
    put(d, "AGENTS.md", rules + CANARY + "\n")
    p.git(d, "update-index", "--assume-unchanged", "AGENTS.md")
    named(p, d, "AGENTS.md")


TESTS = [staged_work_stays_out_of_the_commit, missing_placed_files_stop_both_views, a_changed_record_cannot_publish_a_team_file,
         an_ignore_rule_after_publication_keeps_the_tracked_project, git_add_respects_a_personal_excludes_file,
         a_crlf_checkout_keeps_its_proposals, a_private_edit_of_a_crlf_checkout_is_not_proposed,
         a_file_removed_in_a_commit_asks_for_nothing, an_uncommitted_edit_of_a_kit_file_is_not_published,
         each_refusal_has_its_own_spanish, files_in_a_submodule_are_left_out, an_update_says_only_what_is_missing,
         an_edit_of_the_sums_is_named, a_committed_edit_under_a_clean_filter_is_committed]


if __name__ == "__main__":
    # Each case has a project of its own and none uses Projects.incident: three at a time (Windows: one).
    raise SystemExit(main(TESTS, "ADOPT_SETUP_EDITS_RESULT", jobs=1 if os.name == "nt" else 3))
