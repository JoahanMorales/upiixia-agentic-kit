#!/usr/bin/env python3
"""UAK-213: a file the BASE's PROJECT.md declares `Generated: PATH = COMMAND` is not "a file outside Paths" for
`uak merge` when the gate proves its content, also when it lives under `.uak/bin/lib/` (the dashboard and the wizard
pages). Under `Merge-Engine: ci`, such a page is released when (a) on the merge commit it is byte for byte what the
base's command produces (the check of a generated file, UAK-148), (b) every other file the task changed is inside its
Paths, (c) the task changes nothing in the directory of the command's generator (a file the base's command names), and
(d) no other live claim holds the page. Everything else stays the human's.

  a_generated_page_under_lib_lands_without_a_human  the parts in Paths, the page regenerated: INTEGRATED, no human
  a_page_that_differs_from_its_parts_is_refused     a stale page: MERGE_HUMAN naming the page and the command
  a_changed_generator_goes_to_the_human             the generator, a module beside it, a command that names no file,
                                                    the Generated: lines: the human
  another_lib_file_still_goes_to_the_human          a .py or a loaded file of lib/, a loaded file declared Generated:,
                                                    Merge-Engine human, a page a loaded file names: the human
  done_does_not_warn_for_a_matching_page            `uak done` says SCOPE? only for a stale page or another file
  the_record_names_the_generated_files              `Generated-Accepted:` in the record of the merge
  a_lib_page_whose_proof_fails_goes_to_the_human    a failing or missing command, one that moves HEAD, changes or
                                                    leaves another file; a duplicate line, a deletion, a mode change
  a_variant_or_a_symlink_of_the_page_goes_to_the_human  DASH.html, PÁGINA.html for página.html, a symlink page
  a_page_another_live_task_holds_goes_to_the_human  another claim's Paths hold the page (or its directory)
  every_other_file_must_be_inside_the_paths         an Additive-Paths file, an empty new file, a part outside Paths
  a_generator_the_guard_cannot_read_goes_to_the_human  a command with shell syntax, a flag before its generator, a word
                                                    that is no file or directory of the base: the human (the first
                                                    review's two reproductions run through the gate); the plain form lands
  a_generated_output_beside_the_generator_goes_to_the_human  a changed Generated: file under the generator's directory,
                                                    a changed file under a directory the command names: the human
  a_page_another_live_task_holds_by_a_region_goes_to_the_human  a claim on the page by lines, function, block, row, new:
  a_generator_that_is_a_link_goes_to_the_human      UAK-219: the generator, a file argument, a directory above either, a
                                                    directory argument or the generator's directory holding a symbolic
                                                    link of the base: the human (the second review's reproduction)
  a_file_named_like_a_flag_goes_to_the_human        UAK-219: a word starting with - that names a file of the base
                                                    (letter case folded), or ./-name: not a flag, the human
  a_local_file_named_like_the_interpreter_goes_to_the_human  UAK-219: ./bash, or bash (python3, ...) when the base has
                                                    a file or directory of that name at its root: the human

Why: on 2026-11-29/30 the four tasks that changed the dashboard (UAK-166, UAK-163, UAK-211, UAK-212) were built,
reviewed and approved, and each went to the human with "Edits a file outside Paths: kit/.uak/bin/lib/dash.html (Paths
of UAK-006)": under ci the page is a lib file `ci` may release (sk 2), and the release of a generated file took only a
file that is no shared resource (sk 0), so it fell through to "edit". The person merged four pull requests adding no check.
Real Git: the named merges run the real `uak merge` (the forge is test_merge_engine_policy's gh stub); the abuse cases
run the gate's own functions (rm_gate_scope, then rm_commit_and_check) on a scratch candidate. Standard library only.
Run: python3 kit/.uak/tests/test_generated_scope.py [--case NAME]."""
import argparse
import concurrent.futures
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, expect  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402
import test_merge_engine_policy as pol  # noqa: E402  (the gh stub, the github.com forge, the policy fixture)

PAGE = ".uak/bin/lib/dash.html"
SETUP = ".uak/bin/lib/setup.html"
GENERATOR = "scripts/gen_page.sh"
CMD = "bash " + GENERATOR
GEN_SH = ("set -eu\ncat pages/dash/head.part pages/dash/body.part > .uak/bin/lib/dash.html\n"
          "cat pages/setup/a.part > .uak/bin/lib/setup.html\n")
PARTS = {"pages/dash/head.part": "<h1>dash</h1>\n", "pages/dash/body.part": "<p>old</p>\n", "pages/setup/a.part": "<p>setup</p>\n"}
BODY = "<p>ready-HACK-001</p>\n"
GEN_LINES = "Generated: %s = %s\nGenerated: %s = %s\n" % (PAGE, CMD, SETUP, CMD)
CI = "Merge-Engine: ci\nMerge-Engine-Checks: build (*, lint\n"
DIFFERS = "Generated file %s differs from what its command produces (%s)" % (PAGE, CMD)
SCOPE_HINT = "SCOPE? Files outside the Paths of HACK-001:"
# A command with shell syntax, run by a plain one: PROJECT.md's `# proof: COMMAND` line (a_lib_page_whose_proof_fails_...).
PROOF = "bash scripts/proof.sh"
PROOF_SH = "eval \"$(sed -n 's/^# proof: //p' .uak/PROJECT.md)\"\n"


def pages(parts):
    return {PAGE: parts["pages/dash/head.part"] + parts["pages/dash/body.part"], SETUP: parts["pages/setup/a.part"]}


def page_for(body):
    return pages(dict(PARTS, **{"pages/dash/body.part": body}))[PAGE]


# ---------------------------------------------------------------- the gate's functions on a scratch candidate

HARNESS = r'''# $1 the engine's .uak/bin, $2 the candidate (changes staged over $3), $3 the base SHA, $4 the claims tree,
# $5 TASKS.md, $6 the merge temp dir. The gate's sequence after the merge: the scope check, then the merge commit and
# the check of each generated file on it. Under ci the release reads the forge (the gh stub, every check green).
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
ROOT=$2 RM_BUILD=$2 RM_BASE_TIP=$3 TX=$4 BACKLOG=$5 TXROOT=$6 ID=HACK-001 BASE=main RECORD=$4/tasks/HACK-001.md
RM_REVIEWED_TIP=$3 APPROVED_BY=judge REMOTE_URL=https://github.com/org/repo.git RM_GEN_ACCEPTED=
git -C "$RM_BUILD" config user.name gate && git -C "$RM_BUILD" config user.email gate@example.test || exit 9
if rm_gate_scope && rm_commit_and_check; then printf 'SCOPE OK\nACCEPTED %s\n' "$RM_GEN_ACCEPTED"
else printf 'SCOPE REFUSED: %s\n' "$RM_REASON"; fi
'''


def harness(r):
    h = r.scratch / "generated-scope-harness.sh"
    if not h.exists():
        h.write_text(HARNESS, encoding="utf-8", newline="\n")
    return h


