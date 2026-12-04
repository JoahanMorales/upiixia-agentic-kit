#!/usr/bin/env python3
"""UAK-273: a push of main, or a pull request, that changes only documents runs the checks, not the matrix. Before, every push of
main started the whole matrix (24 jobs on Linux, macOS and Windows) for a plan or a .md, and no merge lands while main is not
green: on 2026-12-02 five such runs queued in one afternoon. Now `scripts/ci_select.py` gives tier `docs` when every changed file
is a document: a file under docs/ or a *.md at the top of the repository that no test file names (the selector of `smoke
--affected` answers `-` for it). Nothing under kit/ is ever one, and when in doubt a file is not a document: the tier is then the
one of before. These cases call the script (and real Git repositories for a push's before..after) and read the workflow text.

The search the rule rests on (a test that reads documents by a glob instead of by name, which the selector cannot find), run on
2026-12-03 over the tests, the scripts and the installer:
  grep -nE "ls-files|os\\.walk|rglob|\\"\\*\\.md\\"|find .* -name" kit/.uak/tests/*.py scripts/*.py tests/*.py install.sh
  grep -nE "[\\"']docs[\\"']" kit/.uak/tests/*.py scripts/kit_lint.py
It found one reader of a folder of docs/ without naming a file the selector can match: test_tutorial_video.py reads docs/video/ (the
rule keeps docs/video/ out, DOC_NOT_PATHS). The names of the documents in the cases below are put together from pieces, so that
this file does not name them (a document that a test names is not a document)."""
import argparse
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

REPO = Path(__file__).resolve().parents[3]
WORKFLOW = REPO / ".github" / "workflows" / "test.yml"
SCRIPT = REPO / "scripts" / "ci_select.py"
URL = "https://github.com/o/r/actions/runs/7"
# A document no test names: the name is never written whole in this file.
DOC = "docs/plans/" + "zz273" + "-probe" + "-note.md"
DOC2 = "docs/" + "zz273" + "-other" + "-note.md"
GUIDE = "docs/" + "zz273" + "-gui" + "de.md"
TOP = "ZZ273" + "-PROBE" + ".md"


REGULAR_MODES = {"A": ("000000", "100644"), "M": ("100644", "100644"), "D": ("100644", "000000")}


class Failure(Exception):
    pass


def expect(condition, message):
    if not condition:
        raise Failure("expected: " + message)


_cache = {}


def select_module():
    expect(SCRIPT.is_file(), "scripts/ci_select.py exists")
    if "cs" not in _cache:
        spec = importlib.util.spec_from_file_location("ci_select_for_docs_only", str(SCRIPT))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        # The older cases hand over plain [(status, path)] lists: they get the modes a regular file has (what a real diff of a
        # regular file says). The cases about modes pass `modes=` or a diff of their own, and mod._real_* is the function as it is.
        mod._real_docs_only, mod._real_decide = mod.docs_only, mod.decide

        def regular(changed, modes):
            if modes is not None or getattr(changed, "modes", None) is not None:
                return modes
            try:
                return {p: REGULAR_MODES[s] for s, p in changed}
            except (KeyError, TypeError, ValueError):
                return None

        def docs_only(changed, kit=None, modes=None):
            return mod._real_docs_only(changed, kit, regular(changed, modes))

        def decide(event, labels, dispatch_tier, changed, ref="", tested="", kit=None, modes=None):
            return mod._real_decide(event, labels, dispatch_tier, changed, ref=ref, tested=tested, kit=kit, modes=regular(changed, modes))
        mod.docs_only, mod.decide = docs_only, decide
        _cache["cs"] = mod
    return _cache["cs"]


def workflow():
    return WORKFLOW.read_text(encoding="utf-8")


def job_body(job, text=None):
    m = re.search(r"(?s)\n  %s:\n(.*?)(?=\n  [a-z][a-z-]*:\n|\Z)" % re.escape(job), text or workflow())
    expect(m is not None, "the workflow has the job %s" % job)
    return m.group(1)


def source_repository():
    return SCRIPT.parent.is_dir() and (REPO / "scripts" / "kit_lint.py").is_file()


def git(repo, *args, check=True):
    p = subprocess.run(["git", "-C", str(repo)] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    expect(not check or p.returncode == 0, "git %s: %s" % (" ".join(args), p.stderr.strip()[-200:]))
    return p.stdout.strip()


def make_repo(tmp):
    """A real repository: C1 has a script, a kit file and a document; the commits that follow are made by the case."""
    repo = Path(tmp) / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "t")
    git(repo, "config", "user.email", "t@example.invalid")
    for rel, text in (("scripts/tool.py", "print(1)\n"), ("kit/AGENTS.md", "kit\n"), (DOC, "one\n"), (GUIDE, "g\n")):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "c1")
    return repo


def commit(repo, files, remove=(), rename=None):
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    for rel in remove:
        (repo / rel).unlink()
    if rename:
        (repo / rename[1]).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(repo / rename[0]), str(repo / rename[1]))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "c")
    return git(repo, "rev-parse", "HEAD")


