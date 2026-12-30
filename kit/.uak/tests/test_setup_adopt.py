#!/usr/bin/env python3
"""UAK-345: the setup page adopts an existing repository. install_command builds `install.sh --adopt [--pilot P]`, refuses a
hackathon with it (UAK-335's sentence) and a pilot that is no plain path; and the page's own install request, on a throwaway
project with history, own tests, CI, hook, README and AGENTS.md, changes no file of the team's. The page: which rows and which
option it shows are pure functions run under node; the option, the Install screen and the count of proposals that stays until
the person goes on are driven in Chromium (SKIP without one, rule 9 of the repository's AGENTS.md)."""
import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_setup_feedback as tf  # noqa: E402
import test_setup_guide as guide  # noqa: E402
import test_setup_language as language  # noqa: E402
import test_setup_wizard as wizard  # noqa: E402

SPRINT = "adoption installs marathon; a hackathon starts a new repository with --mode sprint"
BASE = {"mode": "marathon", "harness": ["claude", "codex"], "stack": "none", "blackbox": False, "solo": True}


def expect(ok, what):
    if not ok:
        raise AssertionError(what)


def built(root, options):
    """(the command, None) or (None, the refusal's words)."""
    try:
        return wizard.MODULE.install_command(root.parent / "install.sh", "/p", options), None
    except ValueError as exc:
        return None, str(exc)


def install_command_builds_adopt(root, tmp):
    plain, why = built(root, BASE)
    expect(plain and "--adopt" not in plain and "--pilot" not in plain and plain[2:4] == ["--mode", "marathon"], "without adopt, as before: %s %s" % (plain, why))
    expect(built(root, dict(BASE, adopt=False))[0] == plain, "adopt false is a plain install")
    cmd, why = built(root, dict(BASE, adopt=True))
    expect(cmd and cmd[2] == "--adopt" and cmd[-1] == "/p" and "--pilot" not in cmd, "adopt: %s %s" % (cmd, why))
    expect(cmd[cmd.index("--harness") + 1] == "claude,codex" and "--solo" in cmd and "--no-blackbox" in cmd, "with the other choices: %s" % cmd)
    # The page's runner stops an install at 120 s; the project's own check, 300 s by default, must end before (seen: a slow
    # suite left the adoption killed half way and the page saying "The operation stopped").
    expect("--check-timeout" in cmd and int(cmd[cmd.index("--check-timeout") + 1]) <= 60, "the project's own check is bounded: %s" % cmd)
    expect("--check-timeout" not in plain, "only an adoption runs it")
    for pilot in ("server/", "server/,web/app.py", "-", "a_b-c.d/e"):
        cmd, why = built(root, dict(BASE, adopt=True, pilot=pilot))
        expect(cmd and cmd[2:5] == ["--adopt", "--pilot", pilot], "pilot %r: %s %s" % (pilot, cmd, why))
    for pilot in ("", "/etc", "../x", "a//b", "a b", "a;id", "$(id)", "a,", ",a", "a\nb", "a\n", "\u00e1/", 3, None, ["a"]):
        cmd, why = built(root, dict(BASE, adopt=True, pilot=pilot))
        expect(cmd is None and "letters, digits" in why, "pilot %r is refused: %s %s" % (pilot, cmd, why))
    expect(built(root, dict(BASE, pilot="server/"))[0] is None, "a pilot belongs to an adoption")
    expect(built(root, dict(BASE, adopt="yes"))[0] is None, "adopt is true or false")
    expect(built(root, dict(BASE, adopt=True, extra="x"))[0] is None, "an unknown option is refused as before")


def adopt_with_sprint_is_refused(root, tmp):
    cmd, why = built(root, dict(BASE, mode="sprint", adopt=True))
    expect(cmd is None and why == SPRINT, "UAK-335's sentence: %s %s" % (cmd, why))
    expect(SPRINT in (root / ".uak/bin/lib/adopt.sh").read_text(encoding="utf-8"), "it is the installer's own sentence")
    expect(built(root, dict(BASE, mode="sprint"))[0], "a plain hackathon install is as before")


def team_project(tmp):
    """A repository with history, own tests, CI, a hook in .git/hooks, README and AGENTS.md."""
    top = tmp / "team project"
    files = {"README.md": "# Shop\n", "AGENTS.md": "# Our rules\nBe kind.\n", ".gitignore": "node_modules/\n",
             "package.json": '{"name": "shop", "scripts": {"test": "node test.js"}}\n', "test.js": "process.exit(0)\n",
             ".github/workflows/ci.yml": "name: ci\non: push\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - run: npm test\n",
             "server/app.js": "module.exports = 1\n"}
    for name, text in files.items():
        (top / name).parent.mkdir(parents=True, exist_ok=True)
        (top / name).write_bytes(text.encode("utf-8"))

    def git(*args):
        done = subprocess.run(["git", "-C", str(top), "-c", "user.name=Ana", "-c", "user.email=ana@example.invalid"] + list(args),
                              capture_output=True, text=True, timeout=60)
        expect(done.returncode == 0, "git %s: %s" % (args, done.stderr))
        return done.stdout
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "first")
    git("commit", "-q", "--allow-empty", "-m", "second")
    hook = top / ".git/hooks/pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_bytes(b"#!/bin/sh\nexit 0\n")
    hook.chmod(0o755)
    return top, git, [top / n for n in files] + [hook]


def the_page_adopts_an_existing_repository(root, tmp):
    if not (root.parent / "install.sh").is_file():
        print("  note: no installer beside this package")
        return
    top, git, files = team_project(tmp)
    sums = {str(p): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mode) for p in files}
    with wizard.LiveServer(str(top), installer=root.parent / "install.sh") as srv:
        expect(wizard.request(srv, "POST", "/api/inspect", {"target": str(top)})[0] == 200, "the folder is read")
        began = time.monotonic()
        status, body, _ = wizard.request(srv, "POST", "/api/install", dict(BASE, adopt=True))
        expect(status == 202, "the install request is taken: %s %s" % (status, body))
        srv.worker.join(290)
        state = json.loads(wizard.request(srv, "GET", "/api/status")[1].decode("utf-8"))
        print("  adopted in %.1f s" % (time.monotonic() - began))
    expect(state["installed"] and not state["error"], "installed: %s %s" % (state["error"], state["details"][-1500:]))
    changed = [n for n, s in sums.items() if (hashlib.sha256(Path(n).read_bytes()).hexdigest(), Path(n).stat().st_mode) != s]
    expect(not changed, "no file of the team's was changed: %s" % changed)
    expect((top / ".uak/ADOPTION.md").is_file() and (top / ".uak/ADOPTED").is_file(), "the adoption's page is there")
    expect("no file that was there was changed" in state["details"] and "proposal(s)" in state["details"],
           "the page gets the count of proposals: %s" % state["details"][-600:])
    expect(not git("diff", "--name-only", "HEAD").strip(), "git sees no change in a tracked file")
    if not shutil.which("node"):
        print("  note: no node: the page's list was not compared with the files written")
        return
    # What was written against what the page lists: no new name at the top of the project that the list leaves out.
    rows = under_node(root, "return adoptRows({files: {}, tools: ['claude', 'codex']}, 'x');")
    listed = {word.rstrip("/") for row in rows if row[0] == "add" for word in row[1].split()}
    tops = {n.split("/")[0] for n in git("ls-files", "--others", "--exclude-standard").splitlines()}
    expect(tops and tops <= listed, "written and not in the page's list: %s" % sorted(tops - listed))