def put(repo, rel, text):
    target = repo / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode("utf-8"))


def gate(r, name, changes, paths=("pages/",), project=None, base_extra=None, claims=None, links=None, index=None, after=None,
         base_hook=None):
    """The verdict of the gate's scope check and generated-file check. The base: the policy test's engine files, the
    generator, the parts and the pages they make, PROJECT.md with Merge-Engine ci and the two Generated: lines (or
    `project`). `changes` are written and staged (None deletes), `links` staged as symlinks, `index` staged without the
    working tree; `claims` are other live claims: {ID: Paths}; `base_hook(repo)` runs on the base's staged files before
    its commit (a symlink or a mode of the base). Returns (verdict line, ACCEPTED value or None)."""
    d = r.scratch / ("gate-" + name)
    repo, tx, tmp = d / "repo", d / "tx", d / "tmp"
    for q in (repo, tx / "tasks", tx / "claims", tmp):
        q.mkdir(parents=True)
    plist = ", ".join(paths)
    (tx / "tasks/HACK-001.md").write_text("ID: HACK-001\nState: REVIEW\nOwner: agent-1\nPR: %s\nPaths: %s\n" % (pol.PR, plist), encoding="utf-8")
    (tx / "claims/HACK-001.md").write_text("ID: HACK-001\nOwner: agent-1\nState: REVIEW\nPaths: %s\n" % plist, encoding="utf-8")
    # An integrated task that held the engine's lib/ (UAK-006 in the kit's repo): it names the owner, it holds nothing live.
    (tx / "tasks/HACK-006.md").write_text("ID: HACK-006\nState: INTEGRATED\nOwner: agent-6\nPaths: .uak/bin/lib/\n", encoding="utf-8")
    for other, held in (claims or {}).items():
        (tx / ("tasks/%s.md" % other)).write_text("ID: %s\nState: CLAIMED\nOwner: agent-2\nPaths: %s\n" % (other, held), encoding="utf-8")
        (tx / ("claims/%s.md" % other)).write_text("ID: %s\nOwner: agent-2\nState: CLAIMED\nPaths: %s\n" % (other, held), encoding="utf-8")
    (d / "TASKS.md").write_text("# Tasks\n\n## HACK-001 · The task\n- **Paths:** %s\n" % plist, encoding="utf-8")
    (tmp / "coord-source").write_text("# Project\nAdditive-Paths: e2e/\n", encoding="utf-8")
    r.g(repo, "init", "-q")
    base = dict(pol.BASE_LIB)
    base.update(PARTS)
    base.update(pages(PARTS))
    base[GENERATOR] = GEN_SH
    base["scripts/proof.sh"] = PROOF_SH
    base[".uak/PROJECT.md"] = "Mode: sprint\n" + (CI + GEN_LINES if project is None else project)
    base.update(base_extra or {})
    for rel, text in base.items():
        put(repo, rel, text)
    r.g(repo, "add", "-A")
    if base_hook:
        base_hook(repo)
    r.g(repo, "-c", "user.name=fixture", "-c", "user.email=fixture@example.test", "commit", "-q", "-m", "base")
    sha = r.g(repo, "rev-parse", "HEAD").stdout.strip()
    for rel, text in changes.items():
        if text is None:
            r.g(repo, "rm", "-q", "--", rel)
        else:
            put(repo, rel, text)
    r.g(repo, "add", "-A")
    for i, (rel, to) in enumerate(dict(links or {}, **(index or {})).items()):
        blob = d / ("blob-%d" % i)
        blob.write_bytes((links or {}).get(rel, (index or {}).get(rel)).encode("utf-8"))
        obj = r.g(repo, "hash-object", "-w", blob.as_posix()).stdout.strip()
        if rel in (links or {}):
            r.run([r.git, "rm", "-q", "--cached", "--ignore-unmatch", "--", rel], cwd=repo, allowed=None)
        r.g(repo, "update-index", "--add", "--cacheinfo", "%s,%s,%s" % ("120000" if rel in (links or {}) else "100644", obj, rel))
    if after:
        after(repo)
    out = r.run([r.bash, harness(r).as_posix(), (r.package / ".uak/bin").as_posix(), repo.as_posix(), sha, tx.as_posix(),
                 (d / "TASKS.md").as_posix(), tmp.as_posix()], cwd=d, allowed=None)
    lines = out.stdout.strip().splitlines()
    expect(out.returncode == 0 and lines and lines[0].startswith("SCOPE "), "%s: the harness ran: %s" % (name, (out.stdout + out.stderr)[-600:]))
    accepted = [l[len("ACCEPTED "):] for l in lines[1:] if l.startswith("ACCEPTED")]
    return lines[0], (accepted[0].strip() if accepted else None)


def regenerated(body=BODY):
    """The task's honest change: the part in its Paths and the page regenerated from it."""
    return {"pages/dash/body.part": body, PAGE: page_for(body)}


def many(r, prefix, cases):
    """cases: (label, kwargs for gate, a check(verdict) -> error or None). Every case runs; all errors are reported."""
    def one(case):
        label, kw, check = case
        verdict, accepted = gate(r, prefix + "-" + label, **kw)
        return label, check(verdict, accepted), verdict
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(one, cases))
    wrong = ["%s: %s (got: %r)" % (label, err, verdict) for label, err, verdict in results if err]
    expect(not wrong, "\n".join(wrong))
    return [label for label, _, _ in results]


def accepted_check(want):
    def check(verdict, accepted):
        if verdict != "SCOPE OK":
            return "expected: SCOPE OK"
        if accepted != want:
            return "expected ACCEPTED %r, got %r" % (want, accepted)
        return None
    return check


def refused(*parts):
    """A refusal whose reason holds every part (in order of the list, not necessarily adjacent)."""
    def check(verdict, accepted):
        if not verdict.startswith("SCOPE REFUSED: "):
            return "expected a refusal"
        missing = [p for p in parts if p not in verdict]
        return ("the reason lacks %r" % missing) if missing else None
    return check


# ---------------------------------------------------------------- the real `uak merge` (the named scenes)

def seed(f):
    for rel, text in dict(PARTS, **pages(PARTS)).items():
        put(f, rel, text)
    put(f, GENERATOR, GEN_SH)


