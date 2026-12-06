#!/usr/bin/env python3
"""UAK-323: no reason of the merge gate shows text from outside the kit as it came.
Why (review of UAK-261, round 4): rm_gate_log cleans the log line it copies, but six functions still put text an agent
controls into the reason as it came: a file name (rm_gate_scope, rm_genlib_scope, rm_genlib_guard, rm_generated_check), a
check's name (rm_ci_commit) and what regions.py printed (rm_region_check). A backtick pair in a reason marks the gate's
own command on the human's card (noPath, without_paths keep it whole), so a file named like one plain kit command between
two backticks was shown whole as the gate's command. Each of the six now passes such text through rm_reason_text, which
cleans it the way rm_gate_log cleans a line: the kit's one cleaner (lib/untrusted.sh: a control byte, a bad byte or a
hidden character is one "?", a tab a space; CR and LF spaces first), then a backtick a quote and "(log: " without its
colon. The verdict is decided on the raw text; only the shown text is cleaned.

  a_file_name_with_a_backtick_pair_marks_nothing  file names (and a generated file's command, regions.py's lines) with a
                                                   backtick pair, one backtick, control bytes, a "(log: ", a bidi control:
                                                   each reason shows them cleaned, nothing else changes
  a_check_name_with_a_backtick_pair_marks_nothing  the same for the names and answers of the forge in rm_ci_commit
  an_ordinary_name_gives_mains_reason              names with none of those characters: every reason byte for byte
                                                   main's sentence (the sentences are main's, copied here)
  a_failed_cleaner_shows_no_outside_text           an awk the cleaner refuses (exit 3) and one that prints its input raw
                                                   and fails (exit 2): a fixed text in place of the outside text, never
                                                   the raw text, and the refusal stays a refusal

Each function is called by a harness that sources the engine's libraries (as test_gate_scope.py does), on real Git
repositories; rm_ci_commit reads a stand-in gh, rm_region_check a stand-in regions_py (what regions.py prints is the
outside text here; regions.py itself is tested by test_region_claims.py). A stand-in awk first on PATH plays the
cleaner's failures and hands every other awk program to the machine's awk; a guard stops the harness when the awk on
PATH is not the one a case asks for (on Windows the folder goes on PATH in its POSIX form)."""
import argparse
import concurrent.futures
import importlib.util
import os
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