# ---- the page ----------------------------------------------------------------------------------------------------------
MAYBE = ("AGENTS.md", ".mcp.json", ".gitattributes", ".gitignore")
PURE = ("adoptOffered", "adoptResult", "adoptRows", "adoptSays", "hooksFact", "adoptRefusal")
ADOPTED = "Adopted '/p/tienda': no file that was there was changed (394 new files, 2 proposal(s))."


def report_line(root, check):
    """What .uak/ADOPTION.md says of the project's own check, in the writer's own words (adopt_write.py)."""
    spec = importlib.util.spec_from_file_location("setupadopt_write", str(root / ".uak/bin/lib/adopt_write.py"))
    writer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(writer)
    return writer.check_line({"check": check}, {})


class NoBrowser(Exception):
    """A case that needs Chromium and finds none: main prints `SKIP name (no browser)`."""


def under_node(root, scenario, lang="en", more=()):
    """SCENARIO run under node with workspace.js and the page's pure functions alone (no DOM)."""
    node = shutil.which("node")
    if not node:
        raise NoBrowser("no node")
    code = tf.script((root / ".uak/bin/lib/setup.html").read_text(encoding="utf-8"))
    missing = [n for n in PURE if "function %s(" % n not in code]
    expect(not missing, "the page has the functions that decide what an adoption shows: missing %s" % missing)
    sources = [(root / ".uak/bin/lib/workspace.js").read_text(encoding="utf-8"), "var UAKWorkspace = window.UAKWorkspace;"]
    sources += re.findall(r"var OWN_HOOKS = \"[^\"]+\";", code) + [tf.page_function(code, n) for n in PURE + tuple(more)]
    done = subprocess.run([node, "-e", tf.NODE_PROGRAM], text=True, encoding="utf-8", capture_output=True, timeout=60,
                          input=json.dumps({"language": lang, "sources": sources, "tree": [], "scenario": scenario, "reduced": False}))
    expect(done.returncode == 0, "the page's functions run: %s" % done.stderr[-1500:])
    return json.loads(done.stdout)


def the_install_rows_for_adoption_list_new_files_only(root, tmp):
    out = under_node(root, """
      var k = {files: {base: 200, ".claude": 100, ".codex": 9}, tools: ["claude", "codex"]}, old = {detected: {repo: "existing"}};
      function offer(d, extra, mode, tried) { return adoptOffered(Object.assign({detected: d}, extra), mode, tried); }
      return {both: adoptRows(k, "tienda"), after: adoptRows(k, "tienda", true), claude: adoptRows({files: {}, tools: ["claude"]}, "tienda"),
        offer: [offer({repo: "existing"}, {}, "marathon"), offer({repo: "existing"}, {can_repair: true}, "marathon", true)],
        never: [offer({repo: "existing"}, {}, "sprint"), offer({repo: "existing"}, {}, ""), offer({repo: "new"}, {}, "marathon"),
          offer({repo: ""}, {}, "marathon"), adoptOffered({}, "marathon"), offer({repo: "existing"}, {installed: true}, "marathon", true),
          offer({repo: "existing"}, {can_repair: true}, "marathon", false)],
        read: adoptResult("npm said (9 new files, 9 proposal(s)).\\n" + %s + "\\nNext: cd x"), windows: adoptResult(%s + "\\r\\n"),
        red: adoptResult(%s + "\\n- The project's own check `npm test`: it is red on HEAD (exit 1): the adapter is written").tests,
        pass: adoptResult(%s + "\\n- The project's own check `npm test`: it passes on HEAD, and").tests,
        cut: adoptResult("  ! the project's own check did not end within 60 s (--check-timeout): it was stopped\\n" + %s),
        none: [adoptResult(""), adoptResult(undefined), adoptResult("adopt: commit or stash first"), adoptResult("x " + %s)]};
    """ % ((json.dumps(ADOPTED),) * 6))
    # The report's own words, every way the check can end: a missing tool is named only where the report names it (UAK-496).
    odd = "npm test: it passes on HEAD"
    for check, state, tool in (({"command": "npm test", "result": "pass"}, "pass", ""), ({"command": odd, "result": "red", "exit": 1}, "red", ""),
                               ({"command": "npm test", "result": "red", "exit": 127, "tool": "jest"}, "lacks", "jest"),
                               ({"command": odd, "result": "missing-tool", "exit": 1, "tool": "pytest"}, "lacks", "pytest"),
                               ({"command": "pytest", "result": "missing-tool", "tool": "pytest"}, "absent", "pytest"), (None, "", "")):
        line = report_line(root, check)
        got = under_node(root, "return adoptResult(%s);" % json.dumps(ADOPTED + "\n# Adoption\n" + line + "\n"))
        expect(got == {"files": "394", "proposals": "2", "tests": state, "tool": tool, "kept": []}, "the page reads %r: %s" % (line, got))
    rows = out["both"]
    kinds = {r[0] for r in rows[1:]}
    expect(rows[0] == ["", "tienda/", ""] and kinds == {"add", "keep"}, "new files and what is kept, no changed file: %s" % rows)
    kept = [r for r in rows if r[0] == "keep"]
    expect(kept == [["keep", "  your files", "none changed"]], "one line says that none of theirs changes: %s" % kept)
    text = json.dumps(rows)
    expect("lines added" not in text and ".uak-new" not in text, "nothing is added to a file of theirs: %s" % rows)
    for name in MAYBE:   # files a team may have: a new one is placed only where there is none, and after the run it is said in the past
        for when, words in (("both", "only if missing"), ("after", "if they were missing")):
            shown = [r for r in out[when] if name in r[1].split()]
            expect(len(shown) == 1 and shown[0][0] == "add" and shown[0][2] == words, "%s is placed only where there is none: %s" % (name, shown))
    for part in (".uak/", ".claude/", ".codex/", ".agents/", ".github/"):
        expect(part in text, "%s is in the list of new files: %s" % (part, rows))
    expect(".agents/" not in json.dumps(out["claude"]) and ".codex/" not in json.dumps(out["claude"]), "Claude Code alone: %s" % out["claude"])
    expect(out["offer"] == [True, True] and not any(out["never"]), "who is offered it: %s %s" % (out["offer"], out["never"]))
    want = {"files": "394", "proposals": "2", "tests": "", "tool": "", "kept": []}
    expect(out["read"] == want and out["windows"] == want and out["cut"] == dict(want, tests="cut"), "the installer's line is read: %s" % out)
    expect((out["red"], out["pass"]) == ("red", "pass"), "how the project's own test ended: %s" % out)
    writer = (root / ".uak/bin/lib/adopt_write.py").read_text(encoding="utf-8")
    for words in ("- The project's own check", '"it passes on HEAD', '"it is red on HEAD'):
        expect(words in writer, "the page reads the report's own words: %r" % words)
    expect(out["none"] == [None] * 4, "nothing is said to be adopted without that line: %s" % out["none"])
    adopt = (root / ".uak/bin/lib/adopt.sh").read_text(encoding="utf-8")
    for words in ("no file that was there was changed (", " new files, $ad_np proposal(s)).", "! the project's own check did not end within ",
                  'ad_refuse "commit or stash first', "~ AGENTS.md is yours: kept; ", '~ $(ad_clean "$ad_p") is yours: kept; '):
        expect(words in adopt, "the page reads the installer's own words: %r" % words)
    # After the run, a file the installer says it kept was there before: it is not in the list of what was written.
    lines = "  ~ AGENTS.md is yours: kept; the kit's rules are\\n  ~ .gitignore is yours: kept; the kit's change\\n  ! .claude/settings.json is yours: kept, so\\n"
    got = under_node(root, 'var r = adoptResult("%s" + %s); return [r.kept, adoptRows({files: {}, tools: ["claude"]}, "x", true, r.kept)];' % (lines, json.dumps(ADOPTED)))
    expect(got[0] == ["AGENTS.md", ".gitignore", ".claude/settings.json"], "the files it kept are read: %s" % got[0])
    said = {name: [r[0], r[2]] for r in got[1] for name in r[1].split() if name in MAYBE}
    expect(said == {"AGENTS.md": ["keep", "already there"], ".gitignore": ["keep", "already there"], ".mcp.json": ["add", "if they were missing"],
                    ".gitattributes": ["add", "if they were missing"]}, "written, or there before: %s" % said)
    spanish = under_node(root, "return adoptRows({files: {}, tools: ['codex']}, 'tienda');", "es")
    expect("engine" not in json.dumps(spanish) and "motor" in json.dumps(spanish), "in Spanish: %s" % spanish)