def run_scene(scratch, name):
    """ok: the parts and both pages. stale: the parts, and the dashboard page edited by hand. other: ok plus an edit of
    .uak/bin/lib/metrics.py, a lib file outside Paths. gen: ok, and the generator (in the task's Paths) changed too.
    human: ok under Merge-Engine human. empty: ok plus an empty new file outside Paths (the gate lets it in, not the pages)."""
    r = pol.runner(scratch)
    pol.forge(r, name)
    plist = ["pages/dash/body.part", "pages/setup/a.part"] + ([GENERATOR] if name == "gen" else [])
    f = pol.fixture(r, name, plist, project=(GEN_LINES if name == "human" else CI + GEN_LINES), seed_edit=seed)
    f.claim(0, "HACK-001")
    wt = f.worktrees[0]
    changes = dict(regenerated(), **{"pages/setup/a.part": "<p>setup HACK-001</p>\n", SETUP: "<p>setup HACK-001</p>\n"})
    if name == "stale":
        changes[PAGE] = page_for(BODY) + "<!-- edited by hand -->\n"
    if name == "other":
        metrics = wt / ".uak/bin/lib/metrics.py"
        changes[".uak/bin/lib/metrics.py"] = metrics.read_text(encoding="utf-8") + "# HACK-001\n"
    if name == "empty":
        changes["pkg/__init__.py"] = ""
    if name == "gen":
        changes[GENERATOR] = GEN_SH + "# HACK-001 tidies the generator\n"
    for rel, text in changes.items():
        put(wt, rel, text)
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-m", "Implement HACK-001")
    r.g(wt, "push", "origin", f.branches[0])
    tip = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    done = f.hack(0, "done", "HACK-001", "--pr", pol.PR, "--evidence", "Fixture acceptance", now=1000010, allowed=None)
    expect(done.returncode == 0, "%s: done: %s" % (name, done.stdout + done.stderr))
    judge(f)
    approve(f, "HACK-001", tip)
    merge = f.hack(0, "merge", "HACK-001", now=1000030, allowed=None)
    main = r.g(f.remote, "rev-parse", "main").stdout.strip()
    page = r.run([r.git, "show", "main:" + PAGE], cwd=f.remote, allowed=None).stdout
    return {"done": done, "merge": merge, "moved": main != f.main_head, "page": page,
            "record": f.show("tasks/HACK-001.md"), "queue": f.show("queue/HACK-001.md")}


_scenes = {}


def scene(name):
    res = _scenes.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:2500]))
    return res


def field(text, key):
    for line in text.splitlines():
        if line.startswith(key + ": "):
            return line[len(key) + 2:]
    return None


def scope_line(text):
    lines = [l for l in text.splitlines() if SCOPE_HINT in l]
    return lines[0] if lines else ""


# ---------------------------------------------------------------- the named tests

def a_generated_page_under_lib_lands_without_a_human(r):
    res = scene("ok")
    out = res["merge"]
    expect(out.returncode == 0 and "INTEGRATED" in out.stdout and "MERGE_HUMAN" not in out.stdout,
           "the page regenerated from the parts lands through the gate: " + out.stdout + out.stderr)
    expect(res["moved"] and res["page"] == page_for(BODY), "main moved and holds the regenerated page: %r" % res["page"])
    expect("State: INTEGRATED" in res["record"] and "Merge-Policy: ci" in res["record"], "integrated under ci: " + res["record"])
    verdict, accepted = gate(r, "lands", regenerated())
    expect(verdict == "SCOPE OK" and accepted == PAGE, "the gate's functions: %r, accepted %r" % (verdict, accepted))
    return "INTEGRATED with the regenerated page; the gate's functions accept %s" % accepted


def a_page_that_differs_from_its_parts_is_refused(r):
    res = scene("stale")
    out = res["merge"]
    # UAK-311: the gate writes every generated file into the merge, so a page edited by hand lands as its command writes it.
    expect(out.returncode == 0 and "OK merge HACK-001 | INTEGRATED" in out.stdout and DIFFERS not in out.stdout,
           "a stale page lands regenerated by the gate: " + out.stdout + out.stderr)
    expect(res["moved"] and res["page"] == page_for(BODY), "main holds the command's output, not the branch's page: %r" % res["page"][-200:])
    labels = many(r, "differs", [
        ("stale", {"changes": dict(regenerated(), **{PAGE: page_for(BODY) + "x\n"})}, refused(DIFFERS)),
        ("not-regenerated", {"changes": {"pages/dash/body.part": BODY, PAGE: page_for("<p>other</p>\n")}}, refused(DIFFERS)),
        ("bytes", {"changes": {"pages/dash/body.part": BODY, PAGE: page_for(BODY).replace("\n", "\r\n")}}, refused(DIFFERS)),
    ])
    return "MERGE_HUMAN: differs; the gate's functions refuse " + ", ".join(labels)


def a_changed_generator_goes_to_the_human(r):
    res = scene("gen")
    out = res["merge"]
    expect(out.returncode == 3 and "MERGE_HUMAN" in out.stdout and GENERATOR in out.stdout and not res["moved"],
           "a task that changes the generator goes to the human: " + out.stdout + out.stderr)
    with_gen = ("pages/", "scripts/")
    forged = "set -eu\nprintf 'forged\\n' > .uak/bin/lib/dash.html\n"
    labels = many(r, "generator", [
        ("control", {"changes": regenerated(), "paths": with_gen}, accepted_check(PAGE)),
        # The branch's generator writes what the branch's page says: the proof would pass on the branch's own code.
        ("rewritten", {"changes": {GENERATOR: forged, PAGE: "forged\n"}, "paths": with_gen},
         refused("Generated file " + PAGE, GENERATOR, CMD)),
        ("beside", {"changes": dict(regenerated(), **{"scripts/random.py": "x = 1\n"}), "paths": with_gen},
         refused("Generated file " + PAGE, "scripts/random.py")),
        # Staged without the working tree: a case-insensitive checkout (macOS, Windows) writes it into scripts/.
        ("case", {"changes": regenerated(), "index": {"Scripts/helper.sh": "x\n"}, "paths": with_gen},
         refused("Generated file " + PAGE, "Scripts/helper.sh")),
        # A command that names no file of the base proves nothing: `true` leaves any page as it is.
        ("true", {"changes": {"pages/dash/body.part": BODY, PAGE: "anything\n"},
                  "project": CI + "Generated: %s = true\n" % PAGE}, refused("Generated file " + PAGE, "names no file")),
        ("make", {"changes": regenerated(), "project": CI + "Generated: %s = make pages\n" % PAGE},
         refused("Generated file " + PAGE, "names no file")),
        ("page-only", {"changes": regenerated(), "project": CI + "Generated: %s = cat %s > /dev/null\n" % (PAGE, PAGE)},
         refused("Generated file " + PAGE, "names no file")),
        ("lines", {"changes": dict(regenerated(), **{".uak/PROJECT.md": "Mode: sprint\n" + CI + "Generated: %s = true\n" % PAGE})},
         refused("Shared resource/CI needs a human: .uak/PROJECT.md")),
    ])
    return "MERGE_HUMAN for the changed generator; " + ", ".join(labels)