HARNESS = r'''# $1 the engine's .uak/bin, $2 stand-in awks (a dir each; real/ is empty), $3 cases (a dir each), $4 answers, $5 a
# work dir, $6 the dir of the stand-in gh. Each case runs under each awk its file "awks" names: OUT/LABEL.AWK holds the
# function's status, a newline, then RM_REASON as the function left it. A case that cannot be built here (a name this
# file system or Git refuses) leaves OUT/LABEL.unbuildable instead.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/done.sh lib/github.sh; do
  . "$UAK_BIN/$l" || exit 9
done
posix() { cygpath -u "$1" 2>/dev/null || printf '%s' "$1"; }
fakes=$(posix "$2") OUT=$4 W=$5
UAK_TEST_REAL_AWK=$(command -v awk); export UAK_TEST_REAL_AWK
base_path="$(posix "$6"):$PATH"; PATH=$base_path
ID=HACK-001 BASE=main NOW=5000000 TX=$W/tx BACKLOG=$W/TASKS.md RECORD=$W/tx/tasks/HACK-001.md TXROOT=$W/txroot ROOT=$W/root
mkdir -p "$TXROOT" "$TX/claims" && git init -q "$ROOT" || exit 8
G() { git -c user.name=fixture -c user.email=fixture@example.test -c core.autocrlf=false --literal-pathspecs "$@"; }
under() {
  local label=$1 k rc; shift
  for k in $(cat "$CASE/awks"); do
    PATH="$fakes/$k:$base_path"
    if [ "$k" = real ]; then
      case "$(command -v awk)" in "$fakes"/*) printf 'a stand-in awk under real: %s\n' "$(command -v awk)" >&2; exit 6;; esac
    else
      [ "$(command -v awk)" = "$fakes/$k/awk" ] || { printf 'no stand-in awk for %s: %s\n' "$k" "$(command -v awk)" >&2; exit 6; }
    fi
    RM_REASON=; "$@" > "$OUT/$label.$k.log" 2>&1; rc=$?
    PATH=$base_path
    printf '%s\n%s' "$rc" "$RM_REASON" > "$OUT/$label.$k"
  done
}
unbuildable() { : > "$OUT/$1.unbuildable"; }
blob() { printf '%s\n' "$1" | git -C "$2" hash-object -w --stdin; }
# rm_gate_scope: one candidate, its base holding every file an "edit" case changes.
SC=$W/scope; git init -q "$SC" || exit 8
b=$(blob base "$SC"); git -C "$SC" update-index --add --cacheinfo 100644 "$b" README.md || exit 8
for c in "$3"/*; do
  [ "$(cat "$c/kind")" = scope ] && [ "$(cat "$c/mode")" = edit ] || continue
  git -C "$SC" update-index --add --cacheinfo 100644 "$b" "$(cat "$c/path")" 2>/dev/null || unbuildable "$(basename "$c")"
done
G -C "$SC" commit -q -m base || exit 8
RM_BASE_TIP=$(git -C "$SC" rev-parse HEAD)
# rm_generated_check: a template candidate with a generated file; rm_genlib_guard: a base with its generator.
GT=$W/gen-template; mkdir -p "$GT/gen" && git init -q "$GT" && printf 'old\n' > "$GT/gen/out.txt" && printf 'f\n' > "$GT/README.md" &&
  G -C "$GT" add -A && G -C "$GT" commit -q -m base || exit 8
GL=$W/genlib; mkdir -p "$GL/scripts" && git init -q "$GL" && printf 'echo\n' > "$GL/scripts/gen.sh" && G -C "$GL" add -A &&
  G -C "$GL" commit -q -m base || exit 8
regions_py() { cat "$CASE/out"; return 1; }
gen_run() { rm -rf "$W/run" && cp -R "$GEN_CASE" "$W/run" && RM_BUILD=$W/run && rm_generated_check; }
for CASE in "$3"/*; do
  label=$(basename "$CASE")
  [ ! -f "$OUT/$label.unbuildable" ] || continue
  case "$(cat "$CASE/kind")" in
    scope)
      bl=$(blob "changed $label" "$SC")
      git -C "$SC" read-tree "$RM_BASE_TIP" && git -C "$SC" update-index --add --cacheinfo 100644 "$bl" "$(cat "$CASE/path")" 2>/dev/null ||
        { unbuildable "$label"; continue; }
      RM_BUILD=$SC; under "$label" rm_gate_scope;;
    gen)
      GEN_CASE=$W/gen-$label; rm -rf "$GEN_CASE"; cp -R "$GT" "$GEN_CASE" || exit 8
      if [ -f "$CASE/track" ]; then
        t=$(cat "$CASE/track")
        { mkdir -p "$GEN_CASE/$(dirname "$t")" && printf 'old\n' > "$GEN_CASE/$t" && G -C "$GEN_CASE" add -- "$t" &&
          G -C "$GEN_CASE" commit -q -m track; } > /dev/null 2>&1 || { unbuildable "$label"; continue; }
      fi
      printf '%s\t%s\n' "$(cat "$CASE/gp")" "$(cat "$CASE/cmd")" > "$TXROOT/merge-generated"
      under "$label" gen_run;;
    glscope)
      printf '%s\n' "$(cat "$CASE/exempt")" > "$TXROOT/merge-exempt"
      printf '%s\tbash scripts/gen.sh\n' "$(cat "$CASE/gp")" > "$TXROOT/merge-genlib"
      under "$label" rm_genlib_scope;;
    glguard)
      if [ -f "$CASE/changed" ]; then printf '%s\n' "$(cat "$CASE/changed")" > "$W/changed"; else : > "$W/changed"; fi
      : > "$W/outputs"
      under "$label" rm_genlib_guard "$GL" HEAD "$(cat "$CASE/gp")" "$(cat "$CASE/cmd")" "$W/changed" "$W/outputs";;
    region)
      : > "$TXROOT/merge-regions"; : > "$TXROOT/merge-region-files"
      RM_BUILD=$SC; under "$label" rm_region_check;;
    ci)
      MOCK_CHECKS=$CASE/checks MOCK_STATUS=$CASE/status MOCK_RUNS=$CASE/runs MOCK_GHERR=$CASE/gherr
      export MOCK_CHECKS MOCK_STATUS MOCK_RUNS MOCK_GHERR
      RM_ENGINE_CHECKS=$(cat "$CASE/required")
      under "$label" rm_ci_commit org/repo 0123456789abcdef0123456789abcdef01234567;;
  esac
done
'''