def the_words_after_an_adoption_fit_what_happened(root, tmp):
    says = under_node(root, """var out = {}; function s(p, tests) { return adoptSays({proposals: p, tests: tests, tool: "jest"}); }
      ["0", "1", "2"].forEach(function (p) { out[p] = s(p, "pass"); });
      ["cut", "red", "lacks", "absent", ""].forEach(function (t) { out[t || "none"] = s("2", t); });
      return out;""")
    expect(says["0"]["read"] is None and says["0"]["count"] == "There is nothing to apply.", "no proposal, nothing to read: %s" % says["0"])
    expect(says["1"]["read"] == ["Read it in", "Open this file in your editor. The proposal has the command that applies it."], "one: %s" % says["1"])
    expect(says["2"]["read"] == ["Read them in", "Open this file in your editor. Each proposal has the command that applies it."], "two: %s" % says["2"])
    for name in ("red", "lacks"):   # tests that did not pass never look like the ones that did, and say what to do
        expect(says[name]["tests"][0] == "did not pass" and "un them" in says[name]["tests"][1], "%s: %s" % (name, says[name]))
    expect("to see what it is, and fix it" in says["red"]["tests"][1] and "You can continue" in says["red"]["tests"][1], "the next step: %s" % says["red"])
    expect(not any(says[n]["tests"][0] for n in ("2", "cut", "absent", "none")), "no red mark on what did not fail: %s" % says)
    expect(".uak/ADOPTION.md" in says["none"]["tests"][1], "the file is named, with or without its row: %s" % says["none"])
    # "Nothing was written" is said for one refusal alone, the one that comes before the first file.
    dirty = "adopt: commit or stash first: adoption compares with HEAD"
    refused = under_node(root, """return [["x", %s], ["", %s], ["x", ""], ["x", undefined], ["x", "adopt: stopped half way: .uak/ADOPTING lists what was written"],
      ["x", "Timed out after 120 seconds"], ["x", "it said: adopt: commit or stash first"]].map(function (e) { return !!adoptRefusal({error: e[0], details: e[1]}); });"""
                         % (json.dumps("a line\n" + dirty), json.dumps(dirty)))
    expect(refused == [True] + [False] * 6, "changes without a commit, and no other error: %s" % refused)
    # The kit's hook is a file the install writes: no command names it before.
    hooks = under_node(root, """return ["git hooks of its own", "Husky", ""].map(function (h) { return [hooksFact(h, false), hooksFact(h, true)]; });""")
    script = "bash .uak/githooks/pre-commit"
    expect(not any(script in json.dumps(before) for before, _ in hooks), "before the install, no line to paste: %s" % hooks)
    expect(hooks[0][1][1] == script and script in hooks[1][1][0], "after it, the line: %s" % hooks)
    expect(all("Once the kit is installed, this screen has the line" in h[0][0] for h in hooks[:2]) and "Husky" in hooks[1][0][0], "and what will be offered: %s" % hooks)
    expect(hooks[2][0] == hooks[2][1] and "secret scan" in hooks[2][0][0], "no hooks: as before: %s" % hooks[2])


# An installer that answers at once, or after a while, with what the real one prints; it writes only what the page looks for.
FAKE = r"""#!/usr/bin/env bash
set -u
here=$(cd "$(dirname "$0")" && pwd)
for target in "$@"; do :; done
printf '%s\n' "$*" >> "$here/calls"
sleep "$(cat "$here/wait")"
if [ "$(cat "$here/how")" = dirty ]; then
  case " $* " in
    *" --adopt "*) echo "adopt: commit or stash first: adoption compares with HEAD (a tracked file of $target has uncommitted changes)" >&2 ;;
    *) echo "install: a file is in the way" >&2 ;;
  esac
  exit 2
fi
mkdir -p "$target/.uak/bin"
if [ "$(cat "$here/how")" = half ]; then
  printf '.uak/bin/uak\n' > "$target/.uak/ADOPTING"
  echo "adopt: stopped half way: .uak/ADOPTING lists what was written" >&2
  exit 1
fi
printf '# Project\n\n```text\nMode: marathon\n```\n' > "$target/.uak/PROJECT.md"
printf '#!/bin/sh\n' > "$target/.uak/bin/uak"
cp "$here/VERSION" "$target/.uak/VERSION"
[ "$(cat "$here/how")" != cut ] || echo "  ! the project's own check did not end within 60 s (--check-timeout): it was stopped with its group; UNVERIFIED"
n=3; case "$(cat "$here/how")" in lacks) n=1;; none) n=0;; esac
echo "Adopted '$target': no file that was there was changed (12 new files, $n proposal(s))."
[ ! -f "$here/report" ] || cat "$here/report"
"""