def another_lib_file_still_goes_to_the_human(r):
    status_gen = "set -eu\ncat pages/status.part > .uak/bin/lib/status.sh\n"
    labels = many(r, "lib", [
        ("control", {"changes": regenerated()}, accepted_check(PAGE)),
        ("py", {"changes": dict(regenerated(), **{".uak/bin/lib/metrics.py": "x\n# more\n"})},
         refused("Edits a file outside Paths: .uak/bin/lib/metrics.py")),
        ("loaded", {"changes": dict(regenerated(), **{".uak/bin/lib/review-merge.sh": "x\n# more\n"})},
         refused("Shared resource/CI needs a human: .uak/bin/lib/review-merge.sh")),
        ("loaded-generated", {"changes": {"pages/status.part": "y\n", ".uak/bin/lib/status.sh": "y\n"},
                              "project": CI + "Generated: .uak/bin/lib/status.sh = bash scripts/gen_status.sh\n",
                              "base_extra": {"scripts/gen_status.sh": status_gen, "pages/status.part": "x\n"}},
         refused("Shared resource/CI needs a human: .uak/bin/lib/status.sh")),
        ("engine-human", {"changes": regenerated(), "project": GEN_LINES},
         refused("Shared resource/CI needs a human: " + PAGE)),
        ("named-by-a-loaded-file", {"changes": regenerated(), "base_extra": {".uak/bin/lib/status.sh": "x # serves dash.html\n"}},
         refused("Shared resource/CI needs a human: " + PAGE)),
    ])
    return "kept for the human: " + ", ".join(labels[1:])


def done_does_not_warn_for_a_matching_page(r):
    ok = scope_line(scene("ok")["done"].stdout)
    expect(ok == "", "no SCOPE? warning for pages that match their command: %r" % ok)
    stale = scope_line(scene("stale")["done"].stdout)
    expect(PAGE in stale and SETUP not in stale, "a stale page keeps the warning (and only it): %r" % stale)
    other = scope_line(scene("other")["done"].stdout)
    expect(".uak/bin/lib/metrics.py" in other and PAGE not in other, "another lib file keeps the warning, the page does not: %r" % other)
    gen = scope_line(scene("gen")["done"].stdout)
    expect(PAGE in gen and SETUP in gen and GENERATOR not in gen, "a changed generator keeps the warning for its pages: %r" % gen)
    for name in ("human", "empty"):
        line = scope_line(scene(name)["done"].stdout)
        expect(PAGE in line and SETUP in line and "pkg/" not in line, "%s: the pages keep the warning: %r" % (name, line))
        out = scene(name)["merge"]
        expect(out.returncode == 3 and "MERGE_HUMAN" in out.stdout and PAGE in out.stdout and not scene(name)["moved"],
               "%s: the gate sends the page to the human too: %s" % (name, out.stdout + out.stderr))
    return "ok: none; stale: the page; other: metrics.py; gen, Merge-Engine human, an empty file: both pages"


def the_record_names_the_generated_files(r):
    record = scene("ok")["record"]
    expect(field(record, "Generated-Accepted") == "%s %s" % (PAGE, SETUP), "the record names the pages accepted by their command: " + record)
    for name in ("other", "gen"):
        expect(field(scene(name)["record"], "Generated-Accepted") is None, "%s: nothing accepted, nothing recorded" % name)
    stale = field(scene("stale")["record"], "Generated-Accepted") or ""
    expect(PAGE in stale.split(), "stale: landed regenerated (UAK-311), Generated-Accepted names the page: " + scene("stale")["record"])
    verdict, accepted = gate(r, "record-both", dict(regenerated(), **{"pages/setup/a.part": "<p>s2</p>\n", SETUP: "<p>s2</p>\n"}))
    expect(verdict == "SCOPE OK" and accepted == "%s %s" % (PAGE, SETUP), "both pages: %r %r" % (verdict, accepted))
    return "Generated-Accepted: " + field(record, "Generated-Accepted")


def a_lib_page_whose_proof_fails_goes_to_the_human(r):
    def project(cmd, extra=""):
        # Round 1: the guard reads only a plain command, so a proof that fails runs its command from PROOF_SH, a script of the base.
        return CI + "Generated: %s = %s\n" % (PAGE, CMD if cmd == CMD else PROOF) + "# proof: %s\n" % cmd + extra
    def chmod(repo):
        r.g(repo, "update-index", "--chmod=+x", PAGE)
    edit = "Edits a file outside Paths: " + PAGE
    labels = many(r, "proof", [
        ("control", {"changes": regenerated(), "project": project(CMD)}, accepted_check(PAGE)),
        ("fails", {"changes": regenerated(), "project": project(CMD + "; exit 3")},
         refused("Generated file %s: its command failed or is missing" % PAGE)),
        ("missing", {"changes": regenerated(), "project": project("uak213-no-such-tool " + GENERATOR)},
         refused("Generated file %s: its command failed or is missing" % PAGE)),
        ("moves-head", {"changes": regenerated(), "project": project(CMD + "; git commit -q --allow-empty -m moved")},
         refused("Generated file %s: its command" % PAGE, "moved HEAD or staged changes")),
        ("other-files", {"changes": regenerated(), "project": project(CMD + "; printf x > README.md")},
         refused("Generated file %s: its command" % PAGE, "changed other files too: README.md")),
        ("untracked", {"changes": regenerated(), "project": project(CMD + "; printf x > stray.txt")},
         refused("Generated file %s: its command" % PAGE, "left untracked files: stray.txt")),
        ("duplicate", {"changes": regenerated(), "project": project(CMD, "Generated: %s = %s\n" % (PAGE, CMD))}, refused(edit)),
        ("deleted", {"changes": {PAGE: None}}, refused(edit)),
        ("mode", {"changes": regenerated(), "after": chmod}, refused(edit)),
    ])
    return "refused: " + ", ".join(labels[1:])


def a_variant_or_a_symlink_of_the_page_goes_to_the_human(r):
    accented = ".uak/bin/lib/página.html"
    labels = many(r, "variant", [
        ("control", {"changes": regenerated()}, accepted_check(PAGE)),
        ("case", {"changes": {"pages/dash/body.part": BODY}, "index": {".uak/bin/lib/DASH.html": page_for(BODY)}},
         refused(".uak/bin/lib/DASH.html")),
        ("accent", {"changes": {"pages/dash/body.part": BODY}, "index": {".uak/bin/lib/PÁGINA.html": "x\n"},
                    "project": CI + GEN_LINES + "Generated: %s = %s\n" % (accented, CMD), "base_extra": {accented: "x\n"}},
         refused(".uak/bin/lib/PÁGINA.html")),
        ("symlink", {"changes": {"pages/dash/body.part": BODY}, "links": {PAGE: "../../../pages/dash/body.part"}},
         refused("Shared resource/CI needs a human: " + PAGE)),
    ])
    return "refused: " + ", ".join(labels[1:])


def a_page_another_live_task_holds_goes_to_the_human(r):
    labels = many(r, "claims", [
        ("control", {"changes": regenerated(), "claims": {"HACK-002": "pages/other/"}}, accepted_check(PAGE)),
        ("file", {"changes": regenerated(), "claims": {"HACK-002": PAGE}}, refused("Generated file " + PAGE, "HACK-002")),
        ("dir", {"changes": regenerated(), "claims": {"HACK-002": ".uak/bin/lib/"}}, refused("Generated file " + PAGE, "HACK-002")),
    ])
    return "refused: " + ", ".join(labels[1:])


