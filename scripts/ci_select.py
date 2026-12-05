#!/usr/bin/env python3
"""ci_select: which tests a pull request runs on Windows, and the small decisions around it (UAK-168).

    python3 scripts/ci_select.py BASE HEAD            # the files per system and the predicted seconds, for a person
    python3 scripts/ci_select.py BASE HEAD --github-output --event pull_request --labels ci-full >> "$GITHUB_OUTPUT"
    python3 scripts/ci_select.py run --kind smoke --retry --job NAME --out result.json test_a test_b
    python3 scripts/ci_select.py gate                 # reads NEEDS (toJSON(needs)) and PLANNED; fails unless discover and every planned job succeeded
    python3 scripts/ci_select.py issue --sha SHA --run-id ID --repo OWNER/REPO [--apply]
    python3 scripts/ci_select.py tested --sha SHA --repo OWNER/REPO --run-id ID [--github-env FILE]   # the merge train's run of SHA
    python3 scripts/ci_select.py browser-install --dir DIR --playwright X.Y.Z [--node-playwright X.Y.Z] [--github-env FILE]
    python3 scripts/ci_select.py readme              # the job docs: the test that reads README.md (images, links to the guides)
    python3 scripts/ci_select.py browser-check       # Chromium launches from Python's Playwright (and Node's, with UAK_TEST_NODE_PLAYWRIGHT)

Why: every push of every pull request paid the whole matrix (19 jobs, macOS 15 to 19 minutes, Windows 17 to 26, plus the
wait for a runner). Two tiers: a pull request runs the whole suite on Linux and, on Windows, the test files it adds or
edits, the tests that name a command or a library it touches (the selector of `smoke --affected`, kit/.uak/bin/lib/tests.sh,
WITHOUT its escalation to the whole suite: a shared file is listed as "runs on main") and a fixed portability set
(kit_lint.PORTABILITY_SET). A pull request runs no macOS job (2026-12-04: a macOS runner waited 61 min on average, max 104,
against 7 for Linux and 9 for Windows; GitHub runs 5 macOS jobs at once below Enterprise): its summary says so and names the
files a macOS job would have held. macOS runs in the whole matrix. Main, tags and merge-train candidates (uak-train/**) run
the whole matrix, and so do a manual run (tier full), a pull request with the label ci-full and one that changes the workflow
or the selector. The label ci-full is the one way to ask for macOS on a pull request (no label asks for macOS alone: the
wait is for a macOS runner, whatever the number of macOS jobs, and the whole matrix is what main will run anyway); main runs no test job
again for a commit whose candidate passed (tier `tested`). A push of main or a pull request that changes only documents (a regular .md under docs/ but not docs/media/ or docs/video/, or a top-level .md, that no test names; never anything under kit/) runs tier `docs`: the checks, not the matrix (UAK-273). The workflow always runs and decides here, so the one required check, `ci`, is never "Pending" behind a skipped workflow. Standard library only; Linux runs it before any setup."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "kit"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_lint as lint  # noqa: E402

FIRST_TIER_BOUND_S = 600      # a Windows job of the first tier is predicted under this; over it, two jobs (the macOS selection the report names keeps the same budget)
MAX_JOBS_PER_SYSTEM = 2
MACOS_SETUP_S = 60            # checkout, Git identity and the runner start, before the first file
FULL_LABEL = "ci-full"
TIMINGS_PREFIX = "kit/.uak/tests/timings/"
# What the summary of a first-tier run says about macOS (it plans no macOS job: matrices()).
MACOS_SKIPPED = ("macOS did not run on this pull request: the first tier has no macOS job. The whole suite runs on macOS on main after the merge "
                 "(with `uak merge`, on the merge train's candidate before main moves); a macOS failure on main opens the issue \"main is red at SHA\". "
                 "To run macOS on this pull request, add the label %s (the whole matrix)." % FULL_LABEL)
# A change to these runs the whole matrix on a pull request: the workflow decides what runs, and this is the selector.
FORCE_PREFIXES = (".github/workflows/",)
FORCE_FILES = ("scripts/ci_select.py", "kit/.uak/bin/lib/tests.sh")
RED_TITLE = "main is red at "
MATRIX_TIERS = ("full", "tested")   # the tiers whose run proves the code of main: the whole matrix ran on it (here or on its candidate)
NOT_COUNTED = ("ci", "red-main")   # jobs that are not the matrix: the gate and the issue job
# UAK-169: a failed file runs once more only when the second run fits.
RETRY_MAX_S = 300             # a file whose timing entry is over this fails the job on its first failure
SLOW_FACTOR = 3.0             # the median file is this many times slower than its entry (windows (4) at 14ccdbc0: 9 to 10 times)
SLOW_MIN_TABLE_S = 30         # table seconds measured before the speed is judged: one short file says nothing
SLOW_MIN_FILES = 5            # finished files before it is judged: one stale entry (test_done_without_github: 68 s, really 187 to 263) must not decide
JOB_LIMIT_S = (("windows", 45 * 60), ("suite", 60 * 60))   # timeout-minutes of the jobs, to tell a time limit from a hand


def tests_on_disk(kit=None):
    return sorted(p.stem for p in ((kit or KIT) / ".uak" / "tests").glob("test_*.py"))


# ---- the diff -------------------------------------------------------------------------------------------------------
class Changed(list):
    """[(status, path)] and, from the same git diff, `.modes`: {path: (old mode, new mode)} (000000 = absent). A list built by hand has none."""
    modes = None


def _parse_raw(raw):
    """`git diff --raw -z --no-renames` output -> Changed. Raises ValueError for an entry it cannot read."""
    parts = raw.decode("utf-8", "replace").split("\0")
    out = Changed()
    out.modes = {}
    i = 0
    while i < len(parts) - 1:
        head = parts[i]
        if not head:
            i += 1
            continue
        fields = head.lstrip(":").split()
        if not head.startswith(":") or len(fields) != 5 or i + 1 >= len(parts):
            raise ValueError("unreadable diff entry %r" % head[:80])
        out.append((fields[4][:1], parts[i + 1]))
        out.modes[parts[i + 1]] = (fields[0], fields[1])
        i += 2
    return out


def changed_files(repo, base, head):
    """Changed: what HEAD brings against the merge base with BASE (renames are a delete and an add), with the file modes."""
    def git(*a):
        return subprocess.run(["git", "-C", str(repo)] + list(a), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    mb = git("merge-base", base, head)
    start = mb.stdout.decode().strip() if mb.returncode == 0 and mb.stdout.strip() else base
    out = git("-c", "core.quotePath=false", "diff", "--raw", "--no-renames", "-z", start, head)
    if out.returncode != 0:
        raise SystemExit("ci_select: git diff %s %s failed: %s" % (start, head, out.stderr.decode(errors="replace").strip()))
    try:
        return _parse_raw(out.stdout)
    except ValueError as exc:
        raise SystemExit("ci_select: git diff %s %s: %s" % (start, head, exc))


def forced_by(changed):
    for _, path in changed:
        if path.startswith(FORCE_PREFIXES) or path in FORCE_FILES:
            return path
    return ""


# UAK-273: a change of documents only runs the checks, not the matrix. The rule is a short allow-list; anything outside it keeps the
# tier it had, and a doubt is the full tier. A document is a REGULAR file (git mode 100644 on both sides of the change: no symlink,
# no executable, no gitlink, no change of mode) whose name ends in `.md` as written (`.MD`, `.markdown`, `.txt`, images, JSON, HTML
# and scripts are not), under docs/ but not under docs/media/ (the README shows those images: test_readme.py reads their paths out
# of README.md, no test names the files) or docs/video/ (test_tutorial_video.py reads the folder), or a top-level `.md`; and no test
# names it (the selector of smoke --affected answers `-`). Nothing under kit/ is one. A NEW top-level .md that no test names is a
# document on purpose: nothing reads a file nobody names, and the docs job runs the linter and test_readme.py on it.
DOC_PATHS = ("docs/",)
DOC_NOT_PATHS = ("docs/media/", "docs/video/")
DOC_STATUSES = ("A", "M", "D")     # a type change (a link in place of a file), or anything else, is not a document edit
REGULAR = "100644"
ABSENT = "000000"
_MODES_OF = {"A": (ABSENT, REGULAR), "M": (REGULAR, REGULAR), "D": (REGULAR, ABSENT)}


def _document_path(path):
    if not path or any(c in path for c in "\\\t\r\n\0") or path.startswith("/") or ".." in path.split("/"):
        return False
    if not path.endswith(".md") or path.endswith("/"):
        return False
    if "/" not in path:
        return len(path) > 3 and not path.startswith(".")
    return path.startswith(DOC_PATHS) and not path.startswith(DOC_NOT_PATHS)


def docs_only(changed, kit=None, modes=None):
    """True only when `changed` ([(status, path)]) is not empty, every file is a document (see above; `modes` is {path: (old, new)}
    from the same git diff, and a missing or unreadable mode is not a document) and no test file names it. A deleted document counts as
    a changed one. Any doubt, or a selector that fails, is False."""
    if not changed or not isinstance(modes, dict):
        return False
    paths = []
    for item in changed:
        try:
            status, path = item
        except (TypeError, ValueError):
            return False
        if status not in DOC_STATUSES or not _document_path(path) or tuple(modes.get(path) or ()) != _MODES_OF[status]:
            return False
        paths.append(path)
    kit = kit or KIT
    try:
        if not tests_on_disk(kit):
            return False   # nothing to ask: not a kit that can say a file is read by no test
        answers = _affected(sorted(set(paths)), kit)
    except (SystemExit, Exception):  # noqa: BLE001
        return False
    if set(answers) != set(paths):
        return False
    return all(rows and all(t == "-" for t, _ in rows) for rows in answers.values())


def pushed_files(repo, before, after):
    """[(status, path)] of a push, `before..after` of the event. Raises ValueError for a before the run cannot trust: empty, all
    zeros, not in the fetched history, or not an ancestor of the new tip (a force push), and for any failure of the diff."""
    before, after = (before or "").strip(), (after or "").strip()
    if not before or set(before) == {"0"} or not after:
        raise ValueError("no usable before (%r)" % before)

    def git(*a):
        return subprocess.run(["git", "-C", str(repo)] + list(a), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if git("cat-file", "-e", before + "^{commit}").returncode != 0:
        raise ValueError("before %s is not in the fetched history" % before)
    if git("merge-base", "--is-ancestor", before, after).returncode != 0:
        raise ValueError("before %s is not an ancestor of %s (a force push)" % (before, after))
    out = git("-c", "core.quotePath=false", "diff", "--raw", "--no-renames", "-z", before, after)
    if out.returncode != 0:
        raise ValueError("git diff failed: %s" % out.stderr.decode(errors="replace").strip()[-200:])
    return _parse_raw(out.stdout)


def decide(event, labels, dispatch_tier, changed, ref="", tested="", kit=None, modes=None):
    """('full'|'first'|'tested'|'docs', why). Push and tags: the second tier. A pull request: the first, unless the label or the files
    say otherwise. A push of main to a commit a merge train's candidate already passed (`tested`, that run's URL): nothing runs again.
    A push of main, or a pull request, that changes only documents (docs_only): the tier `docs`, the checks and no matrix."""
    if event == "push" and ref == "refs/heads/main" and tested:
        return "tested", "this commit was tested by %s: the whole matrix passed there (a merge train's candidate, uak merge)" % tested
    if event == "push" and ref == "refs/heads/main" and not forced_by(changed) and docs_only(changed, kit, modes if modes is not None else getattr(changed, "modes", None)):
        return "docs", _docs_why(changed)
    if event == "push":
        return "full", "a push to %s runs the whole matrix" % (ref or "main or a tag")
    if event == "workflow_dispatch":
        if dispatch_tier == "first":
            return "first", "a manual run asked for the first tier"
        return "full", "a manual run of the branch runs the whole matrix"
    if FULL_LABEL in labels:
        return "full", "the label %s asks for the whole matrix" % FULL_LABEL
    path = forced_by(changed)
    if path:
        return "full", "the change touches %s (the workflow or the selector itself)" % path
    if docs_only(changed, kit, modes if modes is not None else getattr(changed, "modes", None)):
        return "docs", _docs_why(changed)
    return "first", "a pull request runs the first tier"


def _docs_why(changed):
    return ("only documents changed (%d file%s: regular .md under docs/ but not docs/media/ or docs/video/, or a top-level .md, that no test names): the checks run, not the matrix"
            % (len(changed), "" if len(changed) == 1 else "s"))


# ---- the selection --------------------------------------------------------------------------------------------------
# A selector that fails for a file is a failure of the job, not "no test names it" (that one is an answer: a `-` line).
_BASH = r'''
set -u
. "$KIT/.uak/bin/lib/tests.sh"
while IFS= read -r f; do
  [ -n "$f" ] || continue
  printf '%s\n' "$f" > "$TMP/one"
  printf '@@\t%s\n' "$f"
  tf_affected_select "$KIT" "$TMP/one" "$TMP/tests" 2>"$TMP/err"; rc=$?
  if [ "$rc" -ne 0 ]; then
    printf '@!\t%s\t%s\t%s\n' "$f" "$rc" "$(tail -c 300 "$TMP/err" | tr '\n\r\t' '   ')"
  fi
done < "$TMP/changed"
'''


def _kit_relative(path):
    return path[4:] if path.startswith("kit/") else "../" + path


def _bash():
    """Git's bash on Windows (the first `bash` on PATH there can be WSL's), the PATH's elsewhere."""
    if os.name == "nt":
        for root in (os.environ.get("ProgramFiles", "C:/Program Files"), os.environ.get("ProgramW6432", "")):
            cand = Path(root) / "Git" / "bin" / "bash.exe"
            if root and cand.is_file():
                return str(cand)
    return "bash"