# The forge as rm_ci_commit reads it (lib/github.sh): each list ends with `uak-end N T`. The branch is not protected
# (404), so the required checks are Merge-Engine-Checks (RM_ENGINE_CHECKS). No awk here: the stand-in awks are on PATH.
GH_STUB = """#!/usr/bin/env bash
n() { if [ -s "$1" ]; then wc -l < "$1" | tr -d ' '; else echo 0; fi; }
case "$2" in
  */protection/*) echo 'gh: Not Found (HTTP 404)' >&2; exit 1;;
  */check-runs) [ ! -s "$MOCK_GHERR" ] || { cat "$MOCK_GHERR" >&2; exit 1; }; cat "$MOCK_CHECKS"; echo "uak-end $(n "$MOCK_CHECKS") $(n "$MOCK_CHECKS")";;
  */commits/*/status) cat "$MOCK_STATUS"; echo 'uak-end 1 -';;
  */actions/runs*) cat "$MOCK_RUNS"; echo "uak-end $(n "$MOCK_RUNS") $(n "$MOCK_RUNS")";;
  *) exit 1;;
esac
"""
REFUSED = "uak: this awk does not read bytes under LC_ALL=C: text from an untrusted source is not shown"
# A stand-in answers only the cleaner's program (it holds UAK_BYTES) and hands any other awk program to the machine's awk.
FAKE_AWKS = {
    "refuse": "#!/bin/sh\ncase \"$*\" in *UAK_BYTES*) ;; *) exec \"$UAK_TEST_REAL_AWK\" \"$@\";; esac\n"
              "cat > /dev/null\nprintf '%%s\\n' '%s' >&2\nexit 3\n" % REFUSED,
    "leak": "#!/bin/sh\ncase \"$*\" in *UAK_BYTES*) ;; *) exec \"$UAK_TEST_REAL_AWK\" \"$@\";; esac\ncat\nexit 2\n",
}
FIXED = {"refuse": "(not shown: this machine's awk reads characters, not bytes, so the kit cannot clean it)",
         "leak": "(not shown: the kit's cleaner of untrusted text failed, exit 2)"}

PAIR = "`bash .uak/bin/uak integrate HACK-001`"
# (name, posix only: a name NTFS or Git for Windows refuses, or one this test cannot create there)
DIRTY = ((PAIR, False), ("x\x1b]0;owned\x07y", True), ("p(log: q)", True), ("a‮b", False), ("one`tick", False),
         ("t\tu", True))
ORDINARY = (("plain-name", False), ("café menú", False), ("100%", False), ("$HOME", False),
            ("x(y)[z]", False), ("-n", False), ("a b", False), ("a|b", True), ("it's", False), ("日本", False))
# What no reason may hold of a dirty name, raw.
RAW_BITS = ("`", "\x1b", "\x07", "\t", "‮", "(log: ")

_untrusted = {}