def fake_installer(root, folder, how, wait="0"):
    folder.mkdir()
    (folder / "install.sh").write_bytes(FAKE.encode("utf-8"))
    for name, text in (("how", how), ("wait", wait)):
        (folder / name).write_bytes(text.encode("utf-8"))
    shutil.copyfile(str(root / ".uak/VERSION"), str(folder / "VERSION"))
    return folder / "install.sh"


SCREEN = "document.querySelector('.screen[data-on]').dataset.screen"
HINT = "#screen-install .wz-main > .hint"
LOOK = """function (q) { var s = getComputedStyle(document.querySelector(q)); return [parseFloat(s.fontSize), Number(s.fontWeight), s.backgroundColor, s.color]; }"""
FITS = "document.documentElement.scrollWidth <= innerWidth"


def opened(browser, srv, width=1280, locale="en-US"):
    page = browser.new_context(viewport={"width": width, "height": 844 if width < 600 else 800}, reduced_motion="reduce", locale=locale).new_page()
    page.goto("http://127.0.0.1:%d/#code=%s" % (srv.server_port, srv.new_code()))
    page.wait_for_selector("#content:not([data-loading])")
    page.wait_for_selector("#found li")
    return page


def chosen(page):
    page.click("#project-continue")
    page.wait_for_selector("#screen-install[data-on]")