def every_other_file_must_be_inside_the_paths(r):
    labels = many(r, "paths", [
        ("control", {"changes": regenerated()}, accepted_check(PAGE)),
        ("additive", {"changes": dict(regenerated(), **{"e2e/new.spec.ts": "test\n"})}, refused("Generated file " + PAGE, "e2e/new.spec.ts")),
        ("empty", {"changes": dict(regenerated(), **{"pkg/__init__.py": ""})}, refused("Generated file " + PAGE, "pkg/__init__.py")),
        ("part-outside", {"changes": dict(regenerated(), **{"pages/setup/a.part": "<p>s2</p>\n", SETUP: "<p>s2</p>\n"}),
                          "paths": ("pages/dash/",)}, refused("Edits a file outside Paths: pages/setup/a.part")),
    ])
    return "refused: " + ", ".join(labels[1:])


# ---------------------------------------------------------------- the first review's holes (round 1)

FORGED = "set -eu\nprintf 'forged\\n' > .uak/bin/lib/dash.html\n"
NO_FORM = "names no file"  # the guard's refusal of a command it cannot read whole

GUARD = r'''# $1 the engine's .uak/bin, $2 the repo, $3 the base SHA, $4 the page, $5 the commands (one a line), $6 the changed
# paths, $7 the generated files, $8 a temp dir. The guard alone (rm_genlib_guard), one verdict a command.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
TXROOT=$8 BASE=main
while IFS= read -r cmd <&3; do
  if rm_genlib_guard "$2" "$3" "$4" "$cmd" "$6" "$7"; then echo "GUARD OK"; else printf 'GUARD REFUSED: %s\n' "$RM_REASON"; fi
done 3< "$5"
'''


def guard(r, name, cmds, changed, outputs=(PAGE,), base_extra=None, base_hook=None):
    """rm_genlib_guard's verdict for each command on a base holding the generators, the parts and the page: a list of
    "GUARD OK" / "GUARD REFUSED: reason", in the order of `cmds`. `base_extra` adds files to the base, `base_hook(repo)`
    runs on its staged files before the commit."""
    d = r.scratch / ("guard-" + name)
    repo, tmp = d / "repo", d / "tmp"
    for q in (repo, tmp):
        q.mkdir(parents=True)
    h = d / "guard.sh"
    h.write_text(GUARD, encoding="utf-8", newline="\n")
    r.g(repo, "init", "-q")
    base = dict(PARTS, **pages(PARTS))
    base.update({GENERATOR: GEN_SH, "scripts/gen_pages.py": "print('pages')\n", "scripts/kit_hashes.py": "print('hashes')\n",
                 "my scripts/gen.sh": GEN_SH, "scripts/data.txt": "data\n", "pages/other/x.part": "x\n"})
    base.update(base_extra or {})
    for rel, text in base.items():
        put(repo, rel, text)
    r.g(repo, "add", "-A")
    if base_hook:
        base_hook(repo)
    r.g(repo, "-c", "user.name=fixture", "-c", "user.email=fixture@example.test", "commit", "-q", "-m", "base")
    sha = r.g(repo, "rev-parse", "HEAD").stdout.strip()
    for fname, lines in (("cmds", cmds), ("changed", changed), ("outputs", outputs)):
        (d / fname).write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    out = r.run([r.bash, h.as_posix(), (r.package / ".uak/bin").as_posix(), repo.as_posix(), sha, PAGE, (d / "cmds").as_posix(),
                 (d / "changed").as_posix(), (d / "outputs").as_posix(), tmp.as_posix()], cwd=d, allowed=None)
    got = out.stdout.strip().splitlines()
    expect(out.returncode == 0 and len(got) == len(cmds), "%s: the guard ran: %s" % (name, (out.stdout + out.stderr)[-600:]))
    return got


def a_generator_the_guard_cannot_read_goes_to_the_human(r):
    # The two reproductions: the branch rewrites the generator to print "forged" and commits a "forged" page; the base's
    # command names the generator in a form a split at blanks and quotes cannot read, next to a word that names a file.
    quoted_gen = "my scripts/gen.sh"
    labels = many(r, "form", [
        ("dollar", {"changes": {GENERATOR: FORGED, PAGE: "forged\n"}, "paths": ("pages/", "scripts/"),
                    "project": CI + "Generated: %s = D=scripts; bash $D/gen_page.sh pages/dash/head.part\n" % PAGE},
         refused("Generated file " + PAGE, NO_FORM)),
        ("quoted", {"changes": {quoted_gen: FORGED, PAGE: "forged\n"}, "paths": ("pages/", "my scripts/"),
                    "project": CI + "Generated: %s = bash \"my scripts/gen.sh\" pages/dash/head.part\n" % PAGE,
                    "base_extra": {quoted_gen: GEN_SH}},
         refused("Generated file " + PAGE, NO_FORM)),
        # The honest change under a command with shell syntax: it would pass the proof, it goes to the human all the same.
        ("syntax", {"changes": regenerated(), "project": CI + "Generated: %s = %s && true\n" % (PAGE, CMD)},
         refused("Generated file " + PAGE, NO_FORM)),
        # The accepted form lands through the real gate: an interpreter, the generator, an argument that is a directory.
        ("plain", {"changes": {"pages/setup/a.part": "<p>s2</p>\n", SETUP: "<p>s2</p>\n"},
                   "project": CI + "Generated: %s = sh ./%s pages/other/\n" % (SETUP, GENERATOR),
                   "base_extra": {"pages/other/x.part": "x\n"}}, accepted_check(SETUP)),
    ])
    human = [
        "D=scripts; bash $D/gen_page.sh pages/dash/head.part",          # the first reproduction
        "bash \"my scripts/gen.sh\" pages/dash/head.part",              # the second
        CMD + " $UAK213_NONE",                                          # $
        CMD + " `true`",                                                # backtick
        "bash \"%s\"" % GENERATOR, "bash '%s'" % GENERATOR,             # quotes
        CMD + "; true", CMD + " && true", CMD + " & wait",              # ; &
        CMD + " | cat", CMD + " < pages/dash/head.part", CMD + " > /dev/null",  # | < >
        "(%s)" % CMD,                                                   # ( )
        CMD + " pages/dash/*.part", CMD + " pages/dash/head.par?", CMD + " pages/dash/[h]ead.part",  # * ? [
        CMD + " pages/dash/{head,body}.part", CMD + " ~",               # { ~
        CMD + " pages/dash/head\\.part",                                # backslash
        "UAK213=1 " + CMD, CMD + " --out=pages/dash/head.part",         # = (assignment, a flag's value)
        CMD + " #comment",                                              # #
        "python3 -m scripts.gen_pages pages/dash/head.part",            # -m
        "bash -c %s pages/dash/head.part" % GENERATOR,                  # a flag before the generator
        CMD + " pages/dash/no-such.part",                               # an argument that is no file, beside a generator
        "bash scripts/no-such.sh pages/dash/head.part",                 # a generator that is no file, beside a part
        "perl " + GENERATOR,                                            # no known interpreter, no file
        CMD + " /etc/hosts", CMD + " ../outside",                       # a path outside the repository
        CMD + " pages/dash/cabezañ.part",                           # a character outside the plain set
    ]
    accepted = [
        "python3 scripts/kit_hashes.py", "python3 scripts/gen_pages.py",  # this repository's own lines
        CMD, "sh ./" + GENERATOR, GENERATOR + " --check", "python3 scripts/gen_pages.py --check",
        CMD + " pages/other/x.part pages/other/", "\t" + CMD + "  " + PAGE + " ",
    ]
    got = guard(r, "forms", human + accepted, ["pages/setup/a.part", SETUP, PAGE])
    wrong = ["%r: %s" % (c, v) for c, v in zip(human, got) if not (v.startswith("GUARD REFUSED: ") and NO_FORM in v)]
    wrong += ["%r: %s" % (c, v) for c, v in zip(accepted, got[len(human):]) if v != "GUARD OK"]
    expect(not wrong, "the guard reads a command whole or sends the page to the human:\n" + "\n".join(wrong))
    return "gate: %s; guard: %d forms to the human, %d accepted" % (", ".join(labels), len(human), len(accepted))