def _affected(paths, kit):
    """Run smoke --affected's selector once per changed file, so an escalation to ALL of one file loses nothing of the others.
    Returns {path: [("ALL"|test.py|"-", why)]}."""
    if not paths:
        return {}
    with tempfile.TemporaryDirectory(prefix="uak-ci-select-") as tmp:
        tmp = Path(tmp)
        # LF only: a CRLF list (Python's text mode on Windows) leaves a \r on every name for bash
        with open(str(tmp / "changed"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("".join(_kit_relative(p) + "\n" for p in paths))
        with open(str(tmp / "tests"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("".join(t + ".py\n" for t in tests_on_disk(kit)))
        r = subprocess.run([_bash(), "-c", _BASH], env=dict(os.environ, KIT=Path(kit).as_posix(), TMP=tmp.as_posix()), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    broke = [l.replace("\r", "").split("\t", 3) for l in r.stdout.splitlines() if l.startswith("@!\t")]
    if broke:
        raise SystemExit("ci_select: the selector of smoke --affected failed for %s (exit %s): %s" % (broke[0][1], broke[0][2], (broke[0][3] if len(broke[0]) > 3 else "").strip() or "no message"))
    if r.stdout.count("@@\t") != len(paths):
        raise SystemExit("ci_select: the selector of smoke --affected answered for %d of %d files (rc %d): %s"
                         % (r.stdout.count("@@\t"), len(paths), r.returncode, r.stderr.strip()[-300:]))
    got, cur = {}, None
    by_rel = {_kit_relative(p): p for p in paths}
    for line in r.stdout.replace("\r", "").splitlines():
        if line.startswith("@@\t"):
            cur = by_rel.get(line[3:])
            got.setdefault(cur, [])
        elif cur is not None and "\t" in line:
            t, why = line.split("\t", 1)
            got[cur].append((t, why))
    return got


def select(changed, kit=None):
    """{"macos": {test: [reasons]}, "windows": {test: [reasons]}, "withheld": [(file, why)], "new": [tests], "forced": path}.
    Never the whole suite: the files smoke --affected would answer ALL for are listed in "withheld" and run on main. "windows"
    is what the first tier runs on Windows; "macos" is only what the report names (the first tier plans no macOS job)."""
    kit = kit or KIT
    on_disk = set(tests_on_disk(kit))
    sel = {"macos": {}, "windows": {}, "withheld": [], "new": [], "forced": forced_by(changed)}

    def add(systems, test, why):
        for s in systems:
            sel[s].setdefault(test, [])
            if why not in sel[s][test]:
                sel[s][test].append(why)
    both = ("macos", "windows")
    to_ask = []
    for status, path in sorted(changed):
        name = path.rsplit("/", 1)[-1]
        if path.startswith("kit/.uak/tests/") and name.startswith("test_") and name.endswith(".py") and path.count("/") == 3:
            if status != "D":
                stem = name[:-3]
                if status == "A":
                    sel["new"].append(stem)
                    add(both, stem, "new test file: runs on the three systems so its seconds can be measured")
                else:
                    add(both, stem, "changed test file")
            to_ask.append(path)
        elif path.startswith(TIMINGS_PREFIX) and name.endswith(".txt") and path.count("/") == 4:
            # A timing file (UAK-187): not a test and not a reason to run everything; the test it times runs, so its seconds can be measured again.
            stem = name[:-4]
            if status != "D" and stem in on_disk:
                add(both, stem, "changed timing file: its seconds are measured again")
        elif path.startswith("tests/") and path.endswith(".py"):
            add(("windows",), "mcp_tools", "changed tests/ (the MCP tools)")
        elif status != "D":
            to_ask.append(path)
        else:
            to_ask.append(path)
    answers = _affected(to_ask, kit)
    for path, rows in answers.items():
        for t, why in rows:
            if t == "ALL":
                sel["withheld"].append((path, why))
            elif t == "-":
                continue
            elif t.endswith(".py") and t[:-3] in on_disk:
                add(both, t[:-3], why)
    for t, why in lint.PORTABILITY_SET.items():
        add(both, t, "portability: " + why)
    # The first tier has a budget: what the change adds or edits and the portability set always run; the tests chosen
    # because they name a file the change touches are added cheapest first while every job stays under the bound, and the
    # rest (a 900 s test that names README.md) runs on main. Without it a doc change selected 37 minutes of Windows.
    sel["budget"] = {}
    for system, seconds, setup in (("macos", lint.ci_seconds, MACOS_SETUP_S), ("windows", lint.ci_windows_seconds, lint.WINDOWS_SETUP_S)):
        mandatory = [t for t, why in sel[system].items() if any(x.startswith(("changed test file", "new test file", "changed timing file", "changed tests/", "portability")) for x in why)]
        optional = sorted((t for t in sel[system] if t not in mandatory), key=lambda t: (seconds(t), t))
        keep = list(mandatory)
        sel["budget"][system] = []
        for t in optional:
            shards, _ = _split_jobs(keep + [t], seconds, setup)
            if max(x["seconds"] for x in shards) < FIRST_TIER_BOUND_S:   # "under": a job predicted at exactly the bound is over it
                keep.append(t)
            else:
                sel["budget"][system].append(t)
                del sel[system][t]
    for system in both:
        for t in sel[system]:
            sel[system][t] = [x.replace(" ../", " ") for x in sel[system][t]]
    return sel


def _split_jobs(names, seconds, setup):
    """(list of shards [{seconds, tests}], total seconds): one job, two when the total is predicted over the bound."""
    total = setup + sum(seconds(t) for t in names)
    k = 1 if total < FIRST_TIER_BOUND_S else MAX_JOBS_PER_SYSTEM   # "under the bound", as the selection loop in select() reads it
    shards = lint._split(names, k, seconds)
    return [{"n": s["n"], "tests": s["tests"], "seconds": setup + sum(seconds(t) for t in s["tests"].split())} for s in shards], total


def predict(sel):
    mac_names = sorted(sel["macos"])
    win_names = sorted(sel["windows"])
    out = {}
    out["macos"] = dict(zip(("shards", "seconds"), _split_jobs(mac_names, lint.ci_seconds, MACOS_SETUP_S)))
    out["windows"] = dict(zip(("shards", "seconds"), _split_jobs(win_names, lint.ci_windows_seconds, lint.WINDOWS_SETUP_S)))
    return out


def matrices(tier, sel, full_shards=None, full_windows=None):
    """The job matrices the workflow runs: {"shards": [{os, n, tests, checks}], "wshards": [{n, tests}]}."""
    if tier in ("tested", "docs"):   # tested: the whole matrix passed on its candidate branch. docs: the checks job runs, no suite and no Windows job
        return {"shards": [], "wshards": []}
    linux = full_shards or lint.ci_shards(6)
    shards = [dict(s, os="ubuntu-latest", checks=s["n"] == 1) for s in linux]
    if tier == "full":
        shards += [dict(s, os="macos-latest", checks=s["n"] == 1) for s in linux]
        wshards = full_windows or lint.ci_windows_shards(lint.windows_shard_count())
        return {"shards": shards, "wshards": [{"n": s["n"], "tests": s["tests"]} for s in wshards]}
    # The first tier plans no macOS job: a macOS runner waited 61 min on average (max 104) against 7 for Linux and 9 for
    # Windows, GitHub runs 5 macOS jobs at once below Enterprise, and every pull request waited about an hour for shards of a
    # few minutes. macOS runs the whole suite in the whole matrix: a merge train's candidate, main after the merge, a tag, the
    # label ci-full, a manual run, a change to the workflow or the selector. sel["macos"] is only what the report names.
    pred = predict(sel)
    return {"shards": shards, "wshards": [{"n": s["n"], "tests": s["tests"]} for s in pred["windows"]["shards"]]}


def job_count(m):
    """The jobs that run tests: discover, the suite shards, the Windows shards (the gate `ci` and `red-main` are not counted)."""
    return 1 + len(m["shards"]) + len(m["wshards"])


# ---- reports ---------------------------------------------------------------------------------------------------------
def report(tier, why, changed, sel, m, markdown=False):
    pred = predict(sel)
    suite = tests_on_disk()
    h = "### " if markdown else ""
    lines = ["%stier: %s (%s)" % (h, tier, why), "changed files: %d" % len(changed)]
    if tier == "full":
        lines.append("the whole matrix runs (%d jobs): nothing is left for main" % job_count(m))
        return "\n".join(lines) + "\n"
    if tier == "docs":
        lines.append("only documents changed: the job `docs` runs scripts/kit_lint.py, scripts/kit_hashes.py --check, scripts/gen_harness.py --check and the README's test; no suite, no macOS, no Windows job")
        return "\n".join(lines) + "\n"
    if tier == "tested":
        lines.append("no test job runs: the same commit already passed the whole matrix on its candidate branch")
        return "\n".join(lines) + "\n"
    p = pred["windows"]
    names = sorted(sel["windows"], key=lambda t: -lint.ci_windows_seconds(t))
    lines.append("")
    lines.append("%sWindows: %d test files, predicted %d s (%s)" % (h, len(names), p["seconds"],
                 ", ".join("job %d: %d s" % (s["n"], s["seconds"]) for s in p["shards"])))
    for t in names:
        lines.append("  %s%s  %d s  (%s)" % ("- " if markdown else "", t, lint.ci_windows_seconds(t), "; ".join(sel["windows"][t])))
    lines.append("")
    lines.append("%smacOS: not run on this pull request" % h)
    lines.append(MACOS_SKIPPED)
    mac = sorted(sel["macos"])
    lines.append("a macOS job of this tier would have held these %d test files; they run on macOS on main with the rest: %s" % (len(mac), " ".join(mac)))
    lines.append("")
    lines.append("%sruns on main: macOS all %d test files, Windows %d of %d test files are not in this run" % (
        h, len(suite), len([t for t in suite if t not in sel["windows"]]), len(suite)))
    if sel["budget"].get("windows"):
        lines.append("over the first tier's budget on Windows, they run on main: %s" % " ".join(sel["budget"]["windows"]))
    if sel["withheld"]:
        lines.append("the selector would run the whole suite for these; here it does not, they run on main:")
        for f, why in sel["withheld"]:
            lines.append("  %s%s: %s" % ("- " if markdown else "", f, why))
    lines.append("ask for the whole matrix: the label %s, or a manual run of the branch" % FULL_LABEL)
    return "\n".join(lines) + "\n"


def github_output(tier, why, m):
    planned = ["discover"] + (["docs"] if tier == "docs" else []) + (["suite"] if m["shards"] else []) + (["windows"] if m["wshards"] else [])
    return "tier=%s\nreason=%s\nplanned=%s\nshards=%s\nwshards=%s\n" % (tier, why.replace("\n", " "), ",".join(planned),
                                                                       json.dumps(m["shards"], separators=(",", ":")), json.dumps(m["wshards"], separators=(",", ":")))


# ---- running files, with one retry on macOS and Windows -------------------------------------------------------------
def _say(line):
    print(line, flush=True)


def _stamp(secs):
    return "%d s" % secs


def _this_system():
    s = os.environ.get("RUNNER_OS") or {"darwin": "macOS", "win32": "Windows"}.get(sys.platform, "Linux")
    return s if s in ("Linux", "macOS", "Windows") else "Linux"


def write_result(path, job, res, running=""):
    """The result JSON, written before each file and at the end: a job cancelled by its time limit leaves it, so the artifact
    says which file the job was in (windows (1) at e4f2f83d was cancelled with no log left and nothing to say where)."""
    if not path:
        return
    done = [f for f in res["ran"] if f in res["counts"]]
    body = {"job": job, "conclusion": "running" if running else res.get("conclusion", "passed"), "running": running, "done": done,
            "failed": res["failed"], "flaky": res["flaky"], "counts": res["counts"], "not_rerun": res["not_rerun"],
            "slow": res["slow"], "stopped": res["stopped"], "browser": res.get("browser", {}), "no_browser": res.get("no_browser", {}),
            "browser_read": bool(res.get("browser_read")), "system": _this_system()}
    tmp = str(path) + ".part"
    Path(tmp).write_text(json.dumps(body), encoding="utf-8")
    os.replace(tmp, str(path))


def _time_left(runner, bound, start, clock):
    """Every run of a file, the first or the second, gets what is left of the job's bound."""
    if hasattr(runner, "timed_out"):
        runner.timed_out = False
    if bound is not None and hasattr(runner, "timeout"):
        runner.timeout = max(bound - (clock() - start), 1)


# ---- the browser (UAK-195) ----------------------------------------------------------------------------------------------
# On 2026-11-24 and 25 four reviews found defects only a browser shows while every Playwright case passed in CI without
# running (no browser: the case returned early and printed PASS). The convention a test file follows, read here:
#   PASS <case> (browser, <detail>)          the case ran in a real Chromium
#   SKIP <case> (no browser)                 the case needs a browser and found none: never a pass
#   <FILE>_RESULT PASS failed=<n> skipped=<k>   the result line counts the skips
# A job that has a browser declares it (UAK_CI_BROWSER=1, set by the workflow on the Linux suite jobs): there Chromium must
# launch before any file runs, and a skip for lack of a browser fails its file. Elsewhere a skip stays a skip. A file that
# prints a SKIP its result line does not count fails everywhere. On Linux the runner also counts the Chromium processes
# started under each file (/proc), whatever the file prints: the evidence for files not yet converted.
BROWSER_ENV = "UAK_CI_BROWSER"
NODE_PLAYWRIGHT_ENV = "UAK_TEST_NODE_PLAYWRIGHT"
BROWSER_CHECKED_ENV = "UAK_CI_BROWSER_CHECKED"   # set by a run that checked the browser, for the runs its files start
_SKIP_RE = re.compile(r"^SKIP (\S+) \(no browser\)\s*$")
_BROWSER_PASS_RE = re.compile(r"^PASS (\S+) \(browser\b")
_RESULT_RE = re.compile(r"^[A-Z][A-Z0-9_]*_RESULT (?:PASS|FAIL|SKIP)\b(.*)$")
_SKIPPED_RE = re.compile(r"\bskipped=(\d+)\b")


def browser_declared(env):
    """True when the job says it has a browser: UAK_CI_BROWSER set to anything but empty or 0."""
    return (env.get(BROWSER_ENV) or "0").strip() not in ("", "0")


def read_browser_lines(lines):
    """What a file's output says about browser cases: {ran, skipped, result_skipped, problems, converted}. A case that
    printed SKIP (no browser) is a skip even if a PASS of the same name follows; `problems` = the result line does not count
    the skips it printed."""
    ran, skipped, result_skipped = [], [], None
    for raw in lines:
        line = raw.rstrip("\r\n")
        m = _SKIP_RE.match(line)
        if m:
            if m.group(1) not in skipped:
                skipped.append(m.group(1))
            continue
        m = _BROWSER_PASS_RE.match(line)
        if m:
            if m.group(1) not in ran:
                ran.append(m.group(1))
            continue
        m = _RESULT_RE.match(line)
        if m:
            k = _SKIPPED_RE.search(m.group(1))
            result_skipped = int(k.group(1)) if k else (result_skipped if result_skipped is not None else -1)
    ran = [c for c in ran if c not in skipped]
    problems = []
    if skipped and (result_skipped is None or result_skipped < 0):
        problems.append("printed %d SKIP (no browser) line(s) (%s) and its result line has no skipped= count" % (len(skipped), " ".join(skipped)))
    elif skipped and result_skipped < len(skipped):
        problems.append("printed %d SKIP (no browser) lines (%s) and its result line counts skipped=%d" % (len(skipped), " ".join(skipped), result_skipped))
    converted = result_skipped is not None and result_skipped >= 0
    return {"ran": ran, "skipped": skipped, "result_skipped": None if result_skipped is None or result_skipped < 0 else result_skipped,
            "problems": problems, "converted": converted}


def browser_verdict(name, seen, declared):
    """'' when the file's browser lines are fine, else why the file fails."""
    if seen["problems"]:
        return "%s %s: a skip must be counted" % (name, seen["problems"][0])
    if declared and seen["skipped"]:
        return ("%s: %s skipped for lack of a browser on a job that declares one (%s=1): the case must run here"
                % (name, " ".join(seen["skipped"]), BROWSER_ENV))
    return ""


_PY_PROBE = r"""
import sys, time
t = time.monotonic()
try:
    from playwright.sync_api import sync_playwright
except Exception as e:
    print("NO_PLAYWRIGHT %s: %s" % (type(e).__name__, str(e).splitlines()[0] if str(e) else ""))
    sys.exit(3)
try:
    import importlib.metadata as md
    version = md.version("playwright")
except Exception:
    version = "?"
try:
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        v = b.version
        page = b.new_page()
        page.set_content("<p id=x>ok</p>")
        said = page.text_content("#x")
        b.close()
except Exception as e:
    lines = [l for l in str(e).splitlines() if l.strip()]
    print("NO_CHROMIUM Playwright %s: %s" % (version, (lines[0] if lines else type(e).__name__)[:300]))
    sys.exit(4)
if said != "ok":
    print("NO_CHROMIUM Playwright %s: the page read %r, not 'ok'" % (version, said))
    sys.exit(4)
print("CHROMIUM %s Playwright %s %.1f" % (v, version, time.monotonic() - t))
"""
_NODE_PROBE = r"""
const t = Date.now();
const { chromium } = require(require('path').join(process.argv[1], 'playwright'));
(async () => {
  const b = await chromium.launch(); const p = await b.newPage(); await p.setContent('<p id=x>ok</p>');
  const said = await p.textContent('#x'); const v = b.version(); await b.close();
  if (said !== 'ok') { console.log('NO_CHROMIUM the page read ' + said); process.exit(4); }
  console.log('CHROMIUM ' + v + ' ' + ((Date.now() - t) / 1000).toFixed(1));
})().catch(e => { console.log('NO_CHROMIUM ' + String(e.message || e).split('\n').filter(Boolean)[0]); process.exit(4); });
"""


def browser_check(env=None, python=None):
    """(ok, what was found): Python Playwright imports, Chromium launches and reads a page; when UAK_TEST_NODE_PLAYWRIGHT
    names a folder, Node's Playwright from there does the same."""
    env = dict(os.environ if env is None else env)
    python = python or sys.executable
    try:
        r = subprocess.run([python, "-c", _PY_PROBE], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, errors="replace", timeout=180)
        out = (r.stdout.strip().splitlines() or [""])[-1]
    except subprocess.TimeoutExpired:
        return False, "Chromium does not launch: the probe did not end in 180 s"
    if r.returncode == 3 or out.startswith("NO_PLAYWRIGHT"):
        return False, "Python (%s) cannot import Playwright (%s)" % (python, out[len("NO_PLAYWRIGHT "):] or "exit %d" % r.returncode)
    if r.returncode != 0 or not out.startswith("CHROMIUM "):
        return False, ("Chromium does not launch: %s. Playwright is here; the browser is missing or broken (if it came from the cache, "
                       "delete the cache entry whose key starts with uak-browser- and re-run)" % (out[len("NO_CHROMIUM "):] if out.startswith("NO_CHROMIUM") else (r.stdout.strip()[-300:] or "exit %d" % r.returncode)))
    f = out.split()
    said = "Chromium %s launched by Python Playwright %s in %s s" % (f[1], f[3], f[4])
    folder = env.get(NODE_PLAYWRIGHT_ENV)
    if folder:
        node = shutil.which("node", path=env.get("PATH"))
        if not (Path(folder) / "playwright").is_dir():
            return False, "%s names %s: no playwright there (Node's Playwright cases would not run)" % (NODE_PLAYWRIGHT_ENV, folder)
        if not node:
            return False, "%s is set and there is no node on PATH" % NODE_PLAYWRIGHT_ENV
        try:
            r = subprocess.run([node, "-e", _NODE_PROBE, folder], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               universal_newlines=True, errors="replace", timeout=180)
            nout = (r.stdout.strip().splitlines() or [""])[-1]
        except subprocess.TimeoutExpired:
            return False, "Chromium does not launch from Node's Playwright (%s): no answer in 180 s" % folder
        if r.returncode != 0 or not nout.startswith("CHROMIUM "):
            return False, "Chromium does not launch from Node's Playwright (%s): %s" % (folder, nout or r.stdout.strip()[-300:])
        said += "; by Node's Playwright in %s s" % nout.split()[2]
    return True, said


def _system_of(result):
    s = result.get("system") or ""
    if s in ("Linux", "macOS", "Windows"):
        return s
    job = result.get("job", "")
    return "macOS" if "macos" in job else ("Windows" if job.startswith("windows") or "windows-" in job else "Linux")


def _browser_totals(browser):
    ran = sum(len(v.get("ran") or []) for v in browser.values())
    skipped = sum(len(v.get("skipped") or []) for v in browser.values())
    counted = [v.get("launches") for v in browser.values() if v.get("launches") is not None]
    launches = sum(counted)
    files = len([x for x in counted if x])
    return ran, skipped, (launches, files) if counted else None


def _browser_line(prefix, browser):
    ran, skipped, seen = _browser_totals(browser)
    tail = ("Chromium launches seen: %d in %d files" % seen) if seen is not None else "Chromium launches not counted on this system"
    return "%s%d ran in a browser, %d skipped (no browser); %s" % (prefix, ran, skipped, tail)


def browser_summary(results):
    """Markdown lines, per system, from the jobs' result JSON: cases run in a browser, skipped, Chromium launches seen."""
    by, read = {}, set()
    for r in results:
        by.setdefault(_system_of(r), {}).update({"%s/%s" % (r.get("job", ""), f): v for f, v in (r.get("browser") or {}).items()})
        if r.get("browser_read") or r.get("browser"):
            read.add(_system_of(r))
    lines = ["### browser cases (UAK-195: `PASS case (browser, ...)` ran in Chromium, `SKIP case (no browser)` did not run)"]
    for system in ("Linux", "macOS", "Windows"):
        if system not in by:
            lines.append("- %s: no result files" % system)
        elif system not in read:
            lines.append("- %s: output not read (no browser declared there: its files run as before UAK-195)" % system)
        else:
            lines.append(_browser_line("- %s: " % system, by[system]))
    return "\n".join(lines) + "\n"


def _judged(runner, f, ok, declared, res):
    """The file's own verdict, then its browser lines (when the runner read its output): a skip that is not counted, or a skip
    for lack of a browser on a job that declares one, fails a file that exited 0."""
    lines = getattr(runner, "output", None)
    if lines is None or getattr(runner, "timed_out", False):
        return ok
    seen = read_browser_lines(lines)
    res["browser"][f] = {"ran": seen["ran"], "skipped": seen["skipped"], "launches": getattr(runner, "launches", None)}
    why = browser_verdict(f, seen, declared)
    if why:
        res["no_browser"][f] = why
        return False
    res["no_browser"].pop(f, None)
    return ok


def run_files(files, runner, retry, log=_say, seconds=None, bound=None, clock=time.monotonic, out=None, job="job", browser_declared=False):
    """Run each file; with retry a failed file runs once more, but only when the second run fits (its timing entry is at most
    RETRY_MAX_S and the job's elapsed time plus that entry stays under `bound`, the job's seconds for tests). {ran, failed,
    flaky, counts, not_rerun, slow, stopped}: failed = failed every time, flaky = failed then passed (the job passes, and
    says so), not_rerun = {file: why} for a failure that was not run again, slow = the "slow runner, re-run" line when the
    files left cannot end inside the bound at the speed seen so far, stopped = the file the job did not start or cut short.
    Speed is the median of the per-file ratios (actual / entry) of the files finished on their first run, judged after
    SLOW_MIN_FILES files and SLOW_MIN_TABLE_S table seconds: one stale entry cannot decide it. Before each file the name and
    the clock are printed (flushed) and the partial result is written; a run that passes the bound is killed (the runner's
    `timeout`, the time left) and the job stops there."""
    res = {"ran": list(files), "failed": [], "flaky": [], "counts": {}, "not_rerun": {}, "slow": "", "stopped": "", "browser": {}, "no_browser": {},
           "browser_read": bool(getattr(runner, "read_output", False))}
    start = clock()
    ratios, seen_table = [], 0.0
    for i, f in enumerate(files):
        elapsed = clock() - start
        entry = seconds(f) if seconds else 0
        if bound is not None and elapsed >= bound:
            res["stopped"] = f
            log("stopped before %s: the job used %s of its %s for tests" % (f, _stamp(elapsed), _stamp(bound)))
            break
        log("::group::" + f)
        log("%s %s starts, job elapsed %s%s" % (time.strftime("%H:%M:%SZ", time.gmtime()), f, _stamp(elapsed), (", table %d s" % entry) if seconds else ""))
        write_result(out, job, res, running=f)
        _time_left(runner, bound, start, clock)
        began = clock()
        ok = _judged(runner, f, runner(f), browser_declared, res)
        took = clock() - began
        runs, failures = 1, 0 if ok else 1
        if not ok and getattr(runner, "timed_out", False):
            res["failed"].append(f)
            res["counts"][f] = {"runs": 1, "failures": 1}
            res["stopped"] = f
            log("::endgroup::")
            break
        if not ok and retry:
            used = clock() - start
            if seconds and entry > RETRY_MAX_S:
                res["not_rerun"][f] = "not run again: %s takes %d s (over %d s)" % (f, entry, RETRY_MAX_S)
            elif seconds and bound is not None and used + entry >= bound:
                res["not_rerun"][f] = "not run again: %s takes %d s and the job used %s of its %s for tests" % (f, entry, _stamp(used), _stamp(bound))
            else:
                log("::endgroup::")
                log("::group::%s (second run)" % f)
                _time_left(runner, bound, start, clock)
                ok = _judged(runner, f, runner(f), browser_declared, res)
                runs, failures = 2, failures + (0 if ok else 1)
                if not ok and getattr(runner, "timed_out", False):
                    res["failed"].append(f)
                    res["counts"][f] = {"runs": 2, "failures": 2}
                    res["stopped"] = f
                    log("::endgroup::")
                    break
                if ok:
                    res["flaky"].append(f)
        if not ok:
            res["failed"].append(f)
        res["counts"][f] = {"runs": runs, "failures": failures}
        log("::endgroup::")
        if runs == 1 and seconds and entry:
            ratios.append(took / entry)
            seen_table += entry
            left = sum(seconds(g) for g in files[i + 1:])
            if left and len(ratios) >= SLOW_MIN_FILES and seen_table >= SLOW_MIN_TABLE_S:
                median = sorted(ratios)[len(ratios) // 2] if len(ratios) % 2 else sum(sorted(ratios)[len(ratios) // 2 - 1:len(ratios) // 2 + 1]) / 2
                ends = (clock() - start) + left * median
                if median >= SLOW_FACTOR and bound is not None and ends > bound:
                    res["slow"] = ("slow runner, re-run: the median file ran %.1f times its entry over the %d files done (%d table seconds); the %d table seconds left would end at %d s, past the %d s for tests"
                                   % (median, len(ratios), seen_table, left, ends, bound))
                    res["stopped"] = files[i + 1]
                    log(res["slow"])
                    break
    res["conclusion"] = "failed" if (res["failed"] or res["slow"] or res["stopped"]) else ("flaky" if res["flaky"] else "passed")
    write_result(out, job, res)
    return res


def flaky_report(job, res):
    """The summary, the annotations and the conclusion of a job: passed, flaky (never shown as a plain pass) or failed."""
    ann, md = [], []
    for f in res["flaky"]:
        ann.append("::warning title=flaky test::flaky: %s passed on the second run (%s)" % (f, job))
        md.append("- flaky: %s passed on the second run" % f)
    for f in res["failed"]:
        n = res["counts"].get(f, {}).get("runs", 1)
        if f == res.get("stopped"):
            ann.append("::error title=test failed::%s was cut at the job's bound (%s)" % (f, job))
        else:
            ann.append("::error title=test failed::%s failed%s (%s)" % (f, " both times" if n > 1 else "", job))
    extra = []
    for f, why in res.get("no_browser", {}).items():
        ann.append("::error title=no browser::%s (%s)" % (why, job))
        extra.append(why)
    for f, why in res.get("not_rerun", {}).items():
        ann.append("::error title=not run again::%s (%s)" % (why, job))
        extra.append(why)
    if res.get("slow"):
        ann.append("::error title=slow runner::%s (%s)" % (res["slow"], job))
        extra.append(res["slow"])
    if res.get("stopped") and not res.get("slow"):
        why = "stopped at %s (stopped at the job's bound for tests): the run was killed there and the files after it did not run" % res["stopped"]
        ann.append("::error title=time bound::%s (%s)" % (why, job))
        extra.append(why)
    conclusion = "failed" if (res["failed"] or res.get("slow") or res.get("stopped")) else ("flaky" if res["flaky"] else "passed")
    head = {"passed": "### %s: passed" % job, "flaky": "### %s: passed, with flaky files" % job, "failed": "### %s: failed" % job}[conclusion]
    summary = [head] + md + ["- " + x for x in extra]
    if res.get("browser"):
        summary.append(_browser_line("- browser cases: ", res["browser"]))
        skipped = ["%s: %s" % (f, " ".join(v["skipped"])) for f, v in sorted(res["browser"].items()) if v.get("skipped")]
        if skipped:
            summary.append("- skipped for lack of a browser: " + "; ".join(skipped))
        launched = ["%s %d" % (f, v["launches"]) for f, v in sorted(res["browser"].items()) if v.get("launches")]
        if launched:
            summary.append("- Chromium launches per file: " + ", ".join(launched))
    if res["failed"]:
        summary.append("Failed test files (%s):%s" % (job, "".join(" " + f for f in res["failed"])))
        both = [f for f in res["failed"] if res["counts"].get(f, {}).get("runs", 1) > 1 and f != res.get("stopped")]
        if both:
            summary.append("Failed both times: " + " ".join(both))
    return {"job": job, "conclusion": conclusion, "annotations": ann, "summary": "\n".join(summary) + "\n",
            "failed": res["failed"], "flaky": res["flaky"], "counts": res["counts"], "not_rerun": res.get("not_rerun", {}),
            "slow": res.get("slow", ""), "stopped": res.get("stopped", ""), "browser": res.get("browser", {}), "no_browser": res.get("no_browser", {})}


def _start(argv, **kw):
    """Popen with the file in its own session on POSIX (its process group is its pid), so the bound's kill reaches the
    grandchildren too: one that survived, reparented to PID 1, kept the step's pipes open."""
    if os.name != "nt":
        kw["start_new_session"] = True
    return subprocess.Popen(argv, **kw)


class _RealRunner:
    """Runs one file; `timeout` (seconds, set by run_files to the time left to the job's bound) stops a file that would end
    the job by the platform's cancel: the whole group (POSIX) or tree (Windows) is killed and `timed_out` is set."""
    def __init__(self, kind, tests_dir=None, read_output=False):
        self.kind = kind
        self.tests_dir = tests_dir   # another folder of test files (this runner's own tests); default kit/.uak/tests
        # UAK-195: read the file's stdout through a pipe and watch Chromium launches only where a browser is declared (Linux in
        # the kit's CI). Otherwise the file inherits stdout and runs exactly as before UAK-195 (_popen and __call__ below).
        self.read_output = read_output
        self.timeout = None
        self.timed_out = False
        self.output = None      # the lines the file printed that the browser convention reads (UAK-195)
        self.launches = None    # Chromium browser processes seen under the file (Linux, /proc); None where not counted

    def _kill(self, p):
        if os.name == "nt":
            subprocess.call(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            p.kill()
            p.wait()
        else:
            self._kill_tree(p)

    @staticmethod
    def _children_map():
        """{ppid: [pid]} of every process: /proc where it exists (Linux), `ps -A -o pid=,ppid=` otherwise (macOS)."""
        kids = {}
        pairs = []
        if os.path.isdir("/proc/self"):
            for name in os.listdir("/proc"):
                if name.isdigit():
                    try:
                        pairs.append((int(name), int(Path("/proc/%s/stat" % name).read_text().rsplit(")", 1)[1].split()[1])))
                    except (OSError, ValueError, IndexError):
                        pass
        else:
            out = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout
            for line in out.splitlines():
                f = line.split()
                if len(f) == 2 and f[0].isdigit() and f[1].isdigit():
                    pairs.append((int(f[0]), int(f[1])))
        for pid, ppid in pairs:
            kids.setdefault(ppid, []).append(pid)
        return kids

    def _descendants(self, root):
        """Every live descendant of root (not root), found by walking parent links: it follows a child that called setsid, which
        a process group does not. Limit: a process that double-forked and was reparented to PID 1 before this ran has no parent
        link to root, so a tree walk cannot find it."""
        kids = self._children_map()
        seen, todo = [], [root]
        while todo:
            for c in kids.get(todo.pop(), []):
                if c not in seen and c != root:
                    seen.append(c)
                    todo.append(c)
        return seen

    GRACE_S = 5   # SIGTERM to SIGKILL

    def _kill_tree(self, p):
        """POSIX cancel and bound kill: collect the file's descendants first (killing the parent would reparent them out of the
        walk), SIGTERM them, wait at most GRACE_S, then SIGKILL what is left, always (`finally`). A further SIGTERM, SIGHUP or
        SIGINT while this runs is ignored, so a burst of signals cannot stop the cleanup half way. Never pid 0 or 1, never the
        driver, its parent or its own process group."""
        import signal
        me, mine = os.getpid(), os.getpgrp()
        old = {}
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            try:
                old[sig] = signal.signal(sig, signal.SIG_IGN)
            except (ValueError, OSError):
                pass

        def hit(pids, sig):
            for pid in pids:
                if pid <= 1 or pid in (me, os.getppid()):
                    continue
                try:
                    if os.getpgid(pid) == mine:
                        continue
                    os.kill(pid, sig)
                except OSError:
                    pass
        family = [p.pid]
        try:
            family += self._descendants(p.pid)
            hit(family, signal.SIGTERM)
            end = time.monotonic() + self.GRACE_S
            while time.monotonic() < end and (p.poll() is None or any(self._alive(x) for x in family if x != p.pid)):
                time.sleep(0.05)
        finally:
            family = list(dict.fromkeys(family + self._descendants(p.pid)))
            hit(family, signal.SIGKILL)
            try:
                if os.getpgid(p.pid) != mine:   # the file's own group (a session of its own, never the driver's)
                    os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
            end = time.monotonic() + 10   # confirm the tree is gone
            while time.monotonic() < end and any(self._alive(x) for x in family if x != p.pid):
                time.sleep(0.05)
            for sig, handler in old.items():
                try:
                    signal.signal(sig, handler)
                except (ValueError, OSError):
                    pass

    @staticmethod
    def _alive(pid):
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        try:   # a zombie waiting for its parent is gone for this purpose
            return Path("/proc/%d/stat" % pid).read_text().rsplit(")", 1)[1].split()[0] != "Z"
        except (OSError, IndexError):
            return True

    def _wait(self, p):
        try:
            return p.wait(timeout=self.timeout) == 0
        except subprocess.TimeoutExpired:
            self.timed_out = True
            self._kill(p)
            return False

    def _popen(self, name):
        if self.read_output or self.tests_dir is not None:
            return self._popen_reading(name)
        if self.kind == "smoke":
            # stdin held open, as in a terminal: a command that reads it (BSD awk -W version did) hangs here, not on a laptop.
            return _start(["bash", ".uak/bin/smoke", "--package-only"], cwd=str(KIT), env=dict(os.environ, UAK_SMOKE_TESTS=name), stdin=subprocess.PIPE)
        if name == "mcp_tools":
            return _start([sys.executable, "tests/test_mcp_tools.py"], cwd=str(ROOT), stdin=subprocess.DEVNULL)
        return _start([sys.executable, ".uak/tests/%s.py" % name, "--package", str(KIT)], cwd=str(KIT), stdin=subprocess.DEVNULL)

    def _popen_reading(self, name):
        """The same commands with stdout read through a pipe (read_output), or a test folder of this runner's own tests."""
        out = {"stdout": subprocess.PIPE} if self.read_output else {}
        if self.tests_dir is not None:
            return _start([sys.executable, str(Path(self.tests_dir) / ("%s.py" % name)), "--package", str(KIT)], cwd=str(KIT), stdin=subprocess.DEVNULL, **out)
        if self.kind == "smoke":
            return _start(["bash", ".uak/bin/smoke", "--package-only"], cwd=str(KIT), env=dict(os.environ, UAK_SMOKE_TESTS=name), stdin=subprocess.PIPE, **out)
        if name == "mcp_tools":
            return _start([sys.executable, "tests/test_mcp_tools.py"], cwd=str(ROOT), stdin=subprocess.DEVNULL, **out)
        return _start([sys.executable, ".uak/tests/%s.py" % name, "--package", str(KIT)], cwd=str(KIT), stdin=subprocess.DEVNULL, **out)

    KEEP = re.compile(r"^(PASS |SKIP |[A-Z][A-Z0-9_]*_RESULT )")

    def _copy(self, p, kept):
        """Copy the file's stdout to ours line by line (flushed), keeping the lines the browser convention reads."""
        sink = getattr(sys.stdout, "buffer", None)
        for raw in iter(p.stdout.readline, b""):
            try:
                if sink is not None:
                    sink.write(raw)
                    sink.flush()
                else:
                    sys.stdout.write(raw.decode("utf-8", "replace"))
                    sys.stdout.flush()
            except (OSError, ValueError):
                pass
            text = raw.decode("utf-8", "replace").rstrip("\r\n")
            if self.KEEP.match(text):
                kept.append(text)

    @staticmethod
    def _browser_pids(root, family, kids):
        """Chromium's browser processes (Playwright starts each with --remote-debugging-pipe; its helpers carry --type=) under root."""
        seen, todo = [], [root]
        while todo:
            for c in kids.get(todo.pop(), []):
                if c not in seen:
                    seen.append(c)
                    todo.append(c)
        found = set()
        for pid in seen:
            if pid in family:
                found.add(pid)
                continue
            try:
                raw = Path("/proc/%d/cmdline" % pid).read_bytes()
            except OSError:
                continue
            if b"--remote-debugging-pipe" in raw and b"--type=" not in raw:
                found.add(pid)
        return found

    def _watch(self, p, stop, found):
        """Every 0.1 s, the Chromium browser processes under the file (Linux only: /proc)."""
        while not stop.is_set():
            try:
                found |= self._browser_pids(p.pid, found, self._children_map())
            except Exception:  # noqa: BLE001 (a process that ended while it was read)
                pass
            stop.wait(0.1)

    def __call__(self, name):
        if self.read_output:
            return self._call_reading(name)
        sys.stdout.flush()
        p = self._popen(name)
        try:
            return self._wait(p)
        except BaseException:
            # the driver was cancelled (SIGINT, or SIGTERM and SIGHUP turned into SystemExit by cmd_run): the file runs in its own
            # session, so it would outlive us; end its whole tree (POSIX: walked by parent links, so a child that called setsid
            # goes too; Windows: taskkill /T) before leaving
            self._kill(p)
            raise
        finally:
            if p.stdin:
                p.stdin.close()

    def _call_reading(self, name):
        """__call__ on a job that declares a browser: the file's stdout copied line by line and kept for the browser lines,
        and on Linux the Chromium launches under it counted."""
        import threading
        sys.stdout.flush()
        self.output, self.launches = None, None
        p = self._popen(name)
        kept, found, stop = [], set(), threading.Event()
        reader = None
        if p.stdout is not None:   # a stand-in _popen (the runner's tests) may leave stdout to the job
            reader = threading.Thread(target=self._copy, args=(p, kept), daemon=True)
            reader.start()
        watcher = None
        if os.path.isdir("/proc/self") and sys.platform.startswith("linux"):
            watcher = threading.Thread(target=self._watch, args=(p, stop, found), daemon=True)
            watcher.start()
        try:
            ok = self._wait(p)
            # a grandchild that outlived the file can hold the pipe open: wait for the copy a little, never for ever
            if reader is not None:
                reader.join(timeout=10)
                self.output = list(kept)
            self.launches = len(found) if watcher is not None else None
            return ok
        except BaseException:
            # the driver was cancelled (SIGINT, or SIGTERM and SIGHUP turned into SystemExit by cmd_run): the file runs in its own
            # session, so it would outlive us; end its whole tree (POSIX: walked by parent links, so a child that called setsid
            # goes too; Windows: taskkill /T) before leaving
            self._kill(p)
            raise
        finally:
            stop.set()
            if p.stdin:
                p.stdin.close()


def _real_runner(kind):
    return _RealRunner(kind)


def _end_on_sigterm():
    """SIGTERM and SIGHUP (a cancelled step, a closed terminal; either left the whole tree running) end the driver as `SystemExit(143)` from the main thread, so
    the runner's cleanup kills the file's group. Windows has no catchable SIGTERM (it is TerminateProcess); there Ctrl-C and
    Ctrl-Break still arrive as KeyboardInterrupt and take the same path."""
    import signal

    def handler(signum, frame):
        for sig in (signal.SIGTERM, signal.SIGINT, getattr(signal, "SIGHUP", signal.SIGTERM)):   # the first signal is the one that counts
            signal.signal(sig, signal.SIG_IGN)
        raise SystemExit(128 + signum)
    old = {}
    try:
        for sig in (signal.SIGTERM, signal.SIGINT, getattr(signal, "SIGHUP", None)):
            if sig is not None:
                old[sig] = signal.signal(sig, handler)
    except (ValueError, OSError):   # not the main thread, or a platform without it
        pass
    return old


def cmd_run(argv):
    import signal
    old = _end_on_sigterm()
    try:
        return _cmd_run(argv)
    finally:   # a process that calls this twice (the tests do) keeps its own handlers
        for sig, h in old.items():
            try:
                signal.signal(sig, h)
            except (ValueError, OSError, TypeError):
                pass


def _cmd_run(argv):
    ap = argparse.ArgumentParser(prog="ci_select.py run", description="run test files one by one; a failed file runs once more with --retry")
    ap.add_argument("--kind", choices=("smoke", "windows"), required=True, help="smoke: bash .uak/bin/smoke --package-only per file; windows: python per file")
    ap.add_argument("--job", default="job", help="the job's name, as GitHub shows it")
    ap.add_argument("--retry", action="store_true", help="run a failed file once more (macOS and Windows; Linux never retries)")
    ap.add_argument("--out", help="write the result JSON here (the artifact of the run), before each file and at the end")
    ap.add_argument("--bound", type=int, help="the job's seconds for tests: a retry must fit under it, the job stops itself at it and says which file it was in")
    ap.add_argument("--tests-dir", help="run NAME.py of this folder (with python) instead of kit/.uak/tests (the tests of this runner)")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args(argv)
    if not a.files:
        print("FAILED: this shard has no test files (empty list)")
        return 1
    declared = browser_declared(os.environ)
    if declared and os.environ.get(BROWSER_CHECKED_ENV):
        # a run inside a test file (test_ci_tiers drives this runner): the job's own run checked the browser already
        print("browser: checked by the job's run (%s)" % os.environ[BROWSER_CHECKED_ENV], flush=True)
    elif declared:
        # UAK-195: a job that declares a browser proves it before any file, or every browser case would pass without running
        ok, said = browser_check()
        if not ok:
            text = "FAILED: this job declares a browser (%s=%s) and has none: %s. No file ran." % (BROWSER_ENV, os.environ.get(BROWSER_ENV), said)
            print("::error title=no browser::" + text)
            print(text)
            summary = os.environ.get("GITHUB_STEP_SUMMARY")
            if summary:
                with open(summary, "a", encoding="utf-8") as fh:
                    fh.write("### %s: failed\n- %s\n" % (a.job, text))
            if a.out:
                write_result(a.out, a.job, {"ran": [], "failed": [], "flaky": [], "counts": {}, "not_rerun": {}, "slow": "", "stopped": "",
                                            "browser": {}, "no_browser": {"(job)": text}, "conclusion": "failed"})
            return 1
        print("browser: %s (%s=%s: a SKIP for lack of a browser fails its file here)" % (said, BROWSER_ENV, os.environ.get(BROWSER_ENV)), flush=True)
        os.environ[BROWSER_CHECKED_ENV] = said   # inherited by the files, so a run they start does not launch Chromium again
    retry = a.retry and os.environ.get("RUNNER_OS") != "Linux"   # Linux never retries, whatever the workflow passes
    seconds = lint.ci_windows_seconds if a.kind == "windows" else lint.ci_seconds
    # stdout is read (and Chromium counted) only where a browser is declared; elsewhere the files run as before UAK-195
    runner = _RealRunner(a.kind, tests_dir=a.tests_dir) if a.tests_dir else _real_runner(a.kind)
    if declared:
        runner.read_output = True
    res = run_files(a.files, runner, retry, seconds=seconds, bound=a.bound, out=a.out, job=a.job, browser_declared=declared)
    rep = flaky_report(a.job, res)
    for line in rep["annotations"]:
        print(line)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(rep["summary"])
        for line in rep["summary"].splitlines():   # the browser counts in the log too: the evidence a reviewer reads
            if line.startswith(("- browser cases:", "- skipped for lack of a browser:", "- Chromium launches per file:")):
                print(line)
    else:
        print(rep["summary"])
    if a.out:
        write_result(a.out, a.job, dict(res, conclusion=rep["conclusion"]))
    return 1 if rep["conclusion"] == "failed" else 0


# ---- the gate and the issue ------------------------------------------------------------------------------------------
def gate(needs, planned=None):
    """Problems of the jobs before the gate. With `planned` (the jobs the tier planned, from discover): discover and every
    planned job must have concluded `success`; `skipped` and `cancelled` fail, only a job the tier did not plan may be
    skipped. Without it (a caller that does not know) a skipped job is a job that did not run, as before UAK-169."""
    must = None if planned is None else set(planned) | {"discover"}
    out = []
    for name, v in sorted(needs.items()):
        r = v.get("result")
        if r == "success" or (r == "skipped" and (must is None or name not in must)):
            continue
        out.append("%s: %s" % (name, r or "no result"))
    for name in sorted((must or set()) - set(needs)):
        out.append("%s: not among the jobs the gate waits for" % name)
    return out


def read_results(folder):
    out = []
    for p in sorted(Path(folder).rglob("*.json")) if folder else []:
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


def cmd_gate(argv):
    ap = argparse.ArgumentParser(prog="ci_select.py gate", description="fail unless discover and every planned job succeeded")
    ap.add_argument("--results", help="the folder of the jobs' result JSON files: the summary counts the browser cases per system")
    a = ap.parse_args(argv)
    raw = os.environ.get("NEEDS") or "{}"
    needs = json.loads(raw)
    # An empty PLANNED (discover failed before it could say) plans everything: fail closed.
    planned = [x for x in (os.environ.get("PLANNED") or "").split(",") if x] or list(needs)
    problems = gate(needs, planned)
    text = "### ci: %s\n" % ("failed" if problems else "discover and every planned job succeeded") + "".join("- %s\n" % p for p in problems)
    if a.results is not None:
        text += browser_summary(read_results(a.results))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(text)
    print(text)
    return 1 if problems else 0


def job_outcome(job):
    """success | failed | time limit | cancelled | skipped, of a job row {name, conclusion, started_at, completed_at}. A job
    cancelled by its own timeout-minutes says `cancelled` like one cancelled by a hand; it ran about as long as its limit."""
    import datetime as dt
    c = job.get("conclusion") or ""
    if c in ("failure", "timed_out"):
        return "failed"
    if c != "cancelled":
        return c or "skipped"
    try:
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        ran = (dt.datetime.strptime(job["completed_at"], fmt) - dt.datetime.strptime(job["started_at"], fmt)).total_seconds()
    except (KeyError, TypeError, ValueError):
        return "cancelled"
    limit = next((s for prefix, s in JOB_LIMIT_S if job.get("name", "").startswith(prefix)), 0)
    return "time limit" if limit and ran >= limit - 90 else "cancelled"


def plan_issue(sha, failed_jobs, failed_both, pr, open_issues, run_url, ci_result="success", causes=None, attempt=1, tier="full"):
    """What to do about the issue of a red main, as data: create one, add to the open one, close it, or nothing. The issue is
    closed only by a run whose `ci` job succeeded (a run cancelled by hand, or one that failed without a named job, closes
    nothing). A run of tier `docs` ran no matrix on the code, so it closes nothing: only `full` and `tested` do (UAK-273). `causes` = {job: failed|time limit|slow runner|set-up}; a file that failed both times needs no re-run, any other
    failure is not confirmed until the failed jobs ran again (attempt 2 of the run)."""
    short = sha[:7]
    causes = causes or {}
    existing = next((i for i in open_issues if i.get("title", "").startswith(RED_TITLE)), None)
    if not failed_jobs:
        if existing and ci_result == "success" and tier in MATRIX_TIERS:
            return {"action": "close", "number": existing["number"], "body": "main is green again at %s (%s). Closing." % (short, run_url)}
        return {"action": "none"}
    lines = ["The whole matrix failed at %s (%s)." % (short, run_url), "", "Failed jobs:"]
    for j in failed_jobs:
        lines.append("- %s%s" % (j, (" (%s)" % causes[j]) if causes.get(j) else ""))
    lines += ["", "Files that failed both times (each file runs a second time in its job on macOS and Windows, when the second run fits):"]
    any_both = False
    for job in failed_jobs:
        files = failed_both.get(job) or []
        if files:
            any_both = True
            lines.append("- %s: %s" % (job, " ".join(files)))
    if not any_both:
        lines.append("- none recorded (a Linux job never retries; a job can also fail before its tests, or hit its time limit)")
    open_ones = [j for j in failed_jobs if not failed_both.get(j)]
    lines.append("")
    if attempt > 1:
        lines.append("This is attempt %d: the failed jobs ran again and failed after a re-run of the failed jobs." % attempt)
    elif open_ones and any_both:
        lines.append("Jobs with a file that failed both times need no re-run. Not confirmed by a re-run: %s. Run: gh run rerun %s --failed (attempt 2 confirms or closes this issue)."
                     % (", ".join(open_ones), run_url.rsplit("/", 1)[-1]))
    elif open_ones:
        lines.append("Not confirmed by a re-run: a Linux failure, a set-up failure, a slow runner or a time limit can pass on the same commit. Run: gh run rerun %s --failed (attempt 2 confirms or closes this issue)."
                     % run_url.rsplit("/", 1)[-1])
    else:
        lines.append("Every failed job has a file that failed both times: no re-run needed.")
    if pr:
        lines += ["", "Brought by #%s: %s" % (pr["number"], pr.get("title", ""))]
    lines += ["", "Nobody merges on a red main except the fix or the revert (AGENTS.md)."]
    body = "\n".join(lines)
    if existing:
        return {"action": "comment", "number": existing["number"], "body": body}
    return {"action": "create", "title": RED_TITLE + short, "body": body}


# ---- the merge train (UAK-228) --------------------------------------------------------------------------------------
# `uak merge` with Merge-Engine: ci pushes the candidate to a branch uak-train/BASE-SHA12; this workflow runs the whole
# matrix there, and when it is green the kit moves main to that same commit. That push of main must not pay the matrix a
# second time for the commit that was just tested: discover asks for the train's run of the commit and, when it passed,
# the tier is `tested` and no test job runs (the run ends at once and names the run that tested it).
TRAIN_PREFIX = "uak-train/"
WORKFLOW_PATH = ".github/workflows/test.yml"


def tested_by(sha, runs, jobs_of, own_id=""):
    """(the html_url of the run that tested `sha` on a train branch, why). A run counts when it is this workflow's, of a
    push to uak-train/..., of exactly this commit, completed with success, and its job `ci` concluded success.
    `jobs_of(run_id)` returns the jobs of a run ([{name, conclusion}])."""
    seen = []
    for run in runs:
        if str(run.get("id")) == str(own_id) or run.get("head_sha") != sha:
            continue
        if not str(run.get("head_branch") or "").startswith(TRAIN_PREFIX) or run.get("event") != "push":
            continue
        if str(run.get("path") or WORKFLOW_PATH).split("@")[0] != WORKFLOW_PATH:   # another workflow's run proves nothing here
            continue
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            seen.append("%s is %s/%s" % (run.get("html_url"), run.get("status"), run.get("conclusion")))
            continue
        ci = [j for j in jobs_of(run.get("id")) if j.get("name") == "ci"]
        if ci and all(j.get("conclusion") == "success" for j in ci):
            return run.get("html_url") or str(run.get("id")), "its job ci passed"
        seen.append("%s has no successful ci job" % run.get("html_url"))
    return "", ("; ".join(seen) or "no run of a uak-train/ branch tested %s" % sha[:12])


def cmd_tested(argv):
    ap = argparse.ArgumentParser(prog="ci_select.py tested", description="the merge train's run that already tested this commit, if any")
    ap.add_argument("--sha", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--run-id", default="")
    ap.add_argument("--github-env", help="append TESTED_RUN=URL to this file (GITHUB_ENV) when a run tested the commit")
    a = ap.parse_args(argv)
    # Any failure to read the forge runs the whole matrix: the safe side, never a commit of main that nothing tested.
    try:
        runs = json.loads(_gh("api", "repos/%s/actions/runs?head_sha=%s&event=push&per_page=100" % (a.repo, a.sha))).get("workflow_runs", [])
        url, why = tested_by(a.sha, runs, lambda rid: json.loads(_gh("api", "repos/%s/actions/runs/%s/jobs?per_page=100" % (a.repo, rid))).get("jobs", []), a.run_id)
    except (SystemExit, ValueError) as exc:
        url, why = "", "the runs of the commit could not be read (%s): the whole matrix runs" % str(exc)[:200]
    print("tested: %s (%s)" % (url or "no", why))
    if url and a.github_env:
        with open(a.github_env, "a", encoding="utf-8") as fh:
            fh.write("TESTED_RUN=%s\n" % url)
    return 0


def _gh(*args):
    r = subprocess.run(["gh"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if r.returncode != 0:
        raise SystemExit("ci_select: gh %s failed: %s" % (" ".join(args[:3]), r.stderr.strip()[-300:]))
    return r.stdout


def cmd_issue(argv):
    ap = argparse.ArgumentParser(prog="ci_select.py issue", description="plan (and with --apply, do) the issue of a red main")
    ap.add_argument("--sha", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--results", help="the folder of the jobs' result JSON files (artifacts)")
    ap.add_argument("--ci-result", default="success", help="the result of the run's `ci` job (needs.ci.result): only success closes the issue")
    ap.add_argument("--attempt", type=int, default=1, help="the run's attempt (github.run_attempt): 2 or more is a re-run of the failed jobs")
    ap.add_argument("--tier", default="full", help="the tier discover chose (needs.discover.outputs.tier): a run of tier docs ran no matrix and never closes the issue")
    ap.add_argument("--apply", action="store_true", help="open, comment or close the issue; without it the plan is only printed")
    a = ap.parse_args(argv)
    rows = _gh("api", "repos/%s/actions/runs/%s/jobs" % (a.repo, a.run_id), "--paginate", "--jq", ".jobs[] | {name, conclusion, started_at, completed_at}")
    jobs = [json.loads(l) for l in rows.splitlines() if l.strip()]
    causes = {j["name"]: job_outcome(j) for j in jobs if j["name"] not in NOT_COUNTED}
    failed = [n for n, c in causes.items() if c in ("failed", "time limit")]
    both = {}
    for p in sorted(Path(a.results).rglob("*.json")) if a.results else []:
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        files = [f for f in r.get("failed", []) if r.get("counts", {}).get(f, {}).get("runs", 1) > 1 and f != r.get("stopped")]
        if r.get("slow") and r.get("job") in causes:
            causes[r["job"]] = "slow runner"
        elif r.get("running") and causes.get(r.get("job")) == "time limit":
            causes[r["job"]] = "time limit, in %s" % r["running"]
        elif r.get("stopped") and r.get("job") in causes:
            causes[r["job"]] = "time bound, stopped at %s" % r["stopped"]
        if files:
            both[r.get("job", p.stem)] = files
    pr = None
    if failed:
        pulls = _gh("api", "repos/%s/commits/%s/pulls" % (a.repo, a.sha), "--jq", ".[0] | {number, title}").strip()
        pr = json.loads(pulls) if pulls and pulls != "null" else None
        if pr and not pr.get("number"):
            pr = None
    listing = _gh("issue", "list", "--repo", a.repo, "--state", "open", "--search", RED_TITLE + " in:title", "--json", "number,title")
    plan = plan_issue(a.sha, failed, both, pr, json.loads(listing or "[]"), "https://github.com/%s/actions/runs/%s" % (a.repo, a.run_id),
                      ci_result=a.ci_result, causes=causes, attempt=a.attempt, tier=a.tier)
    print(json.dumps(plan, indent=2))
    if not a.apply or plan["action"] == "none":
        return 0
    if plan["action"] == "create":
        _gh("issue", "create", "--repo", a.repo, "--title", plan["title"], "--body", plan["body"])
    elif plan["action"] == "comment":
        _gh("issue", "comment", str(plan["number"]), "--repo", a.repo, "--body", plan["body"])
    else:
        _gh("issue", "close", str(plan["number"]), "--repo", a.repo, "--comment", plan["body"])
    return 0


# ---- the README's test, for the job `docs` (UAK-273) ------------------------------------------------------------------
def cmd_readme(argv):
    """Run the test that reads README.md (its images and its links to the guides) from the repository's root. It is a subcommand
    because kit_lint forbids a workflow that names a test file (the discovery lists them)."""
    test = ROOT / "kit" / ".uak" / "tests" / ("test_" + "readme.py")
    return subprocess.run([sys.executable, str(test)], cwd=str(ROOT)).returncode


# ---- the browser of the kit's CI (UAK-195) ---------------------------------------------------------------------------
def cmd_browser_check(argv):
    ok, said = browser_check()
    print(("browser: " + said) if ok else ("::error title=no browser::" + said))
    return 0 if ok else 1


def _headless_revision(browsers_json):
    try:
        data = json.loads(Path(browsers_json).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return next((b.get("revision") for b in data.get("browsers", []) if b.get("name") == "chromium-headless-shell"), None)


def cmd_browser_install(argv):
    """Install the pinned Python and Node Playwright and Chromium's headless shell into DIR (the folder the workflow caches),
    check that Chromium launches from both, and export where they are. The kit's CI only: install.sh never does this."""
    import sysconfig
    ap = argparse.ArgumentParser(prog="ci_select.py browser-install", description="the kit's CI: pinned Playwright and Chromium, cached in DIR")
    ap.add_argument("--dir", required=True, help="the cached folder (wheels, node, browsers)")
    ap.add_argument("--playwright", required=True, help="the exact version of Python's Playwright")
    ap.add_argument("--node-playwright", help="the exact version of Node's Playwright (its browser must be the same build)")
    ap.add_argument("--github-env", help="append PLAYWRIGHT_BROWSERS_PATH and UAK_TEST_NODE_PLAYWRIGHT to this file")
    a = ap.parse_args(argv)
    start = time.monotonic()
    root = Path(a.dir).expanduser()
    wheels, browsers, node_dir = root / "wheels", root / "browsers", root / "node"
    wheels.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PLAYWRIGHT_BROWSERS_PATH=str(browsers))
    phases = []

    def fail(text):
        text = "browser install failed: %s (after %.1f s; done before it: %s)" % (text, time.monotonic() - start, ", ".join("%s %.1f s" % x for x in phases) or "nothing")
        print("::error title=browser install::" + text)
        print(text)
        return 1

    def step(label, cmd):
        t = time.monotonic()
        try:
            r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               universal_newlines=True, errors="replace", timeout=600)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return "%s could not run: %s" % (label, exc)
        phases.append((label, time.monotonic() - t))
        if r.returncode != 0:
            return "%s exited %d: %s" % (label, r.returncode, " | ".join(l.strip() for l in r.stdout.strip().splitlines()[-4:] if l.strip())[-600:])
        return ""

    py = sys.executable
    if not list(wheels.glob("playwright-%s-*.whl" % a.playwright)):
        why = step("pip download playwright==%s" % a.playwright, [py, "-m", "pip", "download", "--disable-pip-version-check", "-q", "-d", str(wheels), "playwright==%s" % a.playwright])
        if why:
            return fail(why + " (no network, or the index refused it)")
        cached_wheels = "downloaded"
    else:
        cached_wheels = "from the cache"
    managed = (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").is_file()
    why = step("pip install playwright==%s" % a.playwright, [py, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--user", "--no-index", "--find-links", str(wheels)]
               + (["--break-system-packages"] if managed else []) + ["playwright==%s" % a.playwright])
    if why:
        return fail(why + " (the cached wheels may be incomplete: delete the cache entry whose key starts with uak-browser-)")
    found = subprocess.run([py, "-c", "import os, playwright; print(os.path.dirname(playwright.__file__))"], env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True, errors="replace")
    if found.returncode != 0:
        return fail("Playwright was installed and Python cannot import it: %s" % found.stdout.strip()[-300:])
    py_rev = _headless_revision(Path(found.stdout.strip()) / "driver" / "package" / "browsers.json")
    node_folder = ""
    if a.node_playwright:
        npm = shutil.which("npm")
        if not npm or not shutil.which("node"):
            return fail("--node-playwright %s and no node or npm on PATH" % a.node_playwright)
        pkg = node_dir / "node_modules" / "playwright" / "package.json"
        try:
            have = json.loads(pkg.read_text(encoding="utf-8")).get("version")
        except (OSError, ValueError):
            have = None
        if have != a.node_playwright:
            node_dir.mkdir(parents=True, exist_ok=True)
            why = step("npm install playwright@%s" % a.node_playwright, [npm, "install", "--prefix", str(node_dir), "--no-save", "--no-audit", "--no-fund",
                                                                       "--ignore-scripts", "--loglevel=error", "playwright@%s" % a.node_playwright])
            if why:
                return fail(why + " (no network, or the registry refused it)")
        node_rev = _headless_revision(node_dir / "node_modules" / "playwright-core" / "browsers.json")
        if node_rev != py_rev:
            return fail("Node's Playwright %s wants Chromium build %s and Python's Playwright %s has %s: pin two versions that share the build"
                        % (a.node_playwright, node_rev, a.playwright, py_rev))
        node_folder = str(node_dir / "node_modules")
        env[NODE_PLAYWRIGHT_ENV] = node_folder
    had = (browsers / ("chromium_headless_shell-%s" % py_rev)).is_dir() if py_rev else False
    why = step("playwright install --only-shell chromium", [py, "-m", "playwright", "install", "--only-shell", "chromium"])
    if why:
        return fail(why + " (no network, or the download was refused)")
    t = time.monotonic()
    ok, said = browser_check(env=env)
    phases.append(("check", time.monotonic() - t))
    if not ok:
        return fail(said)
    print("browser: %s" % said)
    print("browser install: %.1f s in all (%s); wheels %s; Chromium build %s %s"
          % (time.monotonic() - start, ", ".join("%s %.1f s" % x for x in phases), cached_wheels, py_rev, "from the cache" if had else "downloaded"))
    if a.github_env:
        with open(a.github_env, "a", encoding="utf-8") as fh:
            fh.write("PLAYWRIGHT_BROWSERS_PATH=%s\n" % browsers)
            if node_folder:
                fh.write("%s=%s\n" % (NODE_PLAYWRIGHT_ENV, node_folder))
    return 0


# ---- the command line ------------------------------------------------------------------------------------------------
def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    commands = {"run": cmd_run, "gate": cmd_gate, "issue": cmd_issue, "tested": cmd_tested, "browser-check": cmd_browser_check, "readme": cmd_readme, "browser-install": cmd_browser_install}
    if argv and argv[0] in commands:
        return commands[argv[0]](argv[1:])
    ap = argparse.ArgumentParser(description="the files a pull request runs on Windows (and none on macOS), and the predicted seconds")
    ap.add_argument("base", nargs="?")
    ap.add_argument("head", nargs="?")
    ap.add_argument("--repo", default=str(ROOT), help="the Git repository to diff (default: this one)")
    ap.add_argument("--changed", action="append", default=[], metavar="'S<TAB>PATH[<TAB>OLDMODE<TAB>NEWMODE]'", help="a changed file instead of a diff, for tests (without modes it is never a document)")
    ap.add_argument("--event", default="pull_request")
    ap.add_argument("--ref", default="")
    ap.add_argument("--labels", default="", help="the pull request's labels, comma separated")
    ap.add_argument("--dispatch-tier", default="", help="workflow_dispatch input: full or first")
    ap.add_argument("--tested-run", default="", help="the URL of the merge train's run that already tested this commit (ci_select.py tested)")
    ap.add_argument("--before", help="a push: the `before` of the event; the changed files are before..after (empty, all zeros or unreadable: the whole matrix)")
    ap.add_argument("--after", default="HEAD", help="a push: the new tip (default HEAD)")
    ap.add_argument("--full-shards", help="JSON of the suite's shards (kit_lint.py --ci-shards), used on the second tier")
    ap.add_argument("--full-windows", help="JSON of the Windows shards (kit_lint.py --ci-windows), used on the second tier")
    ap.add_argument("--github-output", action="store_true", help="print tier, reason, shards and wshards for $GITHUB_OUTPUT")
    ap.add_argument("--summary", action="store_true", help="print the markdown for the job summary")
    a = ap.parse_args(argv)
    if a.changed:
        rows = [c.split("\t") for c in a.changed]
        changed = Changed((r[0], r[1]) for r in rows if len(r) >= 2)
        changed.modes = {r[1]: (r[2], r[3]) for r in rows if len(r) == 4}
    elif a.base and a.head:
        changed = changed_files(a.repo, a.base, a.head)
    elif a.event == "push" and a.before is not None:
        try:
            changed = pushed_files(a.repo, a.before, a.after)
        except ValueError:   # any doubt about the diff of a push: the whole matrix, as before UAK-273
            changed = []
    elif a.event in ("push", "workflow_dispatch") and not (a.base or a.head):
        changed = []
    else:
        ap.error("give BASE and HEAD (or --changed)")
    tier, why = decide(a.event, [l for l in a.labels.split(",") if l], a.dispatch_tier, changed, ref=a.ref, tested=a.tested_run)
    sel = select(changed)
    m = matrices(tier, sel, json.loads(a.full_shards) if a.full_shards else None, json.loads(a.full_windows) if a.full_windows else None)
    if a.github_output:
        sys.stdout.write(github_output(tier, why, m))
    else:
        sys.stdout.write(report(tier, why, changed, sel, m, markdown=a.summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