def the_option_and_the_proposals_stay_in_sight(root, tmp):
    found = guide.chromium()
    if not found:
        raise NoBrowser()
    sync_playwright, kwargs = found
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"], **kwargs)
        # 1. The real installer, slow enough for the page to see it run: the option, the screen before and after.
        if (root.parent / "install.sh").is_file():
            (tmp / "a").mkdir()
            top, git, files = team_project(tmp / "a")
            with wizard.LiveServer(str(top), installer=root.parent / "install.sh") as srv:
                page = opened(browser, srv)
                expect(page.is_visible("#adopt-choice") and page.is_checked("#adopt"), "a repository with commits: offered, and chosen with Product")
                expect(page.is_checked("input[name=mode][value=marathon]"), "with marathon")
                gaps = page.evaluate("""["#adopt-choice", "fieldset:has(#mode-options)"].map(function (q) { var f = document.querySelector(q);
                  return Math.round(f.querySelector(".choice").getBoundingClientRect().top - f.querySelector("legend").getBoundingClientRect().bottom); })""")
                expect(gaps[0] == gaps[1], "the same space under both titles: %s px" % gaps)
                page.check("input[name=mode][value=sprint]")
                expect(not page.is_visible("#adopt-choice"), "a hackathon is not adopted")
                expect("lines added" in page.inner_text("#win-project-body"), "the hackathon's own list")
                page.check("input[name=mode][value=marathon]")
                expect("lines added" not in page.inner_text("#win-project-body"), "the window lists new files only")
                page.uncheck("#adopt")
                expect("lines added" in page.inner_text("#win-project-body"), "without it, the window says which file gets lines")
                expect("changes none of yours" not in page.inner_text("#project-says"), "and the first sentence does not promise more")
                page.check("#adopt")
                expect("changes none of yours" in page.inner_text("#project-says"), "with it, it does")
                chosen(page)
                facts = page.inner_text("#install-facts")
                expect("None will be changed" in facts and "60 seconds" in facts and ".uak-new" not in facts, "before: %s" % facts)
                expect("Your own git hooks are not changed" in facts and "of its own" not in facts, "hooks with no manager have a sentence: %s" % facts)
                expect("githooks/pre-commit" not in facts and not page.query_selector("#install-facts button"), "no line to paste before the file exists: %s" % facts)
                expect(page.is_visible(HINT), "what installing does not do is said before")
                page.click("#install")
                until = time.monotonic() + 110
                while srv.state["phase"] not in ("installed", "error") and time.monotonic() < until:
                    page.wait_for_timeout(200)
                page.wait_for_selector("#adopt-proposals", timeout=10000)
                page.wait_for_timeout(1600)
                expect(page.evaluate(SCREEN) == "install", "the page waits for the person: %s" % page.evaluate(SCREEN))
                facts = page.inner_text("#install-facts")
                count = re.search(r"\((\d+) new files, (\d+) proposal", srv.state["details"])
                expect(re.search(r"Proposals for you\s+%s changes? to your files" % count.group(2), facts) and "None changed." in facts and "they pass" in facts, "after: %s" % facts)
                expect(page.inner_text("#adopt-proposals code") == ".uak/ADOPTION.md" and not page.query_selector("#install-facts a"),
                       "the file's path is text to copy, no link")
                expect(count.group(1) in page.inner_text("#win-install-foot"), "the new files, counted")
                expect(not page.is_visible("#repair"), "one way on")
                expect(page.inner_text("#install-facts li:has-text('Hooks') code") == "bash .uak/githooks/pre-commit" and (top / ".uak/githooks/pre-commit").is_file(),
                       "the line is offered once its file is there")
                rows = page.inner_text("#win-install-body").splitlines()
                there = [" ".join(rows[i:i + 2]) for i in range(len(rows))]
                for name in ("AGENTS.md", ".gitignore"):   # the team's own; .mcp.json and .gitattributes were not there
                    expect(any(re.search(r"%s\s+already there" % re.escape(name), r) for r in there), "%s was there before: %s" % (name, rows))
                expect(any(re.search(r"\.mcp\.json\s+\.gitattributes\s+if they were missing", r) for r in there), "the other two: %s" % rows)
                expect(not page.is_visible(HINT), "the install is over: its first paragraph said it")
                with srv.lock:
                    srv.state.update(details="")   # what the next readiness check does to it
                page.evaluate("document.querySelector('#language').value = 'es'; document.querySelector('#language').onchange()")
                page.wait_for_selector("#install-facts li:has-text('Propuestas para ti')")
                expect(page.inner_text("#install") == "Continuar", "the button goes on: %s" % page.inner_text("#install"))
                page.click("#install")
                page.wait_for_selector("#screen-rules[data-on]")
                # The next step reads the state again, now without the installer's words: going back still says what was done.
                page.click("#rules-confirm")
                page.wait_for_selector("#screen-people[data-on]", timeout=20000)
                page.evaluate("history.go(-2)")
                page.wait_for_selector("#screen-install[data-on]")
                expect(page.query_selector("#adopt-proposals") and count.group(1) in page.inner_text("#install-says"), "back on Install: %s" % page.inner_text("#screen-install"))
                expect(not git("diff", "--name-only", "HEAD").strip(), "git sees no change in a tracked file")
        # 2. An install over before the first poll; the project's own test cut at 60 s is said. 390 px.
        for how, wait in (("cut", "0"), ("ok", "2"), ("none", "0")):
            (tmp / how).mkdir()
            top = team_project(tmp / how)[0]
            script = fake_installer(root, tmp / how / "kit", how, wait)
            if how == "ok":
                (script.parent / "report").write_bytes((report_line(root, {"command": "npm test", "result": "red", "exit": 1}) + "\n").encode("utf-8"))
            with wizard.LiveServer(str(top), installer=script) as srv:
                page = opened(browser, srv, 390)
                expect(page.evaluate(FITS), "no sideways scroll on the first screen")
                chosen(page)
                page.click("#install")
                page.wait_for_selector("#install-facts li:has-text('Proposals for you')", timeout=15000)
                page.wait_for_timeout(1600)
                if how == "none":
                    expect("There is nothing to apply." in page.inner_text("#install-facts") and not page.query_selector("#adopt-proposals"), "no proposal: no file to read them in")
                    continue
                facts = page.inner_text("#install-facts")
                expect(page.evaluate(SCREEN) == "install" and re.search(r"Proposals for you\s+3 changes to your files are waiting for you\.", facts), "%s: %s" % (how, facts))
                expect(("did not finish in 60 seconds" in facts) == (how == "cut"), "%s: the project's own test: %s" % (how, facts))
                expect(("Run them yourself; then look in .uak/ADOPTION.md" in facts) == (how == "cut"), "%s: what to do next: %s" % (how, facts))
                marks = page.evaluate("Array.from(document.querySelectorAll('#install-facts .pill')).map(function (p) { return [p.textContent, p.classList.contains('p-blk')]; })")
                expect(marks == ([["did not pass", True]] if how == "ok" else []), "%s: tests that did not pass are marked: %s" % (how, marks))
                expect(("Run them yourself to see what it is, and fix it" in facts) == (how == "ok"), "%s: and what to do: %s" % (how, facts))
                expect(page.evaluate(FITS), "no sideways scroll on Install")
                expect("--adopt" in (script.parent / "calls").read_text(encoding="utf-8"), "the page asked for an adoption")
        # A tool the check's own last lines say was not found is named, and no more is claimed, in both languages; one proposal.
        (tmp / "lacks").mkdir()
        top = team_project(tmp / "lacks")[0]
        script = fake_installer(root, tmp / "lacks/kit", "lacks")
        line = report_line(root, {"command": "npm test", "result": "missing-tool", "exit": 127, "tool": "jest"})
        (script.parent / "report").write_bytes((line + "\n").encode("utf-8"))
        with wizard.LiveServer(str(top), installer=script) as srv:
            page = opened(browser, srv, 390)
            chosen(page)
            page.click("#install")
            page.wait_for_selector("#adopt-proposals", timeout=15000)
            facts = page.inner_text("#install-facts")
            expect("last lines say that jest was not found, and something else may have failed too" in facts, "the tool is named: %s" % facts)
            expect("1 change to your files is waiting for you." in facts, "one proposal: %s" % facts)
            expect("Read it in" in facts and "The proposal has the command" in facts and "Read them in" not in facts, "one proposal to read: %s" % facts)
            foot = page.inner_text("#win-install-foot")
            expect("proposal for you" in foot and "proposals for you" not in foot, "one proposal, counted as one: %s" % foot)
            page.evaluate("document.querySelector('#language').value = 'es'; document.querySelector('#language').onchange()")
            page.wait_for_selector("#install-facts li:has-text('Propuestas para ti')")
            facts = page.inner_text("#install-facts")
            expect("no se encontró jest, y puede que también haya fallado otra cosa" in facts and "1 cambio a tus archivos te espera." in facts and "Léela en" in facts, "in Spanish: %s" % facts)
            expect("propuesta para ti" in page.inner_text("#win-install-foot"), "and its count: %s" % page.inner_text("#win-install-foot"))
            expect(page.evaluate(FITS), "no sideways scroll with the longest sentence")
        # 3. Refused because of changes without a commit: said in plain words, and the second try adopts too (no --update).
        (tmp / "dirty").mkdir()
        top = team_project(tmp / "dirty")[0]
        script = fake_installer(root, tmp / "dirty/kit", "dirty")
        with wizard.LiveServer(str(top), installer=script) as srv:
            page = opened(browser, srv)
            chosen(page)

            def over_first(route):   # the refusal is there before the page's first look at the state
                until = time.monotonic() + 20
                while srv.state["phase"] == "installing" and time.monotonic() < until:
                    time.sleep(0.05)
                route.continue_()
            page.route("**/api/status", over_first)
            page.click("#install")
            page.wait_for_selector("#install-facts li:has-text('Why it stopped')", timeout=20000)
            expect("not in a commit" in page.inner_text("#install-facts") and not page.is_visible("#repair"), page.inner_text("#install-facts"))
            page.wait_for_selector("#install-result:not(:empty)")
            said = page.inner_text("#install-result")
            expect(re.search("^Failed at.*Nothing was written.*Why it stopped", said), "a refusal is never Done: %s" % said)
            expect(page.inner_text("#screen-install").count("not in a commit") == 1, "the reason is said in full once: %s" % page.inner_text("#screen-install"))
            # The reason leads: the title and the first paragraph are those of a stop, and it is the page's one red box.
            expect(page.inner_text("#h-install") == "Nothing was installed" and "stopped before it wrote anything" in page.inner_text("#install-says"), page.inner_text("#screen-install"))
            why, first, row = [page.evaluate("(%s)(%s)" % (LOOK, json.dumps("#install-facts li:nth-child(%s) .v%s" % q))) for q in ((1, ""), (1, " strong"), (2, ""))]
            expect(why[0] >= row[0] and first[0] >= row[0] and first[1] >= 600, "no smaller than the rows under it, and its first sentence is bold: %s %s %s" % (why, first, row))
            expect(why[2] != row[2] and why[3] != row[3], "in the page's red box: %s %s" % (why, row))
            red = page.evaluate("Array.from(document.querySelectorAll('.notice.error')).filter(function (n) { return n.getClientRects().length; }).map(function (n) { return n.textContent; })")
            expect(len(red) == 1 and "not in a commit" in red[0] and not page.is_visible("#status-heading"), "one red box, the one with the reason: %s" % red)
            expect("a file of yours" not in red[0], "the installer does not say how many: %s" % red)
            expect("githooks/pre-commit" not in page.inner_text("#install-facts") and not page.query_selector("#install-facts button"), "nothing was written: no line to paste")
            # The page saw this one run: the phase's end writes its general failure on that line, and it points to the reason too.
            page.unroute("**/api/status")
            (script.parent / "wait").write_bytes(b"3")
            page.evaluate("document.querySelector('#install-result').textContent = ''")   # the first try's words are not this one's
            page.click("#install")
            page.wait_for_timeout(1000)
            expect(srv.state["phase"] == "installing", "the page's own look finds it running: %s" % srv.state["phase"])
            until = time.monotonic() + 20
            while srv.state["phase"] == "installing" and time.monotonic() < until:
                page.wait_for_timeout(200)
            page.wait_for_timeout(1600)
            said = page.inner_text("#install-result")
            expect(re.search("^Failed at.*Nothing was written.*Why it stopped", said), "after a refusal the page saw run: %s" % said)
            expect(page.inner_text("#screen-install").count("not in a commit") == 1, "the reason is said in full once, again")
            (script.parent / "how").write_bytes(b"ok")
            page.click("#install")
            page.wait_for_selector("#adopt-proposals", timeout=15000)
            calls = (script.parent / "calls").read_text(encoding="utf-8").splitlines()
            expect(len(calls) == 3 and all("--adopt" in c and "--update" not in c for c in calls), "every try adopts: %s" % calls)
            expect("Why it stopped" not in page.inner_text("#install-facts"), "the reason goes away")
            expect(page.inner_text("#h-install") == "The kit is in this project", "and its title: %s" % page.inner_text("#h-install"))
        # 4. Without the option, and in a repository with no history, nothing changes.
        (tmp / "plain").mkdir()
        top = team_project(tmp / "plain")[0]
        script = fake_installer(root, tmp / "plain/kit", "ok")
        with wizard.LiveServer(str(top), installer=script) as srv:
            page = opened(browser, srv)
            page.uncheck("#adopt")
            chosen(page)
            expect(".uak-new" in page.inner_text("#install-facts"), "a plain install says what it does")
            page.click("#install")
            page.wait_for_selector("#screen-rules[data-on]", timeout=20000)
            expect("--adopt" not in (script.parent / "calls").read_text(encoding="utf-8"), "a plain install was asked")
        # After a refused adoption the person takes the option away: that is a plain install, and when it stops, the next try
        # repairs it as always (it may have left files behind); it is not a first install again.
        (tmp / "away").mkdir()
        top = team_project(tmp / "away")[0]
        script = fake_installer(root, tmp / "away/kit", "dirty")
        with wizard.LiveServer(str(top), installer=script) as srv:
            page = opened(browser, srv)
            chosen(page)
            for turn in range(3):
                if turn == 1:
                    page.click("#back-from-install")
                    page.wait_for_selector("#screen-project[data-on]")
                    page.uncheck("#adopt")
                    chosen(page)
                    expect(page.is_visible("#operation-status") and "Nothing was installed" not in page.inner_text("#h-install"), "without the reason's row, the general box is there")
                page.evaluate("document.querySelector('#install-result') && (document.querySelector('#install-result').textContent = '')")
                page.click("#install")
                page.wait_for_selector("#install-result:not(:empty)", timeout=20000)
                page.wait_for_selector("#install:not([aria-busy])", timeout=20000)
            calls = (script.parent / "calls").read_text(encoding="utf-8").splitlines()
            expect([("--adopt" in c, "--update" in c) for c in calls] == [(True, False), (False, False), (False, True)],
                   "adopt, then a plain install, then its repair: %s" % calls)
        fresh = wizard.repository(tmp / "fresh")
        with wizard.LiveServer(str(fresh), installer=script) as srv:
            page = opened(browser, srv)
            page.check("input[name=mode][value=marathon]")
            expect(not page.is_visible("#adopt-choice"), "no history, nothing to adopt")
        browser.close()
    return "browser"