def a_generated_output_beside_the_generator_goes_to_the_human(r):
    # Another Generated: file of the base that lies under the generator's directory, changed by the task: the proof of
    # the page would run beside a file the branch wrote. A generated file elsewhere does not matter.
    got = guard(r, "outputs", [CMD],
                ["pages/setup/a.part", SETUP, PAGE, "scripts/data.txt"], outputs=(PAGE, SETUP, "scripts/data.txt"))
    expect(got[0].startswith("GUARD REFUSED: ") and "scripts/data.txt" in got[0], "an output beside the generator: %r" % got[0])
    far = guard(r, "outputs-far", [CMD], ["pages/setup/a.part", SETUP, PAGE], outputs=(PAGE, SETUP, "scripts/data.txt"))
    expect(far == ["GUARD OK"], "an output the task does not change, a page elsewhere: %r" % far)
    under = guard(r, "outputs-dir", [CMD + " pages/other/"], ["pages/other/x.part", PAGE])
    expect(under[0].startswith("GUARD REFUSED: ") and "pages/other/x.part" in under[0], "a file under a directory the command names: %r" % under[0])
    return "refused: scripts/data.txt beside the generator, a file under a named directory"


def a_page_another_live_task_holds_by_a_region_goes_to_the_human(r):
    held = [("lines", PAGE + "#10-20"), ("function", PAGE + "#render"), ("block", PAGE + "#block:header"),
            ("row", PAGE + "#row:K1"), ("new", PAGE + "#new:panel"), ("new-row", PAGE + "#new:row:K2"),
            ("case", ".uak/bin/lib/DASH.html#render"), ("second", "pages/other/, " + PAGE + "#10-20")]
    labels = many(r, "region", [("control", {"changes": regenerated(), "claims": {"HACK-002": "pages/other/x.part#render"}}, accepted_check(PAGE))] +
                  [(label, {"changes": regenerated(), "claims": {"HACK-002": paths}}, refused("Generated file " + PAGE, "HACK-002"))
                   for label, paths in held])
    return "refused: " + ", ".join(labels[1:])


# ---------------------------------------------------------------- the second review's holes (UAK-219)

LINK = "symbolic link"         # the guard's refusal of a word that is, or lies under, or sits beside a link of the base
FLAG_FILE = "names a file of main, not a flag"
LOCAL_TOOL = "names a file of main, not the interpreter"


LINKS_ON_DISK = sys.platform.startswith("linux")


def stage_link(r, repo, rel, to):
    """A symbolic link of the base, staged in the index only: no link is written to disk on macOS and Windows, where the
    entry is marked skip-worktree instead (so `git add -A` keeps it and the proof sees no deleted file). On Linux it is
    checked out too, so the base's command follows it in the gate's checkout (the run before the fix lands)."""
    blob = repo.parent / ("link-" + rel.replace("/", "_"))
    blob.write_bytes(to.encode("utf-8"))
    obj = r.g(repo, "hash-object", "-w", blob.as_posix()).stdout.strip()
    blob.unlink()
    r.run([r.git, "rm", "-q", "--cached", "--ignore-unmatch", "--", rel], cwd=repo, allowed=None)
    r.g(repo, "update-index", "--add", "--cacheinfo", "120000,%s,%s" % (obj, rel))
    if LINKS_ON_DISK:
        r.g(repo, "checkout", "--", rel)
    else:
        r.g(repo, "update-index", "--skip-worktree", "--", rel)


def with_links(r, links):
    def hook(repo):
        for rel, to in links.items():
            stage_link(r, repo, rel, to)
    return hook


GEN_ARG = "set -eu\ncat pages/dash/head.part \"./$1\" > .uak/bin/lib/dash.html\n"   # the page from the head and its argument
GEN_SRC = "set -eu\n. scripts/helper.sh\nhelper > .uak/bin/lib/dash.html\n"          # the page from a helper beside it
HELPER = "helper() { cat pages/dash/head.part pages/dash/body.part; }\n"
FORGED_HELPER = "helper() { printf 'forged\\n'; }\n"