def untrusted(r):
    if "m" not in _untrusted:
        spec = importlib.util.spec_from_file_location("uak_untrusted", str(r.package / ".uak/bin/lib/untrusted.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _untrusted["m"] = mod
    return _untrusted["m"]


def shown(r, text):
    """What rm_reason_text shows of TEXT: CR and LF spaces, the kit's cleaner (untrusted.py gives untrusted.sh's bytes),
    then a backtick a quote and "(log: " without its colon."""
    t = untrusted(r).clean(text.replace("\r", " ").replace("\n", " "))
    return t.replace("`", "'").replace("(log: ", "(log ")


# ---------------------------------------------------------------- the cases: main's sentences, the outside text as {UNIT}
NEW_OUT = ("New file outside Paths: {p}. Move it into the task's Paths, or a human adds its dir to Additive-Paths in "
           "PROJECT.md (new files there need no reservation)")
NEW_OWNED = ("New file outside Paths: {p} belongs to HACK-002 (its Paths), carried by a branch merge. Merge HACK-002 first, "
             "then git merge --no-edit origin/main here and uak merge HACK-001 again")
EDIT_OUT = ("Edits a file outside Paths: {p}. Revert that file on the branch (git checkout origin/main -- {p}), or the "
            "human merges the PR")
COMMITTED = ("Generated file committed: {p}. Remove it from the branch (git rm -r --cached {p}), add the pattern to "
             ".gitignore, push, and ask for review again")
SHARED = "Shared resource/CI needs a human: {p}"
GL_EXEMPT = ("Generated file {gp} is under .uak/bin/lib/: it lands without a human only when every other file the task "
             "changes is inside its Paths, and {p} is not (Additive-Paths or an empty new file). Add {p} to the Paths, or "
             "the human merges the PR")
GL_SYNTAX = ("Generated file {gp} is under .uak/bin/lib/ and its command ({cmd}) names no file of main the gate can hold: "
             "{why}. The gate reads only [bash|sh|python|python3|node] FILE [ARG...], FILE a file of main and each ARG a "
             "flag or a file or directory of main, with no shell syntax, no symbolic link on the way and no file named "
             "like a flag or like the interpreter: the human merges the PR")
GL_BESIDE = ("Generated file {gp} is under .uak/bin/lib/ and the task changes {p}, its generator or a file beside it "
             "({gen}, run by: {cmd}): the human merges the PR")
SYNTAX_WHY = "it has shell syntax or a character outside the plain set"
GEN_FAILS = "Generated file {gp}: its command failed or is missing ({cmd}): "
GEN_MOVED = "Generated file {gp}: its command ({cmd}) moved HEAD or staged changes"
GEN_LEFT = "Generated file {gp}: its command ({cmd}) left untracked files: {u}"
GEN_DIFFERS = "Generated file {gp} differs from what its command produces ({cmd}): run it and commit the result"
GEN_OTHERS = "Generated file {gp}: its command ({cmd}) changed other files too: {u}"
GEN_GONE = "Generated file {gp} is not in the merge result (a deletion is the human's)"
REGION = "Change outside the regions of HACK-001: {u}"
CI_RED = "Merge-Engine ci: a check of the tip is red or not a success: {u}"
CI_WAIT = "Merge-Engine ci: waiting for {u} to finish on the tip"
CI_MISSING = ("Merge-Engine ci: no check run of the tip matches the required {u}, and everything else is complete "
              "(required by Merge-Engine-Checks in PROJECT.md on main)")
CI_CHECKS_UNREAD = "Merge-Engine ci: GitHub could not be read for the checks of the tip ({u})"
CI_STATUS_UNREAD = "Merge-Engine ci: GitHub could not be read for the commit statuses of the tip (an unknown state: {u})"
CI_COUNT_UNREAD = "Merge-Engine ci: GitHub could not be read for the commit statuses of the tip (a count that is not a number: {u})"
CI_NO_CHECK = "Merge-Engine ci: waiting, no check found on the tip yet (required: {u})"
CI_RUNS_UNREAD = "Merge-Engine ci: GitHub could not be read for the workflow runs of the tip ({u})"
GREEN = "build (linux)|completed|success\nlint|completed|success\n"
REQUIRED = "build (*, lint"


def case(kind, template, units, files, prefix=False):
    return {"kind": kind, "template": template, "units": units, "files": files, "prefix": prefix}


def scope_cases(n):
    return [case("scope", NEW_OUT, {"p": "src/%s.txt" % n}, {"mode": "add", "path": "src/%s.txt" % n}),
            case("scope", NEW_OWNED, {"p": "src/other/%s.txt" % n}, {"mode": "add", "path": "src/other/%s.txt" % n}),
            case("scope", EDIT_OUT, {"p": "lib/%s.txt" % n}, {"mode": "edit", "path": "lib/%s.txt" % n}),
            case("scope", COMMITTED, {"p": "__pycache__/%s.pyc" % n}, {"mode": "add", "path": "__pycache__/%s.pyc" % n}),
            case("scope", SHARED, {"p": "db/migrations/%s.sql" % n}, {"mode": "add", "path": "db/migrations/%s.sql" % n})]


def gen_cases(n):
    """rm_generated_check's six refusals. A file the command writes is listed by Git: a name Git would quote (an untracked
    one with a byte over 127 or a control byte; a changed one with a control byte, core.quotePath=false) or one the
    command's single quotes cannot hold is left out of those cases."""
    gp = "gen/out.txt"
    # merge-generated is PATH<TAB>COMMAND (uak_generated_list drops a path with a tab): such a name is in the command only.
    named = "gen/%s.txt" % n if "\t" not in n else gp
    out = [case("gen", GEN_FAILS, {"gp": named, "cmd": "exit 3 # %s" % n},
                {"gp": named, "cmd": "exit 3 # %s" % n}, prefix=True),
           case("gen", GEN_MOVED, {"gp": gp, "cmd": "printf z > staged.txt && git add staged.txt # %s" % n},
                {"gp": gp, "cmd": "printf z > staged.txt && git add staged.txt # %s" % n})]
    if named != gp:
        out.append(case("gen", GEN_GONE, {"gp": named}, {"gp": named, "cmd": "true"}))
    if "'" in n:
        return out
    if all(32 <= ord(c) < 127 for c in n):
        d = os.path.dirname("%s.txt" % n)
        left = ("mkdir -p '%s' && " % d if d else "") + "printf x > '%s.txt'" % n
        out.append(case("gen", GEN_LEFT, {"gp": gp, "cmd": left, "u": "%s.txt" % n}, {"gp": gp, "cmd": left}))
    if all(ord(c) >= 32 for c in n):
        others = "printf y > '%s.txt'" % n
        differs = "printf new > 'gen/%s.txt'" % n
        out += [case("gen", GEN_OTHERS, {"gp": gp, "cmd": others, "u": "%s.txt" % n},
                     {"gp": gp, "cmd": others, "track": "%s.txt" % n}),
                case("gen", GEN_DIFFERS, {"gp": "gen/%s.txt" % n, "cmd": differs},
                     {"gp": "gen/%s.txt" % n, "cmd": differs, "track": "gen/%s.txt" % n})]
    return out


def genlib_cases(n):
    page = ".uak/bin/lib/%s.html" % n
    syntax = "bash scripts/gen.sh '%s'" % n  # the quotes are shell syntax, whatever the name
    # merge-genlib is PATH<TAB>COMMAND: a generated path with a tab never reaches rm_genlib_scope.
    held = page if "\t" not in n else ".uak/bin/lib/page.html"
    return [case("glscope", GL_EXEMPT, {"gp": held, "p": "e2e/%s.txt" % n}, {"gp": held, "exempt": "e2e/%s.txt" % n}),
            case("glguard", GL_SYNTAX, {"gp": page, "cmd": syntax, "why": SYNTAX_WHY}, {"gp": page, "cmd": syntax}),
            case("glguard", GL_BESIDE, {"gp": page, "p": "scripts/%s.py" % n, "gen": "scripts/gen.sh", "cmd": "bash scripts/gen.sh"},
                 {"gp": page, "cmd": "bash scripts/gen.sh", "changed": "scripts/%s.py" % n})]


def region_cases(n):
    lines = ["tools/%s.sh: the change at line %d of the branch (hunk @@ -%d,1 +%d,1 @@) falls outside every region" % (n, k, k, k)
             for k in range(3, 8)]
    return [case("region", REGION, {"u": " ".join(lines[:4])}, {"out": "\n".join(lines) + "\n"})]


def ci_cases(n):
    base = {"status": "success|1\n", "runs": "completed|success\n", "required": REQUIRED}
    return [case("ci", CI_RED, {"u": "%s (failure)" % n}, dict(base, checks="%s|completed|failure\n" % n + GREEN)),
            case("ci", CI_WAIT, {"u": n}, dict(base, checks="%s|in_progress|\n" % n + GREEN)),
            case("ci", CI_MISSING, {"u": n}, dict(base, checks=GREEN, required=REQUIRED + ", " + n)),
            case("ci", CI_CHECKS_UNREAD, {"u": "an unknown status of check %s: weird" % n}, dict(base, checks="%s|weird|\n" % n)),
            case("ci", CI_CHECKS_UNREAD, {"u": "gh exited 1: boom %s" % n}, dict(base, checks=GREEN, gherr="boom %s\n" % n)),
            case("ci", CI_STATUS_UNREAD, {"u": n}, dict(base, checks=GREEN, status="%s|0\n" % n)),
            case("ci", CI_COUNT_UNREAD, {"u": n}, dict(base, checks=GREEN, status="success|%s\n" % n)),
            case("ci", CI_NO_CHECK, {"u": n}, dict(base, checks="", required=n)),
            case("ci", CI_RUNS_UNREAD, {"u": "a workflow run that is not status|conclusion: %s|x|y" % n},
                 dict(base, checks=GREEN, runs="%s|x|y\n" % n))]


def file_cases(n):
    """Every case of the five functions that show a file name (and a command, and what regions.py printed)."""
    return scope_cases(n) + gen_cases(n) + genlib_cases(n) + region_cases(n)


def check_cases(n):
    """rm_ci_commit's. A "|" in a name cuts the commit status's row in two: no such name there."""
    return [c for c in ci_cases(n) if not ("|" in n and c["template"] == CI_STATUS_UNREAD)]


# ---------------------------------------------------------------- running them
_runs = {}


def run_group(r, group, cases):
    """Writes CASES (label -> case with "awks"), runs the harness once, returns {label: {awk: (rc, reason) or None}}."""
    base = Path(tempfile.mkdtemp(prefix="outside-%s-" % group, dir=str(r.scratch)))
    cdir, outs, work, fakes, stub = (base / x for x in ("cases", "outs", "work", "fakes", "stub"))
    for d in (cdir, outs, work / "tx/tasks", fakes / "real", stub):
        d.mkdir(parents=True)
    (work / "tx/tasks/HACK-001.md").write_text("ID: HACK-001\nState: REVIEW\nPaths: src/app/\n", encoding="utf-8")
    (work / "tx/tasks/HACK-002.md").write_text("ID: HACK-002\nState: CLAIMED\nPaths: src/other/\n", encoding="utf-8")
    (work / "TASKS.md").write_text("# Tasks\n\n## HACK-001 · The task under merge\n- **Paths:** `src/app/`\n\n"
                                   "## HACK-002 · Another task\n- **Paths:** `src/other/`\n", encoding="utf-8")
    (work / "txroot").mkdir()
    (work / "txroot/coord-source").write_text("# Project\nAdditive-Paths: e2e/\n", encoding="utf-8")
    for name, body in FAKE_AWKS.items():
        (fakes / name).mkdir()
        (fakes / name / "awk").write_text(body, encoding="utf-8", newline="\n")
        os.chmod(str(fakes / name / "awk"), 0o755)
    (stub / "gh").write_text(GH_STUB, encoding="utf-8", newline="\n")
    os.chmod(str(stub / "gh"), 0o755)
    for label, c in cases.items():
        d = cdir / label
        d.mkdir()
        files = dict(c["files"], kind=c["kind"], awks=" ".join(c["awks"]))
        for key, value in files.items():
            (d / key).write_bytes(value.encode("utf-8"))
    h = base / "harness.sh"
    h.write_text(HARNESS, encoding="utf-8", newline="\n")
    out = r.run([r.bash, h.as_posix()] + [p.as_posix() for p in (r.package / ".uak/bin", fakes, cdir, outs, work, stub)],
                cwd=base, allowed=None, timeout=600)
    expect(out.returncode == 0, "the harness of %s ran: rc %d %s" % (group, out.returncode, (out.stdout + out.stderr)[-1500:]))
    got = {}
    for label, c in cases.items():
        if (outs / (label + ".unbuildable")).exists():
            expect(os.name == "nt", "%s: the case could not be built on this system (%r)" % (label, c["files"]))
            got[label] = None
            continue
        got[label] = {}
        for k in c["awks"]:
            raw = (outs / ("%s.%s" % (label, k))).read_bytes().decode("utf-8", errors="replace")
            rc, _, reason = raw.partition("\n")
            got[label][k] = (rc, reason)
    return got


def build(r):
    """Every case of every test, by group (one harness run each, the groups side by side). Every dirty name goes through
    every case; the first two (a backtick pair, control bytes) also under the stand-in awks. Every ordinary name goes
    through the cheap cases (rm_region_check, rm_genlib_scope, a new file, a red check), the first three (and "a|b") through
    all of them: what they share is one function, and the time of the Windows job is counted."""
    groups = {}
    nt = os.name == "nt"

    def add(group, tag, names, make, awks):
        for i, (n, posix_only) in enumerate(names):
            if posix_only and nt:
                continue
            for j, c in enumerate(make(i, n)):
                c = dict(c, name=n, tag=tag, awks=awks(i))
                groups.setdefault(group, {})["%s-%s-%02d-%02d" % (c["kind"], tag, i, j)] = c
    fails = lambda i: ["real", "refuse", "leak"] if i < 2 else ["real"]  # noqa: E731
    real = lambda i: ["real"]  # noqa: E731
    full = lambda i, n: i < 3 or "|" in n  # noqa: E731
    add("files-dirty", "d", DIRTY, lambda i, n: file_cases(n), fails)
    add("files-ordinary", "o", ORDINARY, lambda i, n: file_cases(n) if full(i, n) else
        scope_cases(n)[:1] + genlib_cases(n)[:1] + region_cases(n), real)
    add("checks-dirty", "d", DIRTY[:4], lambda i, n: check_cases(n), fails)
    add("checks-ordinary", "o", ORDINARY, lambda i, n: check_cases(n) if full(i, n) else ci_cases(n)[:1], real)
    return groups


def results(r):
    if "all" not in _runs:
        groups = build(r)
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(groups)) as pool:
            futures = {g: pool.submit(run_group, r, g, cases) for g, cases in groups.items()}
            got = {g: f.result() for g, f in futures.items()}
        _runs["all"] = (groups, got)
    return _runs["all"]


def expand(template, units, value):
    text = template
    for key, raw in units.items():
        text = text.replace("{%s}" % key, value(raw))
    return text


def check_group(r, group, tag, awk, value):
    """Each case of GROUP with TAG under AWK: status 1 (a refusal, as on main) and the reason main writes with each unit
    of outside text replaced by value(raw). Returns (cases checked, failures)."""
    groups, got = results(r)
    fails, n = [], 0
    for label, c in sorted(groups[group].items()):
        if c["tag"] != tag or awk not in c["awks"] or got[group][label] is None:
            continue
        n += 1
        rc, reason = got[group][label][awk]
        want = expand(c["template"], c["units"], value)
        ok = reason.startswith(want) if c["prefix"] else reason == want
        if rc != "1" or not ok:
            fails.append("%s (%r, %s awk):\n  got  %s %r\n  want 1 %r%s" % (label, c["name"], awk, rc, reason, want,
                                                                         "…" if c["prefix"] else ""))
        if tag == "d":
            plain = reason[:len(want)] if c["prefix"] else reason
            bad = [b for b in RAW_BITS if b in plain] + (["owned"] if awk != "real" and "owned" in plain else [])
            if bad:
                fails.append("%s (%r, %s awk): the reason holds %r raw: %r" % (label, c["name"], awk, bad, reason))
    return n, fails


def a_file_name_with_a_backtick_pair_marks_nothing(r):
    """File names with a backtick pair (one plain kit command), one backtick, control bytes, a "(log: ", a bidi control or
    a tab: rm_gate_scope (a new file, one another task holds, an edit, a committed build file, a shared resource),
    rm_generated_check (each of its six refusals), rm_genlib_scope, rm_genlib_guard (a command with shell syntax, a file
    beside the generator) and rm_region_check show each one cleaned, in main's sentence."""
    n, fails = check_group(r, "files-dirty", "d", "real", lambda raw: shown(r, raw))
    expect(n >= 30 and not fails, "%d cases; %d failed:\n%s" % (n, len(fails), "\n".join(fails)))
    return "%d reasons: the outside text cleaned, main's sentence around it" % n


def a_check_name_with_a_backtick_pair_marks_nothing(r):
    """The same for rm_ci_commit: a red check, a running one, a required one missing (with other checks, and with none
    yet), an unknown status, gh's error, an unknown commit status or count, a workflow run the kit cannot read, each
    naming a check (or a row) with those characters."""
    n, fails = check_group(r, "checks-dirty", "d", "real", lambda raw: shown(r, raw))
    expect(n >= 14 and not fails, "%d cases; %d failed:\n%s" % (n, len(fails), "\n".join(fails)))
    return "%d reasons of rm_ci_commit: the forge's text cleaned" % n


def an_ordinary_name_gives_mains_reason(r):
    """Names with no backtick, no control byte, no hidden character and no "(log: " (spaces, accents, %, $, brackets, a
    quote, a leading dash, a "|", CJK): every reason of the six functions is main's sentence byte for byte."""
    n1, f1 = check_group(r, "files-ordinary", "o", "real", lambda raw: raw)
    n2, f2 = check_group(r, "checks-ordinary", "o", "real", lambda raw: raw)
    fails = f1 + f2
    expect(n1 >= 45 and n2 >= 25 and not fails, "%d + %d cases; %d failed:\n%s" % (n1, n2, len(fails), "\n".join(fails)))
    return "%d file reasons and %d check reasons: main's bytes" % (n1, n2)


def a_failed_cleaner_shows_no_outside_text(r):
    """Under an awk the cleaner refuses (exit 3) and one that prints its input raw and fails (exit 2): each unit of
    outside text is the fixed sentence, no raw byte of it is shown, and every case still refuses (status 1)."""
    total, fails = 0, []
    for group in ("files-dirty", "checks-dirty"):
        for k in ("refuse", "leak"):
            n, f = check_group(r, group, "d", k, lambda raw, k=k: FIXED[k])
            total += n
            fails += f
    expect(total >= 30 and not fails, "%d cases; %d failed:\n%s" % (total, len(fails), "\n".join(fails)))
    return "%d reasons under a refusing and a leaking awk: the fixed text, the refusal kept" % total


TESTS = [a_file_name_with_a_backtick_pair_marks_nothing, a_check_name_with_a_backtick_pair_marks_nothing,
         an_ordinary_name_gives_mains_reason, a_failed_cleaner_shows_no_outside_text]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-outside-text-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        out = []
        for test in TESTS:
            started = time.monotonic()
            try:
                note = test(runner)
                out.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                out.append((test.__name__, False, str(exc)[:6000]))
    for name, ok, info in out:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in out if ok)
    print("GATE_REASONS_OUTSIDE_TEXT_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(out) else "FAIL", passed,
                                                                       len(out) - passed))
    return 0 if passed == len(out) else 1


if __name__ == "__main__":
    raise SystemExit(main())