def installs(script, count, page):
    """The installer's calls once there are COUNT and the page is done with the last."""
    calls, until = [], time.monotonic() + 20
    while len(calls) < count and time.monotonic() < until:
        page.wait_for_timeout(100)
        calls = (script.parent / "calls").read_text(encoding="utf-8").splitlines() if (script.parent / "calls").is_file() else []
    page.wait_for_selector("#install:not([aria-busy])", state="attached", timeout=20000)
    return calls


def the_install_screen_and_its_request_say_the_same(root, tmp):
    """The person goes back, changes the first screen and returns with the browser's own button, not with Continue."""
    found = guide.chromium()
    if not found:
        raise NoBrowser()
    sync_playwright, kwargs = found
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"], **kwargs)
        ticks, adopts, plain = "#adopt", "None will be changed", "A file that differs is saved beside it"
        for name, before, after, says, never, sent, unsent in (
                ("ticked", lambda g: g.uncheck(ticks), lambda g: g.check(ticks), adopts, plain, ["--adopt", "--mode marathon"], []),
                ("unticked", lambda g: g.check(ticks), lambda g: g.uncheck(ticks), plain, adopts, ["--mode marathon"], ["--adopt"]),
                ("product", lambda g: g.check("input[name=mode][value=sprint]"), lambda g: g.check("input[name=mode][value=marathon]"),
                 adopts, plain, ["--adopt", "--mode marathon"], ["sprint"]),
                ("tools", lambda g: g.check(ticks), lambda g: g.uncheck("input[name=harness][value=codex]"), adopts, ".codex/", ["--adopt", "--harness claude "], []),
                ("none", lambda g: g.check(ticks), lambda g: [g.uncheck("input[name=harness][value=%s]" % t) for t in ("claude", "codex")], adopts, plain, None, [])):
            (tmp / name).mkdir()
            top = team_project(tmp / name)[0]
            script = fake_installer(root, tmp / name / "kit", "ok")
            with wizard.LiveServer(str(top), installer=script) as srv:
                page = opened(browser, srv)
                before(page)
                chosen(page)
                page.click("#back-from-install")
                page.wait_for_selector("#screen-project[data-on]")
                after(page)
                page.evaluate("history.back()")
                page.wait_for_selector("#screen-install[data-on]")
                shown = page.inner_text("#screen-install")
                expect(says in shown and never not in shown, "%s: the screen follows the form: %s" % (name, shown))
                summary = page.evaluate("document.querySelector('#summary').textContent")
                expect("Hackathon" not in summary and (name != "tools" or "Codex" not in summary), "%s: its summary too: %s" % (name, summary))
                page.click("#install")
                if sent is None:   # nothing to install for: the first screen again, and no request
                    page.wait_for_selector("#screen-project[data-on]")
                    expect(not (script.parent / "calls").exists(), "%s: nothing was asked" % name)
                    continue
                call = installs(script, 1, page)
                expect(len(call) == 1 and all(w in call[0] + " " for w in sent) and not any(w in call[0] for w in unsent), "%s: and the request does what the screen said: %s" % (name, call))
        browser.close()
    return "browser"