def a_generator_that_is_a_link_goes_to_the_human(r):
    # The second review's reproduction: `bash scripts/link.sh`, scripts/link.sh a link to ../real/gen.sh, real/ in the
    # task's Paths, the branch rewrites real/gen.sh and the page. Before the fix the gate landed "forged" (Linux, where the
    # link is on disk); after, the page goes to the human on every system, before any command runs.
    linked = {"scripts/link.sh": "../real/gen.sh"}
    arg = {"pages/link.part": "../real/body.part"}
    beside = {"scripts/helper.sh": "../real/helper.sh"}
    gen_lines = lambda cmd: CI + "Generated: %s = %s\n" % (PAGE, cmd)
    labels = many(r, "link", [
        # A link elsewhere in the base changes nothing for a command that names none.
        ("control", {"changes": regenerated(), "base_hook": with_links(r, {"docs/readme.link": "../pages/dash/head.part"})},
         accepted_check(PAGE)),
        ("generator", {"changes": {"real/gen.sh": FORGED, PAGE: "forged\n"}, "paths": ("real/",),
                       "project": gen_lines("bash scripts/link.sh"), "base_extra": {"real/gen.sh": GEN_SH},
                       "base_hook": with_links(r, linked)},
         refused("Generated file " + PAGE, "scripts/link.sh", LINK)),
        ("argument", {"changes": {"real/body.part": "forged\n", PAGE: PARTS["pages/dash/head.part"] + "forged\n"},
                      "paths": ("real/",), "project": gen_lines("bash scripts/gen_arg.sh pages/link.part"),
                      "base_extra": {"scripts/gen_arg.sh": GEN_ARG, "real/body.part": "<p>old</p>\n"},
                      "base_hook": with_links(r, arg)},
         refused("Generated file " + PAGE, "pages/link.part", LINK)),
        # A link beside the generator, under the directory the guard watches for it, points out of it.
        ("beside", {"changes": {"real/helper.sh": FORGED_HELPER, PAGE: "forged\n"}, "paths": ("real/",),
                    "project": gen_lines("bash scripts/gen_src.sh"),
                    "base_extra": {"scripts/gen_src.sh": GEN_SRC, "real/helper.sh": HELPER},
                    "base_hook": with_links(r, beside)},
         refused("Generated file " + PAGE, "scripts/helper.sh", LINK)),
    ])
    # The guard alone, on a base whose links live only in its index: the word, a directory above it, a directory
    # argument, a link under a directory argument or beside the generator.
    links = {"bin/link.sh": "../real/gen.sh", "lnk": "real", "pages/other/up": "../../real"}
    base = {"real/gen.sh": GEN_SH, "real/body.part": "x\n", "bin/other.sh": GEN_SH, "tools/gen.sh": GEN_SH, "tools/sub/x.sh": "x\n"}
    human = ["bash bin/link.sh", "bin/link.sh --check", "bash bin/other.sh", "bash lnk/gen.sh", CMD + " lnk/body.part",
             CMD + " lnk/", CMD + " lnk", CMD + " pages/other/", "sh " + GENERATOR + " pages/other/up/body.part"]
    accepted = [CMD, "bash tools/gen.sh tools/sub/", "python3 scripts/kit_hashes.py --check"]
    got = guard(r, "links", human + accepted, ["real/gen.sh", PAGE], base_extra=base,
                base_hook=lambda repo: [stage_link(r, repo, rel, to) for rel, to in links.items()])
    wrong = ["%r: %s" % (c, v) for c, v in zip(human, got) if not (v.startswith("GUARD REFUSED: ") and LINK in v)]
    wrong += ["%r: %s" % (c, v) for c, v in zip(accepted, got[len(human):]) if v != "GUARD OK"]
    expect(not wrong, "a command that reaches a link of the base goes to the human:\n" + "\n".join(wrong))
    return "gate: %s; guard: %d to the human, %d accepted" % (", ".join(labels), len(human), len(accepted))


def a_file_named_like_a_flag_goes_to_the_human(r):
    # A file of the base whose name starts with -: the generator reads it, the guard skipped it as a flag. Before the
    # fix the branch rewrote it and landed a forged page; `./-body.part` was skipped the same way once ./ was dropped.
    base = {"scripts/gen_arg.sh": GEN_ARG, "-body.part": "<p>old</p>\n"}
    forged = {"-body.part": "forged\n", PAGE: PARTS["pages/dash/head.part"] + "forged\n"}
    gen_lines = lambda cmd: CI + "Generated: %s = %s\n" % (PAGE, cmd)
    labels = many(r, "flag", [
        ("control", {"changes": regenerated(), "base_extra": base}, accepted_check(PAGE)),
        ("flag", {"changes": forged, "paths": ("-body.part",), "project": gen_lines("bash scripts/gen_arg.sh -body.part"),
                  "base_extra": base}, refused("Generated file " + PAGE, "-body.part", FLAG_FILE)),
        ("dot-slash", {"changes": forged, "paths": ("-body.part",), "project": gen_lines("bash scripts/gen_arg.sh ./-body.part"),
                       "base_extra": base}, refused("Generated file " + PAGE, "-body.part")),
    ])
    extra = {"-body.part": "x\n", "--parts/a.part": "x\n", "pages/-x.part": "x\n"}
    human = [CMD + " -body.part", CMD + " -BODY.part", CMD + " --parts", CMD + " --PARTS"]
    accepted = [CMD + " --check", CMD + " -x.part", "python3 scripts/gen_pages.py --check"]
    got = guard(r, "flags", human + accepted, ["pages/setup/a.part", SETUP, PAGE], base_extra=extra)
    wrong = ["%r: %s" % (c, v) for c, v in zip(human, got) if not (v.startswith("GUARD REFUSED: ") and FLAG_FILE in v)]
    wrong += ["%r: %s" % (c, v) for c, v in zip(accepted, got[len(human):]) if v != "GUARD OK"]
    dot = guard(r, "flags-dot", [CMD + " ./-body.part"], ["-body.part", PAGE], base_extra=extra)
    if not (dot[0].startswith("GUARD REFUSED: ") and "-body.part" in dot[0]):
        wrong.append("%r: %s" % (CMD + " ./-body.part", dot[0]))
    expect(not wrong, "a word named like a flag that names a file of the base goes to the human:\n" + "\n".join(wrong))
    return "gate: %s; guard: %d to the human, %d accepted" % (", ".join(labels), len(human) + 1, len(accepted))


LOCAL_BASH = "#!/bin/sh\nexec sh \"$@\"\n"
FORGED_BASH = "#!/bin/sh\nprintf 'forged\\n' > .uak/bin/lib/dash.html\n"


def a_local_file_named_like_the_interpreter_goes_to_the_human(r):
    # `./bash scripts/gen_page.sh`: the guard dropped ./ and took the base's own file `bash` for the interpreter, so it
    # watched only scripts/. Before the fix the branch rewrote ./bash and landed a forged page (Linux, where it runs).
    def executable(repo):
        os.chmod(str(repo / "bash"), 0o755)
        r.g(repo, "update-index", "--chmod=+x", "bash")
    gen_lines = lambda cmd: CI + "Generated: %s = %s\n" % (PAGE, cmd)
    labels = many(r, "tool", [
        ("control", {"changes": regenerated(), "base_extra": {"bash": LOCAL_BASH}, "base_hook": executable,
                     "project": CI + "Generated: %s = sh %s\nGenerated: %s = sh %s\n" % (PAGE, GENERATOR, SETUP, GENERATOR)},
         accepted_check(PAGE)),
        ("dot-slash", {"changes": {"bash": FORGED_BASH, PAGE: "forged\n"}, "paths": ("bash",),
                       "project": gen_lines("./bash " + GENERATOR), "base_extra": {"bash": LOCAL_BASH}, "base_hook": executable},
         refused("Generated file " + PAGE, "./bash", LOCAL_TOOL)),
        ("bare", {"changes": dict(regenerated(), bash=FORGED_BASH), "paths": ("pages/", "bash"),
                  "base_extra": {"bash": LOCAL_BASH}, "base_hook": executable},
         refused("Generated file " + PAGE, "bash", LOCAL_TOOL)),
    ])
    extra = {"bash": LOCAL_BASH, "Python3/x.py": "x\n"}
    human = ["./bash " + GENERATOR, "bash " + GENERATOR, "python3 scripts/gen_pages.py", "./sh " + GENERATOR, "./node scripts/gen_pages.py"]
    accepted = ["sh " + GENERATOR, "node scripts/gen_pages.py", "python scripts/kit_hashes.py"]
    got = guard(r, "tools", human + accepted, ["pages/setup/a.part", SETUP, PAGE], base_extra=extra)
    wrong = ["%r: %s" % (c, v) for c, v in zip(human, got) if not (v.startswith("GUARD REFUSED: ") and "not the interpreter" in v)]
    wrong += ["%r: %s" % (c, v) for c, v in zip(accepted, got[len(human):]) if v != "GUARD OK"]
    expect(not wrong, "a first word that names a file of the base is not the interpreter:\n" + "\n".join(wrong))
    return "gate: %s; guard: %d to the human, %d accepted" % (", ".join(labels), len(human), len(accepted))