def run_selector(*args):
    p = subprocess.run([sys.executable, str(SCRIPT)] + list(args), cwd=str(REPO), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    return p


def tier_of(out):
    m = re.search(r"(?m)^tier=(\w+)$", out)
    expect(m is not None, "the selector printed a tier: %s" % out[:300])
    return m.group(1)


def push_tier(repo, before, after, ref="refs/heads/main", extra=()):
    p = run_selector("--event", "push", "--ref", ref, "--before", before, "--after", after, "--repo", str(repo), "--github-output", *extra)
    expect(p.returncode == 0, "the selector ran: %s" % p.stderr[-300:])
    return tier_of(p.stdout), p.stdout


def fixture_kit(tmp, named):
    """A kit folder with the real selector library and one test file that names `named` (what a test reads is not a document)."""
    kit = Path(tmp) / "fixture-kit"
    (kit / ".uak" / "bin" / "lib").mkdir(parents=True)
    (kit / ".uak" / "tests").mkdir(parents=True)
    shutil.copy(str(REPO / "kit" / ".uak" / "bin" / "lib" / "tests.sh"), str(kit / ".uak" / "bin" / "lib" / "tests.sh"))
    (kit / ".uak" / "tests" / "test_reader.py").write_text("print(%r)\n" % named, encoding="utf-8")
    return kit


# ---- the cases (their names are the spec) ---------------------------------------------------------------------------------
def a_docs_only_push_runs_the_checks_only(r):
    cs = select_module()
    tier, why = cs.decide("push", [], "", [("M", DOC), ("A", DOC2)], ref="refs/heads/main")
    expect(tier == "docs", "a push of main that changes only documents is tier docs: %s %s" % (tier, why))
    expect("2 files" in why and "only documents" in why, "the one line says why and how many files: %s" % why)
    m = cs.matrices("docs", cs.select([("M", DOC)]))
    expect(m == {"shards": [], "wshards": []}, "tier docs plans no suite shard and no Windows job: %s" % m)
    out = cs.github_output("docs", why, m)
    expect(re.search(r"(?m)^planned=discover,docs$", out) and re.search(r"(?m)^tier=docs$", out), "the gate is told discover and docs were planned: %s" % out[:200])
    text = cs.report("docs", why, [("M", DOC)], cs.select([("M", DOC)]), m, markdown=True)
    expect(text.startswith("### tier: docs (only documents changed (2 files") and "no suite" in text and "kit_hashes.py --check" in text and "the README's test" in text, "the summary says it in one line: %s" % text[:300])
    with tempfile.TemporaryDirectory(prefix="uak-docs-only-") as tmp:
        repo = make_repo(tmp)
        before = git(repo, "rev-parse", "HEAD")
        after = commit(repo, {DOC: "two\n", "docs/" + "zz273" + "-new-page.md": "n\n"})
        tier, out = push_tier(repo, before, after)
        expect(tier == "docs", "a real push of two documents (before..after) is tier docs: %s" % out[:300])
        expect(re.search(r"(?m)^shards=\[\]$", out) and re.search(r"(?m)^wshards=\[\]$", out) and re.search(r"(?m)^planned=discover,docs$", out),
               "and plans no matrix: %s" % out[:300])
        p = run_selector("--event", "push", "--ref", "refs/heads/main", "--before", before, "--after", after, "--repo", str(repo), "--summary")
        expect(p.stdout.startswith("### tier: docs (only documents changed (2 files"), "the run's summary says why: %s" % p.stdout[:200])
        # a document deleted is a changed document
        gone = commit(repo, {}, remove=(DOC,))
        expect(push_tier(repo, after, gone)[0] == "docs", "a push that deletes a document is tier docs")
        # one document and one script: today's tier
        mixed = commit(repo, {GUIDE: "g2\n", "scripts/tool.py": "print(2)\n"})
        expect(push_tier(repo, gone, mixed)[0] == "full", "one document and one script run the whole matrix")
        # the diff is the event's before..after, not the last commit: two commits, the first one changes a script
        c1 = commit(repo, {"scripts/tool.py": "print(3)\n"})
        c2 = commit(repo, {GUIDE: "g3\n"})
        expect(push_tier(repo, mixed, c2)[0] == "full" and push_tier(repo, c1, c2)[0] == "docs", "a push of two commits is judged on both")
    ci = workflow()
    d = job_body("docs", ci)
    expect(re.search(r"(?m)^    if: needs\.discover\.outputs\.tier == 'docs'", d) and "runs-on: ubuntu-latest" in d and "strategy" not in d and "windows" not in d,
           "the job docs runs on one Linux runner only for tier docs: %s" % d[:300])
    for cmd in ("python3 scripts/kit_lint.py", "python3 scripts/kit_hashes.py --check", "python3 scripts/gen_harness.py --check", "python3 scripts/ci_select.py readme"):
        expect(cmd in d, "the job docs runs %s" % cmd)
    expect("fetch-depth: 0" in d, "kit_hashes --check reads the history: a full checkout")
    for job in ("suite", "windows"):
        expect(re.search(r"(?m)^    if: needs\.discover\.outputs\.tier != 'tested' && needs\.discover\.outputs\.tier != 'docs'", job_body(job, ci)),
               "%s does not run for tier docs" % job)
    agents = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    rule8 = [l for l in agents.splitlines() if l.startswith("8. ")]
    expect(rule8 and "tier `docs`" in rule8[0] and "no suite, no Windows job" in rule8[0], "rule 8 of AGENTS.md says the tier docs in a sentence")
    return "docs push: 2 files, deletion, mixed, two commits"


def a_docs_only_pull_request_runs_the_checks_only(r):
    cs = select_module()
    tier, why = cs.decide("pull_request", [], "", [("M", DOC)])
    expect(tier == "docs" and "1 file" in why, "a pull request that changes one document is tier docs: %s %s" % (tier, why))
    p = run_selector("--event", "pull_request", "--changed", "M\t" + DOC + "\t100644\t100644", "--changed", "A\t" + TOP + "\t000000\t100644", "--github-output")
    expect(p.returncode == 0 and tier_of(p.stdout) == "docs" and "planned=discover,docs" in p.stdout and "shards=[]" in p.stdout and "wshards=[]" in p.stdout,
           "the pick of a pull request of two documents plans discover and docs: %s" % (p.stdout[:300] + p.stderr[-200:]))
    ask = {
        "the label ci-full": (["ci-full"], [("M", DOC)], "full"),
        "a change to the workflow": ([], [("M", DOC), ("M", ".github/workflows/test.yml")], "full"),
        "a change to the selector": ([], [("M", DOC), ("M", "scripts/ci_select.py")], "full"),
        "a document and a script": ([], [("M", DOC), ("M", "scripts/kit_lint.py")], "first"),
        "a document and a kit file": ([], [("M", DOC), ("M", "kit/.uak/docs/WHY.md")], "first"),
        "no file": ([], [], "first"),
    }
    for what, (labels, changed, want) in ask.items():
        got, why = cs.decide("pull_request", labels, "", changed)
        expect(got == want, "%s gives %s, got %s (%s)" % (what, want, got, why))
    got, _ = cs.decide("workflow_dispatch", [], "full", [("M", DOC)])
    expect(got == "full", "a manual run of documents runs the whole matrix: %s" % got)
    got, _ = cs.decide("workflow_dispatch", [], "first", [("M", DOC)])
    expect(got == "first", "a manual run asking for the first tier gets it: %s" % got)
    return "pull request docs, ci-full, workflow, selector, mixed"


def a_document_a_test_reads_keeps_the_tier(r):
    cs = select_module()
    with tempfile.TemporaryDirectory(prefix="uak-docs-only-") as tmp:
        read = "docs/" + "read-by" + "-a-test.md"
        kit = fixture_kit(tmp, read)
        expect(cs.docs_only([("M", read)], kit) is False, "a document a test file names is not a document")
        expect(cs.docs_only([("M", DOC)], kit) is True, "a document no test names is one (the same kit)")
        expect(cs.docs_only([("M", DOC), ("M", read)], kit) is False, "one document a test reads among others keeps the tier")
        expect(cs.docs_only([("D", read)], kit) is False, "deleting the document a test reads is a change a test can see")
        tier, why = cs.decide("pull_request", [], "", [("M", read)], kit=kit)
        expect(tier == "first", "a pull request that changes it runs the first tier: %s" % tier)
        tier, why = cs.decide("push", [], "", [("M", read)], ref="refs/heads/main", kit=kit)
        expect(tier == "full", "a push of main that changes it runs the whole matrix: %s" % tier)
        # a kit that cannot answer (no test files, no selector library) is not a reason to call anything a document
        empty = Path(tmp) / "empty-kit"
        (empty / ".uak" / "tests").mkdir(parents=True)
        expect(cs.docs_only([("M", DOC)], empty) is False, "a kit with no test files answers nothing: not a document")
        expect(cs.docs_only([("M", DOC)], Path(tmp) / "nowhere") is False, "a kit that is not there: not a document")
    # the real kit: test_readme.py reads README.md and docs/GUIDE.md, many tests read AGENTS.md; test_tutorial_video.py reads docs/video/
    for path in ("README.md", "AGENTS.md", "CHANGELOG.md", "SECURITY.md", "docs/GUIDE.md", "docs/REFERENCE.md", "docs/DASHBOARD.md", "docs/video/README.md", "docs/video/package.json"):
        expect(cs.docs_only([("M", path)]) is False, "%s is read by a test: not a document" % path)
        expect(cs.decide("push", [], "", [("M", path)], ref="refs/heads/main")[0] == "full", "a push of main that changes %s runs the whole matrix" % path)
        expect(cs.decide("pull_request", [], "", [("M", path)])[0] == "first", "a pull request that changes %s runs the first tier" % path)
    expect(cs.docs_only([("M", DOC), ("M", TOP), ("A", DOC2), ("D", GUIDE)]) is True, "documents no test names are documents (add, edit, delete)")
    return "6 named, real kit: %d files read by a test" % 9


def a_kit_file_is_never_a_document(r):
    cs = select_module()
    table = [
        ("a kit file", [("M", "kit/.uak/docs/WHY.md")]),
        ("kit/AGENTS.md (agents and tests read it)", [("M", "kit/AGENTS.md")]),
        ("a doc of the kit by an unnamed name", [("M", "kit/.uak/docs/" + "zz273" + "-note.md")]),
        ("a .md under kit/", [("A", "kit/" + "zz273" + "-note.md")]),
        ("known-files.txt (hashes of the kit)", [("M", "kit/.uak/settings/known-files.txt")]),
        ("a workflow file", [("M", ".github/workflows/test.yml")]),
        ("a .md in .github", [("M", ".github/" + "zz273" + "-note.md")]),
        ("a script", [("M", "scripts/kit_lint.py")]),
        ("a script deleted", [("D", "scripts/gen_pages.py")]),
        ("a test", [("M", "kit/.uak/tests/test_ci_tiers.py")]),
        ("a test's fixture", [("A", "kit/.uak/tests/fixtures/" + "zz273" + "-note.md")]),
        ("a test of tests/", [("M", "tests/test_mcp_tools.py")]),
        ("the installer", [("M", "install.sh")]),
        ("the plugin", [("M", ".claude-plugin/plugin.json")]),
        ("a page part", [("M", "pages/dash/ORDER")]),
        ("a top-level file that is not .md", [("M", "llms.txt")]),
        ("a .md in a folder that is not docs/", [("M", "examples/" + "zz273" + "-note.md")]),
        ("a folder that only starts like docs", [("M", "docs-extra/" + "zz273" + "-note.md")]),
        ("docs/video (a test reads that folder)", [("M", "docs/video/" + "zz273" + "-note.md")]),
        ("docs/media (the README shows those)", [("M", "docs/media/" + "zz273" + "-note.md")]),
        ("a path that climbs out of docs/", [("M", "docs/../scripts/" + "zz273" + ".py")]),
        ("an absolute path", [("M", "/" + DOC)]),
        ("a type change (a link in place of a document)", [("T", DOC)]),
        ("a rename of a code file to .md (a delete and an add)", [("D", "scripts/gen_pages.py"), ("A", "docs/" + "zz273" + "-gen-pages.md")]),
        ("a rename of a code file to .md at the top", [("D", "install.sh"), ("A", TOP)]),
        ("one document and one code file", [("M", DOC), ("M", "scripts/kit_lint.py")]),
        ("one document and one kit file", [("M", DOC), ("M", "kit/AGENTS.md")]),
        ("a deleted document and a deleted script", [("D", DOC), ("D", "scripts/gen_harness.py")]),
        ("a path with a tab", [("M", "docs/a\tb.md")]),
        ("a path with a new line", [("M", "docs/a\nb.md")]),
        ("an empty path", [("M", "")]),
        ("nothing changed", []),
    ]
    for what, changed in table:
        expect(cs.docs_only(changed) is False, "%s is not a documents-only change" % what)
        for event, ref in (("push", "refs/heads/main"), ("pull_request", "")):
            tier, why = cs.decide(event, [], "", changed, ref=ref)
            expect(tier != "docs", "%s: a %s does not get tier docs (%s)" % (what, event, why))
    # the same through real Git: a rename becomes a delete and an add, a mixed commit has a code file
    with tempfile.TemporaryDirectory(prefix="uak-docs-only-") as tmp:
        repo = make_repo(tmp)
        c1 = git(repo, "rev-parse", "HEAD")
        c2 = commit(repo, {}, rename=("scripts/tool.py", "docs/" + "zz273" + "-tool.md"))
        expect(push_tier(repo, c1, c2)[0] == "full", "a script renamed to a .md under docs/ runs the whole matrix")
        c3 = commit(repo, {"kit/AGENTS.md": "kit2\n"})
        expect(push_tier(repo, c2, c3)[0] == "full", "a change of kit/AGENTS.md runs the whole matrix")
        c4 = commit(repo, {".github/workflows/test.yml": "name: x\n"})
        expect(push_tier(repo, c3, c4)[0] == "full", "a change of a workflow runs the whole matrix")
        c5 = commit(repo, {GUIDE: "g9\n", "kit/.uak/tests/fixtures/f.md": "f\n"})
        expect(push_tier(repo, c4, c5)[0] == "full", "a document and a fixture of a test run the whole matrix")
        c6 = commit(repo, {}, remove=("scripts/tool.py",)) if (repo / "scripts/tool.py").exists() else commit(repo, {"README.md": "r\n"})
        expect(push_tier(repo, c5, c6)[0] == "full", "a deleted file that is not a document, or the README a test reads, runs the whole matrix")
    return "%d cases, each not tier docs, and 6 through Git" % len(table)


def a_train_candidate_of_documents_runs_whole(r):
    cs = select_module()
    for ref in ("refs/heads/uak-train/main-aaaaaaaaaaaa", "refs/heads/feat/uak-1", "refs/tags/v7.0.0", ""):
        tier, why = cs.decide("push", [], "", [("M", DOC)], ref=ref)
        expect(tier == "full", "a push of %r with only documents runs the whole matrix, not docs: %s" % (ref, tier))
    tier, why = cs.decide("push", [], "", [("M", DOC)], ref="refs/heads/main", tested=URL)
    expect(tier == "tested" and URL in why, "a push of main that a candidate tested is `tested`, not docs: %s %s" % (tier, why))
    tier, _ = cs.decide("push", [], "", [("M", DOC), ("M", ".github/workflows/test.yml")], ref="refs/heads/main")
    expect(tier == "full", "a push of main that changes the workflow runs the whole matrix")
    with tempfile.TemporaryDirectory(prefix="uak-docs-only-") as tmp:
        repo = make_repo(tmp)
        before = git(repo, "rev-parse", "HEAD")
        after = commit(repo, {DOC: "three\n"})
        for ref in ("refs/heads/uak-train/main-aaaaaaaaaaaa", "refs/tags/v7.0.0"):
            tier, out = push_tier(repo, before, after, ref=ref)
            expect(tier == "full" and "shards=[{" in out and "wshards=[{" in out, "the candidate or tag %s of documents runs the whole matrix: %s" % (ref, out[:200]))
        expect(push_tier(repo, before, after, extra=("--tested-run", URL))[0] == "tested", "main with a tested run is tested")
        expect(push_tier(repo, before, after)[0] == "docs", "the same push as main is docs")
    ci = workflow()
    expect(ci.index("- id: tested") < ci.index("- id: before") < ci.index("- id: pick"), "tested, before and pick run in that order")
    head = ci.split("\njobs:")[0]
    expect(re.search(r"(?s)push:\s*\n\s*branches:\s*\[[^\]]*'uak-train/\*\*'[^\]]*\]", head), "a push of a uak-train/ branch still runs the workflow")
    return "train, tag, branch, tested, workflow change"


def an_unreadable_before_runs_the_whole_matrix(r):
    cs = select_module()
    with tempfile.TemporaryDirectory(prefix="uak-docs-only-") as tmp:
        repo = make_repo(tmp)
        c1 = git(repo, "rev-parse", "HEAD")
        c2 = commit(repo, {DOC: "two\n"})
        expect(push_tier(repo, c1, c2)[0] == "docs", "the control: a readable before of documents is docs")
        for what, before in (("all zeros (a new branch)", "0" * 40), ("empty", ""), ("a commit that is not in the history", "ab" * 20), ("not a commit", "not-a-sha")):
            tier, out = push_tier(repo, before, c2)
            expect(tier == "full" and "shards=[{" in out, "a before that is %s runs the whole matrix: %s" % (what, out[:200]))
        # a force push: the old tip is in the history but is not an ancestor of the new one
        git(repo, "checkout", "-q", "-b", "other", c1)
        c3 = commit(repo, {DOC: "three\n"})
        expect(push_tier(repo, c2, c3)[0] == "full", "a force push (before is not an ancestor of after) runs the whole matrix")
        # a diff that fails (not a repository) and no before at all
        notrepo = Path(tmp) / "plain"
        notrepo.mkdir()
        p = run_selector("--event", "push", "--ref", "refs/heads/main", "--before", c1, "--after", c2, "--repo", str(notrepo), "--github-output")
        expect(p.returncode == 0 and tier_of(p.stdout) == "full", "a failing diff runs the whole matrix: %s" % (p.stdout[:200] + p.stderr[-200:]))
        p = run_selector("--event", "push", "--ref", "refs/heads/main", "--github-output")
        expect(p.returncode == 0 and tier_of(p.stdout) == "full", "a push with no before runs the whole matrix")
        for bad in ("0" * 40, "", "zz"):
            try:
                cs.pushed_files(repo, bad, c2)
            except ValueError:
                continue
            raise Failure("expected: pushed_files refuses the before %r" % bad)
    # the workflow passes the before through env:, never inside a run: line, and the pick step with a before of zeros runs everything
    ci = workflow()
    expect(re.search(r"(?m)^        env:\n          BEFORE: \$\{\{ github\.event\.before \}\}\n        run: echo \"PUSH_BEFORE=\$BEFORE\" >> \"\$GITHUB_ENV\"", ci),
           "the before reaches its step through env: and a run: line holds only $BEFORE")
    for line in ci.splitlines():
        if line.lstrip().startswith(("run:", "- run:")):
            expect("github.event.before" not in line, "no ${{ }} of the event inside a run: line: %s" % line.strip())
    pick = re.search(r"(?ms)^      - id: pick\n(.*?)(?=^  [a-z][a-z-]*:\n)", ci).group(1)
    expect('--before="${PUSH_BEFORE:-}"' in pick and '--after "$GITHUB_SHA"' in pick, "the pick step hands the selector the before and the new tip")
    sys.path.insert(0, str(REPO / "kit" / ".uak" / "tests"))
    env, script = (None, None)
    m = re.search(r"(?ms)^      - id: pick\n(.*?)(?=^      - |^  [a-z][a-z-]*:\n|\Z)", ci)
    block = m.group(1)
    script = block.split("run: |\n", 1)[1]
    script = "\n".join(l[10:] if l.startswith("          ") else l for l in script.splitlines()) + "\n"
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(REPO), stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
    with tempfile.TemporaryDirectory(prefix="uak-docs-only-pick-") as tmp:
        tmp = Path(tmp)
        out, summary = tmp / "github_output", tmp / "summary"
        out.write_text("", encoding="utf-8")
        summary.write_text("", encoding="utf-8")
        wenv = dict(os.environ, GITHUB_SHA=head, GITHUB_OUTPUT=out.as_posix(), GITHUB_STEP_SUMMARY=summary.as_posix(), RUNNER_TEMP=tmp.as_posix(),
                    EVENT="push", REF="refs/heads/main", LABELS="", TIER_INPUT="", BASE="HEAD", FULL_S="", FULL_W="", PUSH_BEFORE="0" * 40)
        wenv.pop("TESTED_RUN", None)
        p = subprocess.run([select_module()._bash(), "-e", "-c", script.replace("python3", '"%s"' % Path(sys.executable).as_posix())], cwd=str(REPO), env=wenv,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        got = out.read_text(encoding="utf-8")
        expect(p.returncode == 0 and re.search(r"(?m)^tier=full$", got), "the pick step with a before of zeros runs the whole matrix: %s" % (p.stdout[-300:] + got[:200]))
    return "zeros, empty, unknown, force push, failing diff, no before"


def the_docs_tier_turns_ci_green(r):
    cs = select_module()
    ok = {"discover": {"result": "success"}, "docs": {"result": "success"}, "suite": {"result": "skipped"}, "windows": {"result": "skipped"}}
    planned = ["discover", "docs"]
    expect(cs.gate(ok, planned) == [], "ci passes when discover and docs succeeded and the matrix was not planned: %s" % cs.gate(ok, planned))
    expect(cs.gate(dict(ok, docs={"result": "failure"}), planned) != [], "a failed docs job fails ci")
    expect(cs.gate(dict(ok, docs={"result": "skipped"}), planned) != [], "a docs job that was planned and skipped fails ci")
    expect(cs.gate(dict(ok, docs={"result": "cancelled"}), planned) != [], "a cancelled docs job fails ci")
    expect(cs.gate(dict(ok, discover={"result": "failure"}), planned) != [], "a failed discover fails ci")
    expect(cs.gate({k: v for k, v in ok.items() if k != "docs"}, planned) != [], "ci that does not wait for docs fails when docs was planned")
    expect(cs.gate(dict(ok, suite={"result": "success"}), planned) == [], "a job the tier did not plan that ran is no problem for the gate")
    # the other tiers do not plan docs, and docs is skipped for them
    for tier in ("full", "first", "tested"):
        why = "x"
        m = cs.matrices(tier, cs.select([]))
        expect("docs" not in cs.github_output(tier, why, m).split("planned=")[1].splitlines()[0].split(","), "tier %s plans no docs job" % tier)
    ci = workflow()
    ci_job = job_body("ci", ci)
    expect(re.search(r"(?m)^    needs: \[discover, docs, suite, windows\]", ci_job), "ci waits for docs: %s" % ci_job[:200])
    expect("PLANNED: ${{ needs.discover.outputs.planned }}" in ci_job, "ci is told what the tier planned")
    pick_out = re.search(r"(?m)^      tier: \$\{\{ steps\.pick\.outputs\.tier \}\}", ci)
    expect(pick_out is not None, "discover prints the tier")
    # the lint that guards the workflow accepts it
    sys.path.insert(0, str(REPO / "scripts"))
    lint = subprocess.run([sys.executable, str(REPO / "scripts" / "kit_lint.py")], cwd=str(REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    bad = [l for l in lint.stdout.splitlines() if ".github/workflows/test.yml" in l or "ci_select" in l]
    expect(not bad, "kit_lint finds nothing in the workflow or the selector: %s" % bad[:3])
    return "gate: 7 cases, ci waits for docs, lint clean"


def a_docs_run_never_closes_the_red_main_issue(r):
    cs = select_module()
    sha = "0123456789abcdef0123456789abcdef01234567"
    issue = [{"number": 7, "title": "main is red at fedcba9"}]
    url = "https://example.invalid/run/9"
    plan = cs.plan_issue(sha, [], {}, None, issue, url, ci_result="success", tier="docs")
    expect(plan["action"] == "none", "a green run of tier docs on a red main closes nothing: %s" % plan)
    for tier in ("full", "tested"):
        plan = cs.plan_issue(sha, [], {}, None, issue, url, ci_result="success", tier=tier)
        expect(plan["action"] == "close" and plan["number"] == 7, "a green run of tier %s closes it: %s" % (tier, plan))
    for tier in ("", "first", "unknown"):
        expect(cs.plan_issue(sha, [], {}, None, issue, url, ci_result="success", tier=tier)["action"] == "none", "tier %r (not a run of the matrix) closes nothing" % tier)
    expect(cs.plan_issue(sha, [], {}, None, issue, url)["action"] == "close", "a caller that does not say the tier keeps the old behaviour")
    expect(cs.plan_issue(sha, [], {}, None, [], url, ci_result="success", tier="docs")["action"] == "none", "no issue open, tier docs: nothing")
    plan = cs.plan_issue(sha, ["docs"], {}, None, [], url, ci_result="failure", tier="docs")
    expect(plan["action"] == "create" and "docs" in plan["body"], "a docs job that failed on main is still a red main: %s" % plan["action"])
    plan = cs.plan_issue(sha, ["docs"], {}, None, issue, url, ci_result="failure", tier="docs")
    expect(plan["action"] == "comment", "and it is added to the open issue: %s" % plan["action"])
    # the command takes the tier and applies the plan with it (the forge is replaced by a recording stub)
    p = run_selector("issue", "--help")
    expect("--tier" in p.stdout, "the issue command takes --tier: %s" % p.stdout[-300:])
    calls = []

    def fake_gh(*a):
        calls.append(a)
        if a[0] == "api" and "jobs" in a[1]:
            return "\n".join(json.dumps({"name": n, "conclusion": "success", "started_at": "2026-12-03T10:00:00Z", "completed_at": "2026-12-03T10:01:00Z"}) for n in ("discover", "docs", "ci"))
        if a[0] == "issue" and a[1] == "list":
            return json.dumps(issue)
        return ""
    keep = cs._gh
    try:
        cs._gh = fake_gh
        for tier, closes in (("docs", False), ("full", True), ("tested", True)):
            del calls[:]
            rc = cs.cmd_issue(["--sha", sha, "--run-id", "9", "--repo", "o/r", "--ci-result", "success", "--tier", tier, "--apply"])
            did = any(c[:2] == ("issue", "close") for c in calls)
            expect(rc == 0 and did == closes, "the command with tier %s %s the issue: %s" % (tier, "closes" if closes else "leaves", calls[-2:]))
    finally:
        cs._gh = keep
    red = job_body("red-main")
    expect(re.search(r"(?m)^    needs: \[ci, discover\]", red), "red-main needs discover for the tier: %s" % red[:200])
    expect("TIER: ${{ needs.discover.outputs.tier }}" in red and '--tier "$TIER"' in red, "red-main hands the script the tier of the run")
    expect("github.ref == 'refs/heads/main'" in red, "red-main still runs for main only")
    return "docs closes nothing; full and tested close; a failed docs job opens"


def the_files_the_readme_shows_are_not_documents(r):
    """The reject of UAK-273 (reviewer, 2026-12-03): deleting an image the README shows (the dash one) was a "document" (no test NAMES the file), the docs job
    was green, and test_readme.py (images_show_todays_product_with_alt_text reads the paths out of README.md) would have failed on main."""
    cs = select_module()
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    shown = sorted(set(re.findall(r"(docs/media/[^)\s\"']+)", readme)))
    expect(len(shown) >= 3, "the README shows images of docs/media/: %s" % shown)
    # The names are put together here: a test that names an image makes it "read by a test", and then the case proves nothing.
    dash, demo = "docs/media/" + "da" + "sh.png", "docs/media/" + "de" + "mo.svg"
    expect(dash in shown and demo in shown, "the README shows the two images of the reject: %s" % shown)
    for path in shown + [dash, demo]:
        for status in ("D", "M", "A"):
            expect(cs.docs_only([(status, path)]) is False, "%s %s is not a documents-only change" % (status, path))
        expect(cs.decide("pull_request", [], "", [("D", path)])[0] == "first", "deleting %s runs the first tier, as before" % path)
        expect(cs.decide("push", [], "", [("D", path)], ref="refs/heads/main")[0] == "full", "a push of main that deletes %s runs the whole matrix" % path)
    # through a real repository and the script: the reviewer's exact case
    with tempfile.TemporaryDirectory(prefix="uak-docs-only-") as tmp:
        repo = make_repo(tmp)
        (repo / "docs" / "media").mkdir(parents=True)
        (repo / dash).write_bytes(b"\x89PNG\r\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "image")
        before = git(repo, "rev-parse", "HEAD")
        after = commit(repo, {}, remove=(dash,))
        tier, out = push_tier(repo, before, after)
        expect(tier == "full" and "shards=[{" in out, "a push of main that deletes the image of the README runs the whole matrix: %s" % out[:200])
        git(repo, "checkout", "-q", "-b", "side", before)
        tip = commit(repo, {}, remove=(dash,))
        p = run_selector("main", tip, "--repo", str(repo), "--event", "pull_request", "--github-output")
        expect(p.returncode == 0 and tier_of(p.stdout) == "first", "a pull request that deletes it runs the first tier: %s" % (p.stdout[:200] + p.stderr[-200:]))
    return "%d images shown by the README, push and pull request, real repository" % len(shown)


def only_a_regular_markdown_file_is_a_document(r):
    cs = select_module()
    table = [
        ("a .py under docs/", [("M", "docs/" + "zz273" + "-tool.py")]),
        ("a .sh under docs/", [("A", "docs/plans/" + "zz273" + "-run.sh")]),
        ("a .yml under docs/", [("M", "docs/" + "zz273" + "-flow.yml")]),
        ("a .yaml under docs/", [("M", "docs/" + "zz273" + "-flow.yaml")]),
        ("a .json under docs/", [("M", "docs/" + "zz273" + "-data.json")]),
        ("a .html under docs/", [("M", "docs/" + "zz273" + "-page.html")]),
        ("a .txt under docs/", [("M", "docs/" + "zz273" + "-note.txt")]),
        ("a .markdown under docs/", [("M", "docs/" + "zz273" + "-note.markdown")]),
        ("an upper-case .MD under docs/", [("M", "docs/" + "zz273" + "-note.MD")]),
        ("a .Md under docs/", [("M", "docs/" + "zz273" + "-note.Md")]),
        ("a .md.txt under docs/", [("M", "docs/" + "zz273" + "-note.md.txt")]),
        ("a .png under docs/", [("D", "docs/" + "zz273" + "-pic.png")]),
        ("a .svg under docs/", [("M", "docs/" + "zz273" + "-pic.svg")]),
        ("a file with no extension under docs/", [("M", "docs/" + "zz273" + "-LICENSE")]),
        ("a top-level .MD", [("M", "ZZ273" + ".MD")]),
        ("a top-level .txt", [("M", "ZZ273" + ".txt")]),
        ("a top-level .py", [("M", "zz273" + ".py")]),
        ("a top-level .md that is only the extension", [("M", ".md")]),
        ("a hidden top-level .md", [("M", ".zz273" + ".md")]),
    ]
    for what, changed in table:
        expect(cs.docs_only(changed) is False, "%s is not a document" % what)
        expect(cs.decide("pull_request", [], "", changed)[0] != "docs", "%s: a pull request does not get tier docs" % what)
        expect(cs.decide("push", [], "", changed, ref="refs/heads/main")[0] == "full", "%s: a push of main runs the whole matrix" % what)
    for path in (DOC, DOC2, TOP, "docs/plans/" + "zz273" + ".md"):
        expect(cs.docs_only([("M", path)]) is True, "the control: %s is a document" % path)
    # a NEW top-level .md that no test names is a document on purpose: nothing reads a file nobody names, and the docs job
    # runs the linter and test_readme.py on it (a README that links it is checked there)
    expect(cs.docs_only([("A", "ZZ273" + "-NEW" + ".md")]) is True, "a new top-level .md no test names stays a document")
    return "%d names that are not documents, 4 controls" % len(table)


def only_a_regular_file_with_the_same_mode_is_a_document(r):
    cs = select_module()
    A = [("A", DOC)]
    M = [("M", DOC)]
    D = [("D", DOC)]
    table = [
        ("a symlink added", A, ("000000", "120000")),
        ("a symlink deleted", D, ("120000", "000000")),
        ("a link in place of the file", [("T", DOC)], ("100644", "120000")),
        ("an executable added", A, ("000000", "100755")),
        ("an executable edited", M, ("100755", "100755")),
        ("the executable bit set", M, ("100644", "100755")),
        ("the executable bit cleared", M, ("100755", "100644")),
        ("a gitlink (a submodule) added", A, ("000000", "160000")),
        ("a gitlink changed", M, ("160000", "160000")),
        ("a mode that does not make sense", M, ("100644", "100664")),
        ("an added file that says it was there", A, ("100644", "100644")),
        ("a deleted file that says it stays", D, ("100644", "100644")),
        ("an edit that says the file is new", M, ("000000", "100644")),
    ]
    for what, changed, modes in table:
        for event, ref in (("push", "refs/heads/main"), ("pull_request", "")):
            got = cs.decide(event, [], "", changed, ref=ref, modes={changed[0][1]: modes})[0]
            expect(got != "docs", "%s is not a document (%s gives %s)" % (what, event, got))
    for what, changed, modes in (("a regular file added", A, ("000000", "100644")), ("a regular file edited", M, ("100644", "100644")), ("a regular file deleted", D, ("100644", "000000"))):
        expect(cs.decide("pull_request", [], "", changed, modes={DOC: modes})[0] == "docs", "the control: %s is a document" % what)
    # the modes are not known: the working tree is not asked, the answer is the full tier
    real = cs._real_docs_only
    expect(real([("M", DOC)]) is False and real([("M", DOC)], None, None) is False, "no modes at all: not a document")
    expect(real([("M", DOC)], None, {}) is False, "no mode for the path: not a document")
    expect(real([("M", DOC)], None, {DOC: ()}) is False and real([("M", DOC)], None, {DOC: None}) is False, "an unreadable mode: not a document")
    expect(real([("M", DOC), ("M", DOC2)], None, {DOC: ("100644", "100644")}) is False, "one file with no mode among documents: not a document")
    p = run_selector("--event", "pull_request", "--changed", "M\t" + DOC, "--github-output")
    expect(p.returncode == 0 and tier_of(p.stdout) == "first", "--changed with no modes runs the first tier: %s" % p.stdout[:200])
    # the same through a real repository (the modes come from the diff, not from the files on disk)
    with tempfile.TemporaryDirectory(prefix="uak-docs-only-") as tmp:
        repo = make_repo(tmp)
        c1 = git(repo, "rev-parse", "HEAD")
        control = commit(repo, {DOC2: "n\n"})
        expect(push_tier(repo, c1, control)[0] == "docs", "the control: a new regular document is docs")
        expect(select_module().pushed_files(repo, c1, control).modes == {DOC2: ("000000", "100644")}, "the modes come from the diff")
        # an executable bit on a document that already exists
        git(repo, "update-index", "--chmod=+x", DOC)
        git(repo, "commit", "-q", "-m", "x")
        x = git(repo, "rev-parse", "HEAD")
        expect(push_tier(repo, control, x)[0] == "full", "a change of the executable bit of a document runs the whole matrix")
        # an edit that clears the bit in the same commit (set explicitly: Windows has no executable bit on disk to bring it back)
        (repo / DOC).write_text("again\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "update-index", "--chmod=-x", DOC)
        git(repo, "commit", "-q", "-m", "z")
        z = git(repo, "rev-parse", "HEAD")
        expect(git(repo, "ls-tree", z, DOC).startswith("100644"), "the fixture: the edit cleared the bit")
        expect(push_tier(repo, x, z)[0] == "full", "an edit that clears the executable bit runs the whole matrix")
        # a symlink added under docs/ (git stores it as mode 120000 even where the file system cannot make one)
        link = "docs/" + "zz273" + "-link.md"
        sha = subprocess.run(["git", "-C", str(repo), "hash-object", "-w", "--stdin"], input="README.md", stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
        git(repo, "update-index", "--add", "--cacheinfo", "120000,%s,%s" % (sha, link))
        git(repo, "commit", "-q", "-m", "link")
        w = git(repo, "rev-parse", "HEAD")
        expect(push_tier(repo, z, w)[0] == "full", "a symlink added under docs/ runs the whole matrix")
        # a .py, a .sh and a .yml under docs/
        v = commit(repo, {"docs/" + "zz273" + "-t.py": "print(1)\n", "docs/" + "zz273" + "-t.sh": "echo 1\n", "docs/" + "zz273" + "-t.yml": "a: 1\n"})
        expect(push_tier(repo, w, v)[0] == "full", "a .py, a .sh and a .yml under docs/ run the whole matrix")
    return "%d modes that are not regular, unknown modes, real repository" % len(table)


def the_docs_job_runs_the_readme_test(r):
    d = job_body("docs", workflow())
    steps = re.findall(r"(?m)^        run: (.*)$", d)
    expect("python3 scripts/ci_select.py readme" in steps, "the job docs runs the README's test (its images and links to the guides; kit_lint forbids naming a test file in the workflow): %s" % steps)
    expect((REPO / "kit" / ".uak" / "tests" / "test_readme.py").is_file(), "the test it runs is there")
    p = subprocess.run([sys.executable, str(REPO / "scripts" / "ci_select.py"), "readme"], cwd=str(REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    expect(p.returncode == 0 and "README_RESULT PASS" in p.stdout, "run from the repository's root, as the job does, it passes: %s" % p.stdout[-300:])
    agents = [l for l in (REPO / "AGENTS.md").read_text(encoding="utf-8").splitlines() if l.startswith("8. ")][0]
    expect("README's test" in agents and "docs/media/" in agents and "regular" in agents, "rule 8 says the rule as it is: %s" % agents[agents.index("changes only documents"):][:300])
    cs = select_module()
    why = cs.decide("pull_request", [], "", [("M", DOC)])[1]
    expect("regular .md" in why and "docs/media/" in why, "the summary line says the rule as it is: %s" % why)
    return "the docs job runs test_readme.py"


TESTS = [a_docs_only_push_runs_the_checks_only, a_docs_only_pull_request_runs_the_checks_only, a_document_a_test_reads_keeps_the_tier,
         a_kit_file_is_never_a_document, a_train_candidate_of_documents_runs_whole, an_unreadable_before_runs_the_whole_matrix,
         the_docs_tier_turns_ci_green, a_docs_run_never_closes_the_red_main_issue, the_files_the_readme_shows_are_not_documents,
         only_a_regular_markdown_file_is_a_document, only_a_regular_file_with_the_same_mode_is_a_document, the_docs_job_runs_the_readme_test]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    if not source_repository():
        print("CI_DOCS_ONLY_RESULT PASS passed=0 failed=0 (no kit source repository here: the selection is made by its scripts/)")
        return 0
    failed = 0
    for test in TESTS:
        if args.case and test.__name__ not in args.case:
            continue
        started = time.monotonic()
        try:
            note = test(None)
            print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s)" % (test.__name__, str(exc)[:1500]))
    print("CI_DOCS_ONLY_RESULT %s passed=%d failed=%d" % ("PASS" if not failed else "FAIL", len(TESTS) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