def a_refused_adoption_is_offered_again_after_a_reload(root, tmp):
    found = guide.chromium()
    if not found:
        raise NoBrowser()
    sync_playwright, kwargs = found
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"], **kwargs)

        @contextlib.contextmanager
        def stopped(name, how, adopt=True):
            """A small repository with no CI (setup proposes a hackathon there), Product by hand, an install that stops, a reload."""
            (tmp / name).mkdir()
            top, git, _ = team_project(tmp / name)
            git("rm", "-rq", ".github")
            git("commit", "-qm", "no CI")
            script = fake_installer(root, tmp / name / "kit", how)
            with wizard.LiveServer(str(top), installer=script) as srv:
                page = opened(browser, srv)
                page.check("input[name=mode][value=marathon]")
                (page.check if adopt else page.uncheck)("#adopt")
                chosen(page)
                page.click("#install")
                page.wait_for_selector("#install-result:not(:empty)", timeout=20000)
                installs(script, 1, page)
                seen = page.inner_text("#screen-install")
                page.reload()
                page.wait_for_selector("#content:not([data-loading])")
                page.wait_for_selector("#screen-install[data-on]")
                yield page, script, seen

        for keep in (True, False):
            with stopped("kept" if keep else "taken-away", "dirty") as (page, script, _):
                shown = page.inner_text("#screen-install")
                expect("not in a commit" in shown and "None will be changed" in shown and ".uak-new" not in shown and "lines added" not in shown, "after a reload: %s" % shown)
                expect(page.inner_text("#h-install") == "Nothing was installed" and not page.is_visible("#repair"), "the same screen as before it: %s" % shown)
                page.click("#install")   # the choices went with the page: they are confirmed again
                page.wait_for_selector("#screen-project[data-on]")
                expect(page.is_checked("input[name=mode][value=marathon]") and page.is_visible("#adopt-choice") and page.is_checked("#adopt"), "offered as before, and chosen")
                if not keep:
                    page.uncheck("#adopt")
                else:
                    (script.parent / "how").write_bytes(b"ok")
                chosen(page)
                page.click("#install")
                calls = installs(script, 2, page)
                expect([("--adopt" in c, "--update" in c) for c in calls] == [(True, False), (keep, False)], "adopted unless the person takes it away; nothing was written, so no repair: %s" % calls)
                if keep:
                    page.wait_for_selector("#adopt-proposals", timeout=15000)
        # A plain install that stops is no refused adoption: it may have written files, and the next try repairs them.
        with stopped("plain", "dirty", adopt=False) as (page, script, _):
            shown = page.inner_text("#screen-install")
            expect("None will be changed" not in shown and "Nothing was" not in shown and "Why it stopped" not in shown, "a plain install that stopped: %s" % shown)
            page.click("#install")
            page.wait_for_selector("#screen-project[data-on]")
            page.check("input[name=mode][value=marathon]")
            expect(not page.is_visible("#adopt-choice"), "and no adoption is offered over it")
        # An adoption cut half way did write: the page never says that it did not.
        with stopped("half", "half") as (page, _, seen):
            for shown in (seen, page.inner_text("#screen-install")):
                expect(not re.search("Nothing was|before it wrote|not in a commit|Why it stopped", shown), "cut half way: %s" % shown)
                expect("Installation did not finish" in shown, "and that it stopped is said: %s" % shown)
        browser.close()
    return "browser"


def screens_of(root, states):
    """The screen each state opens on when the address names no step: the page's own screenFor, run under node."""
    return under_node(root, """updateSkipped = false; latestDashboard = null; var out = {}, states = %s;
      Object.keys(states).forEach(function (name) { out[name] = screenFor(states[name], {}); }); return out;""" % json.dumps(states), more=("modeOf", "journeyStep", "screenFor"))


def server_states(root, tmp):
    """What the server says of one project, install after install (stand-in installer), by name."""
    top = team_project(tmp)[0]
    script, states = fake_installer(root, tmp / "kit", "ok"), {}
    (script.parent / "kit/.uak").mkdir(parents=True)
    shutil.copyfile(str(root / ".uak/VERSION"), str(script.parent / "kit/.uak/VERSION"))   # the kit this setup carries

    def read(srv, name):
        states[name] = json.loads(wizard.request(srv, "GET", "/api/status")[1].decode("utf-8"))

    def look(srv, name):
        expect(wizard.request(srv, "POST", "/api/inspect", {"target": str(top)})[0] == 200, "%s: the folder is read" % name)
        read(srv, name)

    def install(srv, name, how, busy="", ask="install", **options):
        (script.parent / "how").write_bytes(how.encode("utf-8"))
        (script.parent / "wait").write_bytes(b"1.5" if busy else b"0")
        status, body, _ = wizard.request(srv, "POST", "/api/" + ask, dict(BASE, **options))
        expect(status == 202, "%s: taken: %s %s" % (name, status, body))
        if busy:
            read(srv, busy)
        srv.worker.join(60)
        read(srv, name)
    with wizard.LiveServer(str(top), installer=script) as srv:
        look(srv, "not installed")
        install(srv, "plain install refused", "dirty")
        look(srv, "plain install refused, folder read again")
        install(srv, "adoption refused", "dirty", adopt=True)
        look(srv, "adoption refused, folder read again")
        install(srv, "adoption cut half way", "half", adopt=True)
        look(srv, "adoption cut half way, folder read again")
        install(srv, "installed", "ok", busy="installing", ask="repair")
        install(srv, "update stopped", "dirty", ask="repair")
    with wizard.LiveServer(str(top), installer=script) as srv:   # setup was closed and opened again: the kit is there
        look(srv, "installed, can be repaired")
        (top / ".uak/VERSION").write_bytes(b"1.0.0\n")
        look(srv, "an update is available")
    shutil.rmtree(str(top / ".uak"))
    with wizard.LiveServer(str(top), installer=script) as srv:   # refused, then the kit is installed in a terminal: the refusal is old
        look(srv, "not installed")
        install(srv, "adoption refused", "dirty", adopt=True)
        (script.parent / "how").write_bytes(b"ok")
        done = subprocess.run([wizard.MODULE.bash_binary(), str(script), str(top)], capture_output=True, text=True, timeout=60)
        expect(done.returncode == 0, "the stand-in installs: %s" % done.stderr)
        read(srv, "refused, then installed in a terminal")
        look(srv, "refused, then installed in a terminal, folder read again")
    return states