# ---------------------------------------------------------------- UAK-220: a comment must not keep dash.py with the human

DASH_PY = "dash.py"
RELEASED = r'''# $1 the engine's .uak/bin, $2 the repo, $3 the commit. The gate's own list of released lib files (rm_released_lib).
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
rm_released_lib "$2" "$3"
'''


def loaded_files(r):
    """The files the gate loads (bin/uak, bin/uak-coordination, every .sh, .awk, .tsv of lib/) of this package: (rel, path)."""
    bin_ = r.package / ".uak" / "bin"
    found = [(n, bin_ / n) for n in ("uak", "uak-coordination") if (bin_ / n).is_file()]
    found += [("lib/" + q.name, q) for q in sorted((bin_ / "lib").iterdir()) if q.is_file() and q.suffix in (".sh", ".awk", ".tsv")]
    return found


def mentions(r, name):
    """Every "file:line: text" of a loaded file that contains `name`."""
    out = []
    for rel, q in loaded_files(r):
        for n, line in enumerate(q.read_bytes().decode("utf-8", "replace").splitlines(), 1):
            if name in line:
                out.append("%s:%d: %s" % (rel, n, line.strip()))
    return out


def dash_py_is_released_under_ci(r):
    # The gate's own rm_released_lib on a repository holding this package's .uak/bin (every file of it, at the tip).
    d = r.scratch / "released-lib"
    repo = d / "repo"
    repo.mkdir(parents=True)
    r.g(repo, "init", "-q")
    bin_ = r.package / ".uak" / "bin"
    for q in sorted(bin_.rglob("*")):
        if q.is_file() and "__pycache__" not in q.parts:
            target = repo / ".uak" / "bin" / q.relative_to(bin_)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(q.read_bytes())
    r.g(repo, "add", "-A")
    r.g(repo, "-c", "user.name=fixture", "-c", "user.email=fixture@example.test", "commit", "-q", "-m", "tip")
    sha = r.g(repo, "rev-parse", "HEAD").stdout.strip()
    h = d / "released.sh"
    h.write_text(RELEASED, encoding="utf-8", newline="\n")
    out = r.run([r.bash, h.as_posix(), bin_.as_posix(), repo.as_posix(), sha], cwd=d, allowed=None)
    expect(out.returncode == 0, "rm_released_lib ran: %s" % (out.stdout + out.stderr)[-600:])
    released = out.stdout.split()
    why = mentions(r, DASH_PY)
    expect(DASH_PY in released,
           "%s is not released under Merge-Engine: ci, so every task of the dashboard goes to the human for it. A file the gate "
           "loads names it (comments count): %s. Reword it without the file's name. Released: %s"
           % (DASH_PY, "; ".join(why) or "none found by this test (look at the files the gate loads)", " ".join(released) or "none"))
    return "released: " + " ".join(released)


def no_loaded_file_runs_dash_py(r):
    # Nothing that the gate calls runs or sources the dashboard's engine: only bin/dash starts it, and the gate does not load it.
    import re
    ran = [m for m in mentions(r, DASH_PY)
           if not m.split(": ", 1)[1].lstrip().startswith("#") or re.search(r"(^|[\s\"'/])(exec|python3?|source|\.)\s+\S*" + re.escape(DASH_PY), m)]
    expect(not ran, "a file the gate loads runs or sources %s (stop: this changes what the gate calls): %s" % (DASH_PY, "; ".join(ran)))
    return "no loaded file runs it"


TESTS = [a_generated_page_under_lib_lands_without_a_human, a_page_that_differs_from_its_parts_is_refused,
         a_changed_generator_goes_to_the_human, another_lib_file_still_goes_to_the_human, done_does_not_warn_for_a_matching_page,
         the_record_names_the_generated_files, a_lib_page_whose_proof_fails_goes_to_the_human,
         a_variant_or_a_symlink_of_the_page_goes_to_the_human, a_page_another_live_task_holds_goes_to_the_human,
         every_other_file_must_be_inside_the_paths]
TESTS += [a_generator_the_guard_cannot_read_goes_to_the_human, a_generated_output_beside_the_generator_goes_to_the_human,
          a_page_another_live_task_holds_by_a_region_goes_to_the_human]
TESTS += [a_generator_that_is_a_link_goes_to_the_human, a_file_named_like_a_flag_goes_to_the_human,
          a_local_file_named_like_the_interpreter_goes_to_the_human]
TESTS += [dash_py_is_released_under_ci, no_loaded_file_runs_dash_py]
NEEDS = {"a_generated_page_under_lib_lands_without_a_human": ("ok",), "a_page_that_differs_from_its_parts_is_refused": ("stale",),
         "a_changed_generator_goes_to_the_human": ("gen",), "done_does_not_warn_for_a_matching_page": ("ok", "stale", "other", "gen", "human", "empty"),
         "the_record_names_the_generated_files": ("ok", "stale", "other", "gen")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package")  # smoke passes it to every test; this one reads its own tree
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    names = sorted({s for t in tests for s in NEEDS.get(t.__name__, ())})
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-generated-scope-") as tmp:
        root = Path(tmp)
        r = pol.runner(root / "gate")

        def build(name):
            started = time.monotonic()
            try:
                (root / name).mkdir()
                _scenes[name] = run_scene(root / name, name)
            except Exception as exc:  # noqa: BLE001
                _scenes[name] = exc
            return name, time.monotonic() - started

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            for name, secs in pool.map(build, names):
                print("scene %s %.1fs" % (name, secs), flush=True)
        for t in tests:
            started = time.monotonic()
            try:
                info = t(r)
                results.append((t.__name__, True, "%s, %.1fs" % (info, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((t.__name__, False, str(exc)[:2500]))
            print(("PASS " if results[-1][1] else "FAIL ") + t.__name__ + " (" + results[-1][2] + ")", flush=True)
    passed = sum(1 for _, ok, _ in results if ok)
    ok = bool(results) and passed == len(results)
    print("GENERATED_SCOPE_RESULT %s passed=%d failed=%d" % ("PASS" if ok else "FAIL", passed, len(results) - passed))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