def only_a_refused_adoption_opens_elsewhere(root, tmp):
    """Where the page opens with no step in its address. Every line but the refused adoption's is what the page did before UAK-345."""
    if not shutil.which("node"):
        raise NoBrowser("no node")
    states = server_states(root, tmp)
    facts = {n: (bool(s["installed"]), bool(s["can_repair"]), s["phase"]) for n, s in states.items()}
    expect(facts["adoption refused"] == facts["plain install refused"] == (False, True, "error"), "the server's flags do not tell them apart: %s" % facts)
    expect(facts["installed, can be repaired"][:2] == (True, True) and states["an update is available"]["versions"]["older"], "the states are what their names say: %s" % facts)
    expect(facts["installing"][2] == "installing" and facts["installed"] == (True, True, "installed"), "and these: %s" % facts)
    # Words of a refusal over a kit that is there (none is known to happen) decide nothing.
    states["installed, with a refusal's words"] = dict(states["installed, can be repaired"], error="x", details=states["adoption refused"]["details"])
    want = {"not installed": "project", "plain install refused": "update", "plain install refused, folder read again": "project",
            "adoption refused": "install", "adoption refused, folder read again": "install",
            "adoption cut half way": "update", "adoption cut half way, folder read again": "update", "installing": "install",
            "installed": "rules", "update stopped": "update", "installed, can be repaired": "rules", "an update is available": "update",
            "refused, then installed in a terminal": "update", "refused, then installed in a terminal, folder read again": "update",
            "installed, with a refusal's words": "rules"}
    got = screens_of(root, states)
    expect(got == want, "another screen than expected (state: got, expected): %s" % {n: (got.get(n), want.get(n)) for n in set(got) | set(want) if got.get(n) != want.get(n)})


def a_new_tab_after_a_refused_adoption_offers_it_again(root, tmp):
    """The terminal's link has no step in it: it opens Install with the refusal, and the next try adopts."""
    found = guide.chromium()
    if not found:
        raise NoBrowser()
    sync_playwright, kwargs = found
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"], **kwargs)
        for name, again in (("tab", False), ("read-again", True)):
            (tmp / name).mkdir()
            top = team_project(tmp / name)[0]
            script = fake_installer(root, tmp / name / "kit", "dirty")
            with wizard.LiveServer(str(top), installer=script) as srv:
                wizard.request(srv, "POST", "/api/inspect", {"target": str(top)})
                expect(wizard.request(srv, "POST", "/api/install", dict(BASE, adopt=True))[0] == 202, "the adoption is asked")
                srv.worker.join(60)
                if again:
                    wizard.request(srv, "POST", "/api/inspect", {"target": str(top)})
                page = browser.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce", locale="en-US").new_page()
                page.goto("http://127.0.0.1:%d/#code=%s" % (srv.server_port, srv.new_code()))
                page.wait_for_selector("#content:not([data-loading])")
                expect(page.evaluate(SCREEN) == "install", "%s: it opens on Install, not on %s" % (name, page.evaluate(SCREEN)))
                shown = page.inner_text("#screen-install")
                expect("not in a commit" in shown and "None will be changed" in shown and ".uak-new" not in shown, "%s: with the refusal and the adoption: %s" % (name, shown))
                expect(page.inner_text("#h-install") == "Nothing was installed" and not page.is_visible("#repair"), "%s: %s" % (name, shown))
                (script.parent / "how").write_bytes(b"ok")
                page.click("#install")
                page.wait_for_selector("#screen-project[data-on]")
                expect(page.is_checked("input[name=mode][value=marathon]") and page.is_visible("#adopt-choice") and page.is_checked("#adopt"), "%s: offered again, and chosen" % name)
                chosen(page)
                page.click("#install")
                calls = installs(script, 2, page)
                expect(len(calls) == 2 and all("--adopt" in c and "--update" not in c for c in calls), "%s: no plain update into the team's files: %s" % (name, calls))
        browser.close()
    return "browser"


# Names, a class, a command and what the page reads in the installer's output: never shown as sentences.
NOT_WORDS = ("Claude Code", "Gemini CLI", "v run-status error", "bash .uak/githooks/pre-commit", "it passes on HEAD")


def new_sentences_have_spanish(root, tmp):
    html = (root / ".uak/bin/lib/setup.html").read_text(encoding="utf-8")
    language.guide.ROOT = root
    code, cat = tf.script(html), language.Catalog()
    option = re.search(r'<fieldset class="q" id="adopt-choice"[\s\S]*?</fieldset>', html)
    expect(option, "the option is in the page")
    words = [" ".join(t.split()) for t in re.findall(r">([^<>]+)<", option.group(0)) if t.strip()]
    expect(any(w.startswith("Adopt (keep every file of yours)") for w in words), "its name: %s" % words)
    body = "\n".join(tf.page_function(code, n) for n in PURE + ("drawInstall", "drawProject", "installFigs", "adoptFacts"))
    body += "\n" + "\n".join(re.findall(r"var REFUSED_ABOVE = (\"[^\"]+\")", code))
    # Every literal of those functions that reads as words (a space in it; not a selector, a path or a product's name), and each row's label.
    words += [w.strip() for w in re.findall(r'"([^"\n]+)"', body) if re.match(r" *[A-Za-z{][^/=]* [^=]*$", w) and "  ." not in w and w.strip() not in NOT_WORDS]
    words += re.findall(r'foundRow\("([^"]+)"', body)
    expect(len(set(words)) >= 30, "the sentences were found: %d" % len(set(words)))
    without = sorted({w for w in words if w not in cat.es and w not in ("Hooks", "CI")})
    expect(not without, "no Spanish for: %s" % without)
    left = {w: language.english_left(cat.es[w]) for w in words if w in cat.es and language.english_left(cat.es[w])}
    expect(not left, "English left in the Spanish: %s" % left)
    for w in words:
        expect(sorted(re.findall(r"\{\w+\}", w)) == sorted(re.findall(r"\{\w+\}", cat.es.get(w, w))), "the same values in both: %r" % w)


TESTS = [install_command_builds_adopt, adopt_with_sprint_is_refused, the_install_rows_for_adoption_list_new_files_only,
         the_words_after_an_adoption_fit_what_happened, new_sentences_have_spanish,
         the_page_adopts_an_existing_repository, the_option_and_the_proposals_stay_in_sight,
         the_install_screen_and_its_request_say_the_same, a_refused_adoption_is_offered_again_after_a_reload,
         only_a_refused_adoption_opens_elsewhere, a_new_tab_after_a_refused_adoption_offers_it_again]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_")]:
        del os.environ[key]
    spec = importlib.util.spec_from_file_location("setupadopt_setup", str(root / ".uak/bin/lib/setup.py"))
    wizard.MODULE = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = wizard.MODULE
    spec.loader.exec_module(wizard.MODULE)
    failed = ran = skipped = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        ran += 1
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="uak-setup-adopt-") as tmp:
            try:
                how = test(root, Path(tmp).resolve())
                print("PASS %s (%s%.2fs)" % (test.__name__, "browser, " if how == "browser" else "", time.monotonic() - started), flush=True)
            except NoBrowser as exc:
                skipped += 1
                print("SKIP %s (%s)" % (test.__name__, str(exc) or "no browser"), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]), flush=True)
    if not ran:
        failed += 1
        print("FAIL no test ran")
    print("SETUP_ADOPT_RESULT %s failed=%d%s" % ("PASS" if not failed else "FAIL", failed, " skipped=%d" % skipped if skipped else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
