#!/usr/bin/env python3
"""UAK-328: the merge engine's other messages show text from outside the kit through the one cleaner.
Why (follow-ups 98 and 99 of UAK-323, read on main 440a664 on 2026-12-06): UAK-323 put six gate reasons through
rm_reason_text, and these still printed text from outside the kit as it came: the merge train's messages (MERGE_WAIT ...
TRAIN:, TRAIN: candidate ... is red, RM_TRAIN_WHY) print RM_CI_RED, the names of the forge's checks, and what the forge
answered (GH_UNREAD, a refused re-run, the failed lines of a job); rm_ci_required prints GH_UNREAD and gh's stderr;
rm_regenerate and rm_regen_declared print a generated file's name and its command (the candidate's PROJECT.md) and the
files its command left; rm_genlib_claims prints the page's name. And "(log:" was neutralised only with its space, so a
name ENDING in "(log:" that a sentence puts before a space completed the kit's log marker, and both readers (setup.py
LOG_NOTE, dash.html) dropped what followed up to the next ")". Each value is now shown through rm_reason_text (CR and LF
spaces, the kit's one cleaner lib/untrusted.sh, a backtick a quote, then the marker rule: "(log: " without its colon, a
"(log" that only colons follow to the end of the text with a ")" after it, a text that starts "log: " without that
colon), so no value can complete the six bytes "(log: " whatever the kit writes before or after it; the verdicts are
taken on the raw values, as before. A "(log:" followed by anything else is no note and stays, as on main
(test_gate_reasons_way_out pins it). Why the end rule closes the "(log" (review of UAK-328, round 1): it first took the
colons away, and the kit writes ": " after a generated file's name, so a file named gen/z(log: completed the marker.

  train_messages_show_check_names_cleaned    each message of rm_train_ci that names a check (RM_CI_RED, RM_TRAIN_FAILED,
                                             a running check) shows it cleaned, in main's sentence; under a cleaner that
                                             refuses (exit 3) or prints its input raw and fails (exit 2), a fixed text
  forge_answers_are_shown_cleaned            what the forge answered (an unreadable listing, a refused re-run, the failed
                                             lines of a job, rm_ci_required's GH_UNREAD and gh's stderr) shown cleaned
  generated_file_names_and_commands_are_cleaned
                                             every refusal of rm_regenerate and rm_regen_declared, and both of
                                             rm_genlib_claims: the file's name, its command and the files it left cleaned
  a_name_ending_in_the_log_marker_hides_nothing
                                             a name ending in "(log:" put before a space: what the readers show (their
                                             own regular expression, copied here and checked against both) keeps every
                                             word of the sentence; through rm_reason_text, rm_gate_log and the shown
                                             missing command of rm_prepare_candidate
  the_verdicts_are_taken_on_the_raw_values   a check name with a backtick pair, an ESC byte and a trailing "(log:": the
                                             candidate is still red, its failed jobs are run again once, RM_TRAIN_FAILED
                                             is the raw name, a green after the re-run lands, a split and a return keep
                                             their status; a generated file with a backtick pair is regenerated and
                                             recorded by its raw name; the messages show the cleaned name
  ordinary_names_give_mains_messages         names with none of those characters: every message byte for byte main's
                                             sentence (main's sentences, copied here; run with --package on main's kit,
                                             this case passes too: the differential)
  no_value_completes_the_log_marker          the property, on the real engine, at every place the eight regions show
                                             outside text (and the places of other functions that share them), for each
                                             way a value can end or start next to the marker: the message holds "(log: "
                                             only where the kit wrote its own note, and what the readers (setup.py's
                                             LOG_NOTE, imported, and dash.html's expressions, read from the page) show
                                             is the message without that note, the kit's words and the way out kept; and
                                             in the engine's source, what the kit writes right before and after each
                                             cleaned value is a character the rule covers

Each function is called by a harness that sources the engine's libraries, on real Git repositories; the forge is a
stand-in gh, the coordination calls of the train are written down (as test_merge_train.py's CI_HARNESS does). A
stand-in awk first on PATH plays the cleaner's failures and hands every other awk program to the machine's awk; a guard
stops the harness when the awk on PATH is not the one a case asks for (on Windows the folder goes on PATH in its POSIX
form). Names NTFS refuses are left out on Windows."""
import argparse
import concurrent.futures
import importlib.util
import os
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

SHA = "c" * 40
HARNESS = r'''# $1 the engine's .uak/bin, $2 stand-in awks (a dir each; real/ is empty), $3 cases (a dir each), $4 answers, $5 a
# work dir, $6 the dir of the stand-in gh, $7 the generated files the repository template tracks (one a line). Each case
# runs under each awk its file "awks" names: OUT/LABEL.AWK holds the function's status, a newline, then RM_REASON;
# OUT/LABEL.AWK.log what it printed; OUT/LABEL.AWK.extra variables it left (KEY=value lines); OUT/LABEL.AWK.reruns the
# runs the stand-in gh was asked to run again.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/done.sh lib/github.sh; do
  . "$UAK_BIN/$l" || exit 9
done
posix() { cygpath -u "$1" 2>/dev/null || printf '%s' "$1"; }
fakes=$(posix "$2") OUT=$4 W=$5
UAK_TEST_REAL_AWK=$(command -v awk); export UAK_TEST_REAL_AWK
base_path="$(posix "$6"):$PATH"; PATH=$base_path
GIT_AUTHOR_NAME=fixture GIT_AUTHOR_EMAIL=fixture@example.test GIT_COMMITTER_NAME=fixture GIT_COMMITTER_EMAIL=fixture@example.test
export GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL
ID=HACK-001 BASE=main NOW=1003100 TX=$W/tx BACKLOG=$W/TASKS.md RECORD=$W/tx/tasks/HACK-001.md TXROOT=$W/txroot ROOT=$W/root
REMOTE_URL=https://github.com/org/repo.git RM_ENGINE=ci RM_ENGINE_CHECKS=build RM_GATE_PATH= RM_MAIN=$W RM_GATE_PORT=9999
mkdir -p "$TXROOT" "$TX/claims" "$W/txc/claims" && git init -q "$ROOT" || exit 8
printf 'ID: HACK-002\nState: CLAIMED\nPaths: .uak/bin/lib/\n' > "$W/txc/claims/HACK-002.md"
G() { git -c core.autocrlf=false -c core.fileMode=true "$@"; }
under() {
  local label=$1 k= rc=; shift
  for k in $(cat "$CASE/awks"); do
    PATH="$fakes/$k:$base_path"
    if [ "$k" = real ]; then
      case "$(command -v awk)" in "$fakes"/*) printf 'a stand-in awk under real: %s\n' "$(command -v awk)" >&2; exit 6;; esac
    else
      [ "$(command -v awk)" = "$fakes/$k/awk" ] || { printf 'no stand-in awk for %s: %s\n' "$k" "$(command -v awk)" >&2; exit 6; }
    fi
    EXTRA=$OUT/$label.$k.extra MOCK_LOG=$OUT/$label.$k.reruns MOCK=$CASE; : > "$EXTRA"; export MOCK MOCK_LOG
    RM_REASON=; "$@" > "$OUT/$label.$k.log" 2>&1; rc=$?
    PATH=$base_path
    printf '%s\n%s' "$rc" "$RM_REASON" > "$OUT/$label.$k"
  done
}
# The train: rm_train_ci on a candidate the forge has tested (resumed), the coordination calls written down.
train_run() {
  ( rm_coord_update() { printf '%s\n' "$1" >> "$EXTRA.coord"; return 0; }
    rm_train_resave() { printf 'resave\n' >> "$EXTRA.coord"; return 0; }
    rm_train_human() { say "HUMAN | $1"; return 3; }
    rm_base_config() { printf '%s' "$2"; }
    RM_TRAIN_LAND=$(cat "$CASE/land") RM_TRAIN_LAND_COMMIT=$(cat "$CASE/sha") RM_TRAIN_RESUMED=yes RM_TRAIN_BRANCH=uak-train/main-x
    RM_TRAIN_RERUN=$(cat "$CASE/rerun") RM_TRAIN_FAILED=$(cat "$CASE/failedname" 2>/dev/null) RM_TRAIN_STARTED=$(cat "$CASE/started") RM_HELD=no
    RM_TRAIN_WHY= RM_TRAIN_TESTED=
    rm_train_ci; rc=$?
    printf 'RERUN=%s\nFAILED=%s\nTESTED=%s\nWHY=%s\n' "$RM_TRAIN_RERUN" "$RM_TRAIN_FAILED" "$RM_TRAIN_TESTED" "$RM_TRAIN_WHY" > "$EXTRA"
    exit "$rc" )
}
cireq_run() { rm_ci_required org/repo; }
# The repository the regeneration runs in: the base (every generated file of the cases, a secret scan that passes, a
# tracked o-NAME.txt for each name a command may change), the task's commit, the merge staged (as rm_cand_merge leaves it).
RT=$W/template; mkdir -p "$RT/.uak/bin" "$RT/gen" && git init -q "$RT" && printf 'f\n' > "$RT/README.md" &&
  printf '#!/usr/bin/env bash\nexit 0\n' > "$RT/.uak/bin/secret-scan" || exit 8
while IFS= read -r p || [ -n "$p" ]; do
  [ -n "$p" ] || continue
  mkdir -p "$RT/$(dirname "$p")" && printf 'old\n' > "$RT/$p" || exit 7
done < "$7"
G -C "$RT" add -A && G -C "$RT" commit -q -m base && RM_BASE_TIP=$(git -C "$RT" rev-parse HEAD) &&
  G -C "$RT" checkout -q -b task && mkdir -p "$RT/src" && printf 'task\n' > "$RT/src/x.txt" && G -C "$RT" add -A &&
  G -C "$RT" commit -q -m task && RM_REVIEWED_TIP=$(git -C "$RT" rev-parse HEAD) && G -C "$RT" checkout -q --detach "$RM_BASE_TIP" &&
  G -C "$RT" merge -q --no-ff --no-commit "$RM_REVIEWED_TIP" > /dev/null 2>&1 || exit 8
regen_prep() {
  rm -rf "$W/run" "$TXROOT/regen" && cp -R "$RT" "$W/run" || return 9
  RM_BUILD=$W/run ROOT=$W/run UAK_TEST_CLONE=$W/run RM_REGENERATED= RM_REGEN=; export UAK_TEST_CLONE
  if [ -f "$CASE/secs" ]; then printf 'Generated-Seconds: %s\n' "$(cat "$CASE/secs")"; else :; fi > "$TXROOT/merge-engine-project"
  printf '%s\t%s\n' "$(cat "$CASE/gp")" "$(cat "$CASE/cmd")" > "$TXROOT/$1"
  : > "$TXROOT/merge-generated"
}
regen_run() { regen_prep merge-regen || return 9; rm_regenerate; rc=$?; printf 'REGENERATED=%s\n' "$RM_REGENERATED" > "$EXTRA"; return $rc; }
regdecl_run() { regen_prep merge-generated-list || return 9; RM_TREE=$(git -C "$RM_BUILD" write-tree); rm_regen_declared; rc=$?; printf 'REGENERATED=%s\n' "$RM_REGENERATED" > "$EXTRA"; return $rc; }
glclaims_run() { TX=$W/txc rm_genlib_claims "$(cat "$CASE/gp")"; }
# A path normalize_paths refuses: the sentence, whatever made it refuse.
glparse_run() { ( normalize_paths() { return 1; }; rm_genlib_claims "$(cat "$CASE/gp")"; rc=$?; printf '%s' "$RM_REASON" > "$EXTRA.reason"; exit $rc ); rc=$?; RM_REASON=$(cat "$EXTRA.reason"); return $rc; }
# Two values side by side, each through the cleaner (no place of the engine puts two so: the case shows it would hold).
adj_run() { RM_REASON="$(rm_reason_text "$(cat "$CASE/a")")$(rm_reason_text "$(cat "$CASE/b")")"; return 1; }
glscope_run() { printf '%s\n' "$(cat "$CASE/exempt")" > "$TXROOT/merge-exempt"; printf '.uak/bin/lib/page.html\tbash scripts/gen.sh\n' > "$TXROOT/merge-genlib"; rm_genlib_scope; }
# rm_prepare_candidate after a green Verify, the command bash said was missing being the case's.
prep_run() {
  ( rm_cand_merge() { return 0; }; rm_gate_env() { :; }; rm_regen_declared() { return 0; }; rm_smoke_scope() { :; }
    rm_run_smoke() { return 0; }; rm_task_value() { printf 'true\n'; }; rm_run_verify() { return 0; }; rm_gate_stop() { :; }
    rm_verify_missing() { cat "$CASE/missing"; }
    rm_prepare_candidate; rc=$?; printf '%s' "$RM_REASON" > "$EXTRA.reason"; exit $rc ); rc=$?
  RM_REASON=$(cat "$EXTRA.reason"); return $rc
}
for CASE in "$3"/*; do
  label=$(basename "$CASE")
  under "$label" "$(cat "$CASE/kind")_run"
done
'''

# The forge as the train reads it (lib/github.sh): each list ends with `uak-end N T`; the listing of the failed runs
# (GH_Q_FAILED, the query that splits the run's url) is told from the read of the workflow runs by its query. The branch
# is not protected (404) unless the case gives the protection's answer (prot) or gh's error (proterr). No awk here.
GH_STUB = r"""#!/usr/bin/env bash
n() { if [ -s "$1" ]; then wc -l < "$1" | tr -d ' '; else echo 0; fi; }
if [ "$1" = run ]; then
  case "$2" in
    rerun) printf '%s\n' "$3" >> "$MOCK_LOG"; [ ! -f "$MOCK/rerunerr" ] || { cat "$MOCK/rerunerr" >&2; exit 1; }; exit 0;;
    view) [ ! -f "$MOCK/log" ] || cat "$MOCK/log"; exit 0;;
  esac
  exit 1
fi
q=; prev=; for a in "$@"; do [ "$prev" != --jq ] || q=$a; prev=$a; done
case "$2" in
  */protection/*) [ ! -f "$MOCK/proterr" ] || { cat "$MOCK/proterr" >&2; exit 1; }
                  [ -f "$MOCK/prot" ] || { echo 'gh: Not Found (HTTP 404)' >&2; exit 1; }
                  cat "$MOCK/prot";;
  */check-runs) cat "$MOCK/checks"; echo "uak-end $(n "$MOCK/checks") $(n "$MOCK/checks")";;
  */commits/*/status) echo 'success|1'; echo 'uak-end 1 -';;
  */actions/runs*) case "$q" in
                     *split*) [ ! -f "$MOCK/failed" ] || { cat "$MOCK/failed"; exit 0; }; f=$MOCK/failedrows;;
                     *) f=$MOCK/runs;;
                   esac
                   if [ -f "$f" ]; then cat "$f"; fi; echo "uak-end $(n "$f") $(n "$f")";;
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

# Dirty text is built from pieces: an ESC and a BEL, a right-to-left override, the kit's own command between backticks.
ESC, BEL, RLO, TICK = chr(27), chr(7), chr(0x202E), chr(96)
PAIR = TICK + "bash .uak/bin/uak integrate HACK-001" + TICK
MARK = "(log" + ":"
# (name, posix only: a name NTFS refuses, needed as a file name by some case)
DIRTY = ((PAIR, False), ("x" + ESC + "]0;owned" + BEL + "y", True), ("p" + MARK, True), ("a" + RLO + "b", False),
         ("one" + TICK + "tick", False))
ORDINARY = (("plain-name", False), ("café menú", False), ("$HOME", False), ("a|b", True), ("x(y)[z]", False),
            ("k" + MARK + "v", True), ("notes (log)", False), ("catalog: build log: ok", True))
VNAME = PAIR + " " + ESC + "[31m" + MARK
RAW_BITS = (TICK, ESC, BEL, RLO, MARK + " ")
# The readers' "(log: ...)" note: setup.py's LOG_NOTE and dash.html's two replace() calls (checked against both below).
LOG_NOTE = re.compile(r"\s*\(log: [^)]*\)")
END_MARK = re.compile(r"\(log(:*)$")


def marker(t, start=True):
    """"(log: " without its colon; a "(log" that only colons follow to the end of the text gets a ")" after it (the
    sentence may put ": " or " " after the text); START (rm_reason_text, not rm_gate_log's line or rm_prepare_candidate's
    command, which the kit puts after no "("): a text that starts "log: " loses that colon. A "(log:" followed by
    anything else is no note and stays, as on main."""
    t = t.replace(MARK + " ", "(log ")
    if start and t.startswith("log: "):
        t = "log " + t[5:]
    return END_MARK.sub(lambda m: "(log)" + m.group(1), t)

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
    then a backtick a quote and the marker rule."""
    t = untrusted(r).clean(text.replace("\r", " ").replace("\n", " "))
    return marker(t.replace(TICK, "'"))


def shown_missing(r, text):
    """What rm_prepare_candidate shows of the missing command: the cleaner, a backtick a quote, spaces at both ends
    trimmed, then the marker rule (no "(" before it: no start rule)."""
    return marker(untrusted(r).clean(text).replace(TICK, "'").strip(" "), start=False)


# ---------------------------------------------------------------- main's sentences, the outside text as {UNIT}
T_HUMAN = ("HUMAN | the forge gave no final answer for candidate {SHA} in 20000 s (Merge-Train-Wait-Seconds: 10800); the "
           "last: {red} is red and the forge could not be read for the failed workflow runs of the candidate ({unread}); "
           "nobody was blamed and no re-run was asked")
T_RUNNING = ("MERGE_WAIT HACK-001 | TRAIN: candidate {SHA} is red ({red}) while its run is still in progress; when the run "
             "is complete, its failed jobs are asked to run a second time, with no change. Run uak merge HACK-001 again "
             "when the runs have finished.")
WAIT_TAIL = ("Run uak merge HACK-001 again to read them once more (without a final answer for 10800 s, "
             "Merge-Train-Wait-Seconds, the candidate goes to the human queue).")
T_LIST_UNREAD = ("MERGE_WAIT HACK-001 | TRAIN: candidate {SHA} is red ({red}) and the forge could not be read for its failed "
                 "workflow runs ({unread}): nobody was blamed, no re-run was asked and nothing was recorded. " + WAIT_TAIL)
T_STARTED = ("MERGE_WAIT HACK-001 | TRAIN: candidate {SHA} is red ({red}); its failed jobs run again once (run 77 started), "
             "with no change, to tell an unstable job from a real failure. Run uak merge HACK-001 again when they have "
             "finished.")
T_REFUSED = ("MERGE_WAIT HACK-001 | TRAIN: candidate {SHA} is red ({red}) and the forge did not run its failed jobs again "
             "(refused {refused}); nothing was blamed or recorded: run uak merge HACK-001 again to ask once more (without "
             "a final answer for 10800 s, Merge-Train-Wait-Seconds, the candidate goes to the human queue).")
T_DISAGREE = ("MERGE_WAIT HACK-001 | TRAIN: candidate {SHA} is red ({red}) and the forge could not be read for its failed "
              "workflow runs (the listing holds no failed run, and the read of the workflow runs of the same commit counts "
              "1 failed: they disagree): nobody was blamed, no re-run was asked and nothing was recorded. " + WAIT_TAIL)
T_AGAIN = ("MERGE_RETURNED HACK-001 | {red} failed on the forge for candidate {SHA} (and again when run once more): "
           "{lines}. Sent back to its owner; main did not move.")
T_STANDS = ("MERGE_RETURNED HACK-001 | {red} failed on the forge for candidate {SHA} (the forge lists no failed workflow run "
            "of it to run again: the red check is not of a workflow, so the red stands). Sent back to its owner; main did "
            "not move.")
T_SPLIT = ("TRAIN: candidate {SHA} is red on the forge ({red}) and again when run once more; nothing lands. The first half "
           "alone (HACK-001) is the next candidate, then the rest.")
T_UNREAD = ("MERGE_WAIT HACK-001 | TRAIN: the forge could not be read for candidate {SHA} of HACK-001 on uak-train/main-x "
            "(GitHub could not be read for the checks of the tip ({u})): that is no answer, so nobody was blamed and nothing "
            "was recorded. main stays where it is: run uak merge HACK-001 again (without a final answer for 10800 s, "
            "Merge-Train-Wait-Seconds, the candidate goes to the human queue).")
T_WAIT = ("MERGE_WAIT HACK-001 | TRAIN: candidate {SHA} of HACK-001 on uak-train/main-x: Merge-Engine ci: waiting for {u} to "
          "finish on the tip. main stays where it is; a task approved meanwhile waits for the next candidate: run uak merge "
          "HACK-001 again when the runs have finished (without a final answer for 10800 s, Merge-Train-Wait-Seconds, the "
          "candidate goes to the human queue).")
T_TESTED = "TESTED=its runs on the forge, {failed} run a second time after failing once: 1 required check(s) green"
Q_REQ = "Merge-Engine ci: GitHub could not be read for the required status checks of main ({u})"
R_LATE = "Generated file {gp}: conflict with main, and its command ran over 1 s ({cmd})"
R_FAILS = "Generated file {gp}: conflict with main, and its command failed or is missing ({cmd}): "
R_MOVED = "Generated file {gp}: conflict with main, and its command ({cmd}) moved HEAD or staged changes"
R_LEFT = "Generated file {gp}: conflict with main, and its command ({cmd}) left untracked files: {u}"
R_OTHERS = "Generated file {gp}: conflict with main, and its command ({cmd}) changed other files too: {u}"
R_CLONE = "Generated file {gp}: conflict with main, and its command ({cmd}) wrote in the gate's clone: {u}"
R_GONE = ("Generated file {gp}: conflict with main, and after its command ({cmd}) the file is not in the result (a deletion "
          "is the human's)")
R_MODE = "Generated file {gp}: conflict with main, and its command ({cmd}) changed its mode (100755)"
R_WRITE = "Generated file {gp}: could not write the regenerated file into the candidate"
D_LATE = "Generated file {gp}: its command ran over 1 s ({cmd})"
D_FAILS = "Generated file {gp}: its command failed or is missing ({cmd}): "
D_MOVED = "Generated file {gp}: its command ({cmd}) moved HEAD or staged changes"
D_LEFT = "Generated file {gp}: its command ({cmd}) left untracked files: {u}"
D_OTHERS = "Generated file {gp}: its command ({cmd}) changed other files too: {u}"
D_GONE = "Generated file {gp} is not in the merge result (a deletion is the human's)"
D_MODE = "Generated file {gp}: its command ({cmd}) changed its mode (100755)"
C_PARSE = "Generated file {gp}: its path does not parse"
C_HELD = ("Generated file {gp} is under .uak/bin/lib/ and HACK-002, a live claim, holds it in its Paths: the human merges "
          "the PR")
GL_EXEMPT = ("Generated file .uak/bin/lib/page.html is under .uak/bin/lib/: it lands without a human only when every other "
             "file the task changes is inside its Paths, and {p} is not (Additive-Paths or an empty new file). Add {p} to "
             "the Paths, or the human merges the PR")
P_MISSING = ("Verify passed while {m} was missing on this machine: a negated check (! {m} …) passes for any code. "
             "Install {m}, or change Verify to grep -E (uak plan FILE --amend)")
GREEN = "build|completed|success\n"


def case(kind, template, units, files, where="reason", prefix=False):
    """where: "reason" (RM_REASON), "log" (a line of what the function printed) or "extra" (a KEY=value it left)."""
    return {"kind": kind, "template": template, "units": units, "files": files, "where": where, "prefix": prefix}


def train(template, units, n, checks, runs="completed|failure\n", rerun="no", land="HACK-001", started="1003000",
          where="log", **more):
    files = dict(checks=checks, runs=runs, rerun=rerun, land=land, started=started, sha=SHA, **more)
    return case("train", template, units, files, where=where)


def red_of(n):
    return "%s (failure)" % n


def train_red_cases(n):
    """The messages of rm_train_ci that name a red, running or missing check."""
    red = n + "|completed|failure\n" + GREEN
    return [train(T_RUNNING, {"red": red_of(n)}, n, n + "|completed|failure\nbuild|in_progress|\n", runs="in_progress|\n"),
            train(T_STARTED, {"red": red_of(n)}, n, red, failedrows="77|completed|failure\n"),
            train(T_DISAGREE, {"red": red_of(n)}, n, red),
            train(T_STANDS, {"red": red_of(n)}, n, red, runs="completed|success\n"),
            train(T_SPLIT, {"red": red_of(n)}, n, red, rerun="yes", land="HACK-001 HACK-002", failedrows="77|completed|failure\n"),
            train(T_TESTED, {"failed": n.replace("|", ", ")}, n, GREEN, runs="completed|success\n", rerun="yes",
                  failedname=n, where="extra"),
            train(T_UNREAD, {"u": "an unknown status of check %s: weird" % n}, n, n + "|weird|\n" + GREEN),
            train(T_WAIT, {"u": n}, n, n + "|in_progress|\n" + GREEN, runs="completed|success\n")]


def forge_cases(n):
    """What the forge answered, in the train's messages and rm_ci_required's reasons."""
    red = n + "|completed|failure\n" + GREEN
    unread = "a row that is not ID|status|conclusion: %s" % n
    return [train(T_HUMAN, {"red": red_of(n), "unread": unread}, n, red, started="983100", failed=n + "\nuak-end 1 1\n"),
            train(T_LIST_UNREAD, {"red": red_of(n), "unread": unread}, n, red, failed=n + "\nuak-end 1 1\n"),
            train(T_REFUSED, {"red": red_of(n), "refused": "77: HTTP 403: %s" % n}, n, red,
                  failedrows="77|completed|failure\n", rerunerr="HTTP 403: %s\n" % n),
            train(T_AGAIN, {"red": red_of(n), "lines": "error: %s " % n}, n, red, rerun="yes",
                  failedrows="77|completed|failure\n", log="ok\nerror: %s\n" % n),
            case("cireq", Q_REQ, {"u": "an answer cut short, with no final newline: %s" % n}, {"prot": "build\n" + n}),
            case("cireq", Q_REQ, {"u": "HTTP 502: %s" % n}, {"proterr": "HTTP 502: %s\n" % n})]


def printable(n):
    return all(32 <= ord(c) < 127 for c in n)


def gen_cases(n, full=True):
    """rm_regenerate's and rm_regen_declared's refusals. Git quotes a name with a control byte (and, but for
    core.quotePath=false, one beyond ASCII) when it lists it: rm_regen_declared reads only a generated file Git lists as
    it is (the rest it leaves alone), and a file a command leaves is named in the case only when Git lists it as written."""
    gp = "gen/%s.txt" % n
    dgp = gp if printable(n) else "gen/out.txt"
    # rm_regenerate lists what the command changed with core.quotePath=false: a control byte is still quoted, so a file
    # the command deletes or changes the mode of is named so only when it has none.
    rgp = gp if all(ord(c) >= 32 for c in n) else "gen/out.txt"
    out = [case("regen", R_FAILS, {"gp": gp, "cmd": "exit 3 # %s" % n}, {"gp": gp, "cmd": "exit 3 # %s" % n}, prefix=True),
           case("regen", R_GONE, {"gp": rgp, "cmd": "rm -f -- '%s'" % rgp}, {"gp": rgp, "cmd": "rm -f -- '%s'" % rgp}),
           case("regdecl", D_FAILS, {"gp": dgp, "cmd": "exit 3 # %s" % n}, {"gp": dgp, "cmd": "exit 3 # %s" % n}, prefix=True),
           case("regdecl", D_GONE, {"gp": dgp}, {"gp": dgp, "cmd": "rm -f -- '%s'" % dgp})]
    if not full:
        return out
    staged = "printf z > staged.txt && git add staged.txt # %s" % n
    # The clone's index locked by the command: the regenerated file cannot be written into the candidate.
    lock = "touch \"$UAK_TEST_CLONE/.git/index.lock\" # %s" % n
    # The file replaced by an empty directory: it exists, Git adds nothing, and the merge result has no such file.
    hollow = "rm -f -- '%s' && mkdir -- '%s'" % (dgp, dgp)
    out += [case("regen", R_MOVED, {"gp": gp, "cmd": staged}, {"gp": gp, "cmd": staged}),
            case("regdecl", D_MOVED, {"gp": dgp, "cmd": staged}, {"gp": dgp, "cmd": staged}),
            case("regen", R_WRITE, {"gp": gp}, {"gp": gp, "cmd": lock}),
            case("regdecl", D_GONE, {"gp": dgp}, {"gp": dgp, "cmd": hollow})]
    if os.name != "nt":
        out += [case("regen", R_MODE, {"gp": rgp, "cmd": "chmod +x '%s' # %s" % (rgp, n)}, {"gp": rgp, "cmd": "chmod +x '%s' # %s" % (rgp, n)}),
                case("regdecl", D_MODE, {"gp": dgp, "cmd": "chmod +x '%s' # %s" % (dgp, n)}, {"gp": dgp, "cmd": "chmod +x '%s' # %s" % (dgp, n)})]
    if printable(n):
        d = os.path.dirname("%s.txt" % n)
        left = ("mkdir -p '%s' && " % d if d else "") + "printf x > '%s.txt'" % n
        clone = "cd \"$UAK_TEST_CLONE\" && " + ("mkdir -p 'w-%s' && " % d if d else "") + "printf x > 'w-%s.txt'" % n
        out += [case("regen", R_LEFT, {"gp": gp, "cmd": left, "u": "%s.txt" % n}, {"gp": gp, "cmd": left}),
                case("regdecl", D_LEFT, {"gp": dgp, "cmd": left, "u": "%s.txt" % n}, {"gp": dgp, "cmd": left}),
                case("regen", R_CLONE, {"gp": gp, "cmd": clone, "u": "w-%s.txt" % n}, {"gp": gp, "cmd": clone})]
    if all(ord(c) >= 32 for c in n):
        others = "printf y > 'o-%s.txt'" % n
        out += [case("regen", R_OTHERS, {"gp": gp, "cmd": others, "u": "o-%s.txt" % n}, {"gp": gp, "cmd": others}),
                case("regdecl", D_OTHERS, {"gp": dgp, "cmd": others, "u": "o-%s.txt" % n}, {"gp": dgp, "cmd": others})]
    return out


def late_cases(n):
    gp = "gen/%s.txt" % n
    dgp = gp if printable(n) else "gen/out.txt"
    cmd = "sleep 4 # %s" % n
    return [case("regen", R_LATE, {"gp": gp, "cmd": cmd}, {"gp": gp, "cmd": cmd, "secs": "1"}),
            case("regdecl", D_LATE, {"gp": dgp, "cmd": cmd}, {"gp": dgp, "cmd": cmd, "secs": "1"})]


def claims_cases(n):
    return [case("glparse", C_PARSE, {"gp": ".uak/bin/lib/%s.html" % n}, {"gp": ".uak/bin/lib/%s.html" % n}),
            case("glclaims", C_HELD, {"gp": ".uak/bin/lib/%s.html" % n}, {"gp": ".uak/bin/lib/%s.html" % n})]


def file_cases(n, full=True):
    return gen_cases(n, full) + claims_cases(n)


def marker_cases():
    """A name ending in "(log:" that a sentence puts before a space and a later ")": rm_reason_text (rm_genlib_scope's
    exempt file; rm_regen_declared's file gone, a POSIX name), rm_gate_log (a generator's last line) and the missing
    command of rm_prepare_candidate."""
    n = "p" + MARK
    out = [case("glscope", GL_EXEMPT, {"p": "e2e/%s" % n}, {"exempt": "e2e/%s" % n}),
           case("regdecl", D_FAILS + "boom(log): (log: ", {"cmd": "echo 'boom%s'; exit 3" % MARK},
                {"gp": "gen/out.txt", "cmd": "echo 'boom%s'; exit 3" % MARK}, prefix=True),
           case("prep", P_MISSING, {"m": n}, {"missing": n}),
           # Two colons: closed, they stay.
           case("regdecl", D_FAILS + "boom(log):: (log: ", {"cmd": "echo 'boom%s:'; exit 3" % MARK, "gp": "gen/out.txt"},
                {"gp": "gen/out.txt", "cmd": "echo 'boom%s:'; exit 3" % MARK}, prefix=True),
           case("glscope", GL_EXEMPT, {"p": "e2e/q" + MARK + ":"}, {"exempt": "e2e/q" + MARK + ":"}),
           case("prep", P_MISSING, {"m": "q" + MARK + ":"}, {"missing": "q" + MARK + ":"}),
           # And a "(log: " inside the text, as on main.
           case("regdecl", D_FAILS + "boom(log q) (log: ", {"cmd": "echo 'boom%s q)'; exit 3" % MARK, "gp": "gen/out.txt"},
                {"gp": "gen/out.txt", "cmd": "echo 'boom%s q)'; exit 3" % MARK}, prefix=True),
           case("prep", P_MISSING, {"m": "r" + MARK + " s"}, {"missing": "r" + MARK + " s"})]
    out[1]["units"]["gp"] = "gen/out.txt"
    if os.name != "nt":
        out.append(case("regdecl", D_GONE, {"gp": "gen/%s" % n}, {"gp": "gen/%s" % n, "cmd": "rm -f -- 'gen/%s'" % n}))
    return out


def verdict_cases():
    """The verdicts, on a check name with a backtick pair, an ESC byte and a trailing "(log:", and on a generated file
    named with a backtick pair."""
    red = VNAME + "|completed|failure\n" + GREEN
    gp = "gen/%s.txt" % PAIR
    return {"started": train(T_STARTED, {"red": red_of(VNAME)}, VNAME, red, failedrows="77|completed|failure\n"),
            "split": train(T_SPLIT, {"red": red_of(VNAME)}, VNAME, red, rerun="yes", land="HACK-001 HACK-002",
                           failedrows="77|completed|failure\n"),
            "again": train(T_AGAIN, {"red": red_of(VNAME), "lines": "error: x "}, VNAME, red, rerun="yes",
                           failedrows="77|completed|failure\n", log="error: x\n"),
            "green": train(T_TESTED, {"failed": VNAME}, VNAME, GREEN, runs="completed|success\n", rerun="yes",
                           failedname=VNAME, where="extra"),
            "regen": case("regen", "REGENERATED={gp}", {}, {"gp": gp, "cmd": "printf new > '%s'" % gp}, where="extra"),
            "regdecl": case("regdecl", "REGENERATED={gp}", {}, {"gp": gp, "cmd": "printf new > '%s'" % gp}, where="extra")}


# ---------------------------------------------------------------- the property: no value completes the marker
# How a value can end next to the marker (the kit may write ": ", ":", " ", ")", "," or nothing after it): a "(log" with
# no colon, one, two, the marker itself, and "(log:" before a character the cleaner turns into a space or a "?" (a tab,
# a CR, a no-break space, a control byte). And how it can start after a "(" the kit wrote: "log: ", "log:", "log".
END_TAILS = (("bare", "(log"), ("colon", MARK), ("colons", MARK + ":"), ("space", MARK + " "), ("tab", MARK + "\t"),
             ("cr", MARK + "\r"), ("nbsp", MARK + chr(0xA0)), ("ctl", MARK + chr(1)))
HEADS = (("head", "log: c"), ("headcolon", "log:"), ("headbare", "log"))
# The kit's own note: rm_gate_log's " (log: PATH)", PATH the kept log of the gate (no parenthesis in it).
KIT_NOTE = re.compile(r"\s*\(log: [^()]*/uak-out/gate-HACK-001-[a-z]+-1003100\.log\)")


def file_safe(tail):
    """A tail a file name can end in here (Git lists it as it is; NTFS takes no ":" and no final space)."""
    return tail == "(log" or (os.name != "nt" and tail in (MARK, MARK + ":", MARK + " "))


def property_cases():
    """Every place of the eight regions that shows outside text, each value ending (or starting) next to the marker:
    rm_train_ci's messages and rm_ci_required's reasons (the train's builders above, a check name ending or starting
    so), rm_regenerate's and rm_regen_declared's refusals (the file's name before ": " and before " is", the command
    between "(" and ")", the files left at the end, the gate's log line before the kit's note), rm_genlib_claims (the
    name before ": " and " is"), rm_prepare_candidate's missing command; and the cuts: gh's stderr cut at 160 and the
    gate's log line cut at 140, each right after a "(log:"."""
    train, files = [], []
    names = [(k, "c" + t) for k, t in END_TAILS[:5]] + list(HEADS)
    for k, n in names:
        red = train_red_cases(n)
        train += [(k, c) for c in [red[1], red[4], red[5], red[6], red[7]] + forge_cases(n)]
    for k, t in END_TAILS + HEADS:
        head = k.startswith("head")
        gp = "gen/z%s" % t if not head and file_safe(t) else "gen/out.txt"
        cmd = t + "; exit 3" if head else "echo 'boom%s'; exit 3 # c%s" % (t, t)
        units = {"gp": gp, "cmd": cmd}
        files += [(k, case("regdecl", D_FAILS, units, dict(units), prefix=True)),
                  (k, case("regen", R_FAILS, units, dict(units), prefix=True)),
                  (k, case("prep", P_MISSING, {"m": t if head else "c" + t}, {"missing": t if head else "c" + t}))]
        if not head:
            pg = ".uak/bin/lib/c%s" % t
            train.append((k, case("glparse", C_PARSE, {"gp": pg}, {"gp": pg})))
            if k in ("bare", "colon", "colons"):
                train.append((k, case("glclaims", C_HELD, {"gp": pg}, {"gp": pg})))
        if not head and file_safe(t):
            left = "printf x > 'w%s'" % t
            others = "printf y > 'o-c%s'" % t
            files += [(k, case("regdecl", D_LEFT, {"gp": gp, "cmd": left, "u": "w" + t}, {"gp": gp, "cmd": left})),
                      (k, case("regen", R_OTHERS, {"gp": gp, "cmd": others, "u": "o-c" + t}, {"gp": gp, "cmd": others})),
                      (k, case("regdecl", D_GONE, {"gp": gp}, {"gp": gp, "cmd": "rm -f -- '%s'" % gp}))]
    # A cut right after a "(log:" that a space or another character followed: only the rule run after the cut sees
    # the "(log:" the cut leaves at the end ("(log:x" is no note before the cut and stays, as on main).
    for k, after in (("x", "x"), ("sp", " ")):
        cut = "HTTP 502: " + "b" * 145 + MARK + after + "the cut drops this"
        train.append(("cut160" + k, case("cireq", Q_REQ, {"u": cut[:160]}, {"proterr": cut + "\n"})))
        cmd = "echo '%s'; exit 3" % ("b" * 135 + MARK + after + "the cut drops this")
        files.append(("cut140" + k, case("regdecl", D_FAILS, {"gp": "gen/out.txt", "cmd": cmd},
                                         {"gp": "gen/out.txt", "cmd": cmd}, prefix=True)))
    for k, (a, b) in enumerate((("c(log", ": d"), ("c" + MARK, " d"), ("c(log", ":"), ("(", "log: d"))):
        train.append(("adj%d" % k, case("adj", "{a}{b}", {"a": a, "b": b}, {"a": a, "b": b})))
    return train, files


# ---------------------------------------------------------------- running them
_runs = {}


def run_group(r, group, cases):
    """Writes CASES (label -> case with "awks"), runs the harness once, returns {label: {awk: result}}."""
    base = Path(tempfile.mkdtemp(prefix="msg-%s-" % group, dir=str(r.scratch)))
    cdir, outs, work, fakes, stub = (base / x for x in ("cases", "outs", "work", "fakes", "stub"))
    for d in (cdir, outs, work / "tx/tasks", fakes / "real", stub):
        d.mkdir(parents=True)
    (work / "tx/tasks/HACK-001.md").write_text("ID: HACK-001\nState: REVIEW\nPaths: src/app/\n", encoding="utf-8")
    (work / "TASKS.md").write_text("# Tasks\n\n## HACK-001 · The task under merge\n- **Paths:** `src/app/`\n", encoding="utf-8")
    (work / "txroot").mkdir()
    (work / "txroot/coord-source").write_text("# Project\nAdditive-Paths: e2e/\n", encoding="utf-8")
    for name, body in FAKE_AWKS.items():
        (fakes / name).mkdir()
        (fakes / name / "awk").write_text(body, encoding="utf-8", newline="\n")
        os.chmod(str(fakes / name / "awk"), 0o755)
    (stub / "gh").write_text(GH_STUB, encoding="utf-8", newline="\n")
    os.chmod(str(stub / "gh"), 0o755)
    tracked = set()
    for label, c in cases.items():
        d = cdir / label
        d.mkdir()
        files = dict(c["files"], kind=c["kind"], awks=" ".join(c["awks"]))
        for key, value in files.items():
            (d / key).write_bytes(value.encode("utf-8"))
        if c["kind"] in ("regen", "regdecl"):
            tracked.add(c["files"]["gp"])
            tracked.add("gen/out.txt")
            if "o-" in c["files"]["cmd"]:
                tracked.add(re.search(r"'(o-[^']*)'", c["files"]["cmd"]).group(1))
    (base / "tracked").write_bytes("".join(p + "\n" for p in sorted(tracked)).encode("utf-8"))
    h = base / "harness.sh"
    h.write_text(HARNESS, encoding="utf-8", newline="\n")
    out = r.run([r.bash, h.as_posix()] + [p.as_posix() for p in (r.package / ".uak/bin", fakes, cdir, outs, work, stub,
                                                                   base / "tracked")],
                cwd=base, allowed=None, timeout=900)
    expect(out.returncode == 0, "the harness of %s ran: rc %d %s" % (group, out.returncode, (out.stdout + out.stderr)[-1500:]))
    got = {}
    for label, c in cases.items():
        got[label] = {}
        for k in c["awks"]:
            stem = outs / ("%s.%s" % (label, k))
            dec = lambda p: p.read_bytes().decode("utf-8", errors="replace") if p.exists() else ""  # noqa: E731
            rc, _, reason = dec(stem).partition("\n")
            extra = {}
            for line in dec(Path(str(stem) + ".extra")).split("\n"):
                key, eq, value = line.partition("=")
                if eq:
                    extra[key] = value
            got[label][k] = {"rc": rc, "reason": reason, "log": dec(Path(str(stem) + ".log")), "extra": extra,
                             "reruns": dec(Path(str(stem) + ".reruns")).split()}
    return got


def build():
    """Every case of every test, by group (one harness run each, the groups side by side). The dirty names go through
    every message of the train and the forge (the first one also under the two stand-in awks) and the first two through
    every refusal of the generated files; the ordinary names through every case for the first one (for the train and
    the forge also the second and "a|b"), the cheaper ones for the others: what they share is one function, and the
    Windows job is counted."""
    groups = {}
    nt = os.name == "nt"

    def add(group, tag, names, make, awks):
        for i, (n, posix_only) in enumerate(names):
            if posix_only and nt:
                continue
            for j, c in enumerate(make(i, n)):
                c = dict(c, name=n, tag=tag, awks=awks(i, c))
                groups.setdefault(group, {})["%s-%s-%02d-%02d" % (c["kind"], tag, i, j)] = c
    fails = lambda i, c: ["real", "refuse", "leak"] if i == 0 else ["real"]  # noqa: E731
    # A refusal of the regeneration costs a clone and a dozen Git calls: the stand-in awks run on the cheap ones of each
    # function (a failed command, a deleted file, both of rm_genlib_claims), the real awk on all of them.
    cheap = (R_FAILS, R_GONE, D_FAILS, D_GONE, C_PARSE, C_HELD)
    file_fails = lambda i, c: fails(i, c) if c["template"] in cheap else ["real"]  # noqa: E731
    real = lambda i, c: ["real"]  # noqa: E731
    full = lambda i, n: i < 2 or "|" in n  # noqa: E731
    add("train-dirty", "d", DIRTY, lambda i, n: train_red_cases(n), fails)
    add("forge-dirty", "d", DIRTY, lambda i, n: forge_cases(n), fails)
    add("files-dirty", "d", DIRTY, lambda i, n: file_cases(n, full=i < 2) + (late_cases(n) if i == 0 else []), file_fails)
    add("train-ordinary", "o", ORDINARY, lambda i, n: train_red_cases(n) if full(i, n) else train_red_cases(n)[1:3], real)
    add("forge-ordinary", "o", ORDINARY, lambda i, n: forge_cases(n) if full(i, n) else forge_cases(n)[1:2] + forge_cases(n)[4:], real)
    add("files-ordinary", "o", ORDINARY, lambda i, n: file_cases(n, full=i == 0) + (late_cases(n) if i == 0 else []), real)
    for label, c in verdict_cases().items():
        groups.setdefault("special", {})["v-" + label] = dict(c, name=VNAME, tag="v", awks=["real"])
    for j, c in enumerate(marker_cases()):
        groups.setdefault("special", {})["m-%02d" % j] = dict(c, name="p" + MARK, tag="m", awks=["real"])
    train, files = property_cases()
    for group, cs in (("prop-train", train), ("files-prop", files)):
        for j, (k, c) in enumerate(cs):
            groups.setdefault(group, {})["%s-%s-%03d" % (c["kind"], k, j)] = dict(c, name=k, tag="p", awks=["real"])
    return groups


def results(r):
    """Runs every group once, in parts side by side; the generated files' in smaller ones: rm_regen_run waits for the
    command in steps of one second, so those cases mostly sleep."""
    if "all" not in _runs:
        groups = build()
        parts = []
        for g, cases in groups.items():
            items = sorted(cases.items())
            size = 8 if g.startswith("files-") else 14
            parts += [(g, dict(items[k:k + size])) for k in range(0, len(items), size)]
        got = {g: {} for g in groups}
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(parts)) as pool:
            futures = [(g, pool.submit(run_group, r, g, cases)) for g, cases in parts]
            for g, f in futures:
                got[g].update(f.result())
        _runs["all"] = (groups, got)
    return _runs["all"]


def expand(template, units, value):
    text = template.replace("{SHA}", SHA)
    for key, raw in units.items():
        text = text.replace("{%s}" % key, value(raw))
    return text


def seen(c, res):
    """The text the case's message is in, and the message (the whole reason, the printed line that starts like the
    template, or the KEY=value line)."""
    if c["where"] == "reason":
        return res["reason"]
    if c["where"] == "extra":
        key = c["template"].split("=", 1)[0]
        return "%s=%s" % (key, res["extra"].get(key, "<none>"))
    head = c["template"].split("{", 1)[0]
    lines = [l for l in res["log"].split("\n") if l.startswith(head)]
    return lines[0] if len(lines) == 1 else "<%d lines start %r>: %s" % (len(lines), head, res["log"][-600:])


def want_rc(c):
    if c["kind"] != "train":
        return "0" if c["where"] == "extra" else "1"
    t = c["template"]
    return "0" if t == T_TESTED else ("4" if t in (T_AGAIN, T_STANDS, T_SPLIT) else "3")


def check_group(r, group, tag, awk, value, only=None):
    """Each case of GROUP with TAG under AWK (ONLY: a set of kinds or templates to keep): main's status and main's
    sentence with each unit of outside text replaced by value(raw). Returns (cases checked, failures)."""
    groups, got = results(r)
    fails, n = [], 0
    for label, c in sorted(groups[group].items()):
        if c["tag"] != tag or awk not in c["awks"] or (only and not only(c)):
            continue
        n += 1
        res = got[group][label][awk]
        msg = seen(c, res)
        want = expand(c["template"], c["units"], value)
        ok = msg.startswith(want) if c["prefix"] else msg == want
        if res["rc"] != want_rc(c) or not ok:
            fails.append("%s (%r, %s awk):\n  got  %s %r\n  want %s %r%s" % (label, c["name"], awk, res["rc"], msg,
                                                                         want_rc(c), want, "…" if c["prefix"] else ""))
        if tag == "d":
            plain = msg[:len(want)] if c["prefix"] else msg
            bad = [b for b in RAW_BITS if b in plain] + (["owned"] if awk != "real" and "owned" in plain else [])
            if bad:
                fails.append("%s (%r, %s awk): the message holds %r raw: %r" % (label, c["name"], awk, bad, msg))
    return n, fails


def built(r, groups, tag):
    """How many (case, awk) runs this system built for GROUPS with TAG: the names NTFS refuses and the mode cases are
    left out on Windows, so the count depends on the system."""
    every, _ = results(r)
    return sum(len(c["awks"]) for g in groups for c in every[g].values() if c["tag"] == tag)


def settle(total, want, floor, fails):
    """Every case built was checked, at least FLOOR of them (a run that builds nothing never passes: the floors are below
    what Windows builds), and none failed; a failure always says why."""
    why = list(fails)
    if total != want:
        why.insert(0, "%d messages checked of the %d this system built" % (total, want))
    if total < floor:
        why.insert(0, "only %d messages were built and checked on this system; the floor is %d (the harness built too few)"
                   % (total, floor))
    expect(not why, "%d cases; %d failed:\n%s" % (total, len(why), "\n".join(why)))


def dirty_and_failed(r, group, floor, only=None):
    total, fails = 0, []
    n, f = check_group(r, group, "d", "real", lambda raw: shown(r, raw), only)
    total, fails = total + n, fails + f
    for k in ("refuse", "leak"):
        n, f = check_group(r, group, "d", k, lambda raw, k=k: FIXED[k], only)
        total, fails = total + n, fails + f
    settle(total, built(r, [group], "d"), floor, fails)
    return total


def train_messages_show_check_names_cleaned(r):
    """rm_train_ci's messages that name a check (red while running, a re-run started, a red the two reads disagree on,
    a red that stands, a split, the green after a re-run (RM_TRAIN_TESTED), the forge unread, a wait for a running
    check), with a check named with a backtick pair, control bytes, a trailing "(log:", a bidi control, one backtick:
    each shown cleaned in main's sentence; under a refusing and a leaking cleaner, a fixed text and the same status."""
    n = dirty_and_failed(r, "train-dirty", 36)
    return "%d train messages: the check's name cleaned, main's sentence around it" % n


def forge_answers_are_shown_cleaned(r):
    """What the forge answered: the listing of the failed runs unread (at the bound, to the human; before it, a wait),
    a refused re-run, the failed lines of the job sent back with the task, rm_ci_required's GH_UNREAD (an answer cut
    short) and gh's stderr (HTTP 502): each shown cleaned."""
    n = dirty_and_failed(r, "forge-dirty", 28)
    return "%d messages with the forge's answer cleaned" % n


def generated_file_names_and_commands_are_cleaned(r):
    """Every refusal of rm_regenerate (ran over, failed, moved HEAD, left files, changed other files, wrote in the
    clone, deleted the file, changed its mode) and rm_regen_declared (the same but the clone), and both of
    rm_genlib_claims (the path does not parse, another live claim holds it): name, command and files cleaned."""
    n = dirty_and_failed(r, "files-dirty", 40)
    return "%d refusals: the generated file's name, its command and the files it left cleaned" % n


def a_name_ending_in_the_log_marker_hides_nothing(r):
    """A name that ends in "(log:" followed, in the sentence, by a space and later a ")": what the readers show (their
    regular expression, copied here and checked against setup.py and dash.html) keeps every word: through
    rm_reason_text (rm_genlib_scope's exempt file, rm_regen_declared's file gone), rm_gate_log (a generator's last line;
    only the kit's own note goes) and the missing command of rm_prepare_candidate."""
    setup = (r.package / ".uak/bin/lib/setup.py").read_text(encoding="utf-8")
    dash = (r.package / ".uak/bin/lib/dash.html").read_text(encoding="utf-8")
    expect('LOG_NOTE = re.compile(r"\\s*\\(log: [^)]*\\)")' in setup and dash.count(r'.replace(/\s*\(log: [^)]*\)/g, "")') >= 2,
           "the readers' expression is the one copied here")
    groups, got = results(r)
    fails, n = [], 0
    for label, c in sorted(groups["special"].items()):
        if c["tag"] != "m":
            continue
        n += 1
        res = got["special"][label]["real"]
        value = (lambda raw: shown_missing(r, raw)) if c["kind"] == "prep" else (lambda raw: shown(r, raw))
        want = expand(c["template"], c["units"], value)
        msg = res["reason"]
        ok = msg.startswith(want) if c["prefix"] else msg == want
        read = LOG_NOTE.sub("", msg)
        # What the reader leaves: the whole sentence; after rm_gate_log's line only the kit's own note is gone.
        kept = read == msg if not c["prefix"] else read == msg[:msg.rindex(" (log: ")]
        if res["rc"] != "1" or not ok or not kept or MARK + " " in msg[:len(want) - (7 if c["prefix"] else 0)]:
            fails.append("%s (%s):\n  got  %s %r\n  want 1 %r\n  read %r" % (label, c["kind"], res["rc"], msg, want, read))
    settle(n, built(r, ["special"], "m"), 7, fails)
    return "%d sentences with a name ending in the marker: the readers drop nothing of them" % n


def the_verdicts_are_taken_on_the_raw_values(r):
    """A check name with a backtick pair, an ESC byte and a trailing "(log:": red, its failed jobs asked to run again
    once (run 77, status 3, Rerun yes) with RM_TRAIN_FAILED the raw name; red again with two tasks, split (status 4);
    red again alone, sent back (status 4, RM_TRAIN_WHY the message); green after the re-run, it lands (status 0) and
    RM_TRAIN_FAILED stays raw. A generated file named with a backtick pair that its command changes: regenerated and
    recorded (RM_REGENERATED) by its raw name, by rm_regenerate and by rm_regen_declared. Every message shows the
    cleaned name."""
    groups, got = results(r)
    sp = groups["special"]
    res = {k[2:]: got["special"][k]["real"] for k in sp if k.startswith("v-")}
    fails = []
    for k, rs in sorted(res.items()):
        c = sp["v-" + k]
        msg, want = seen(c, rs), expand(c["template"], c["units"], lambda raw: shown(r, raw))
        if c["kind"] in ("regen", "regdecl"):
            want = "REGENERATED=" + c["files"]["gp"]
        if rs["rc"] != want_rc(c) or msg != want:
            fails.append("%s: got %s %r, want %s %r" % (k, rs["rc"], msg, want_rc(c), want))
    st = res["started"]
    if not (st["extra"].get("RERUN") == "yes" and st["extra"].get("FAILED") == VNAME and st["reruns"] == ["77"]):
        fails.append("started: Rerun %r, RM_TRAIN_FAILED %r (want the raw name), runs asked again %r (want 77, once)"
                     % (st["extra"].get("RERUN"), st["extra"].get("FAILED"), st["reruns"]))
    if res["green"]["extra"].get("FAILED") != VNAME:
        fails.append("green: RM_TRAIN_FAILED %r, want the raw name" % res["green"]["extra"].get("FAILED"))
    why = res["again"]["extra"].get("WHY", "")
    line = seen(sp["v-again"], res["again"])
    if not (why and line == "MERGE_RETURNED HACK-001 | %s. Sent back to its owner; main did not move." % why and VNAME not in why):
        fails.append("again: RM_TRAIN_WHY %r is not the message's (%r) cleaned" % (why, line))
    if res["split"]["reruns"] or res["again"]["reruns"]:
        fails.append("a red after the re-run asked another: %r %r" % (res["split"]["reruns"], res["again"]["reruns"]))
    expect(not fails, "\n".join(fails))
    return ("red: run 77 again once, RM_TRAIN_FAILED raw; split and return kept; the green lands; the generated file "
            "recorded by its raw name; every message cleaned")


def ordinary_names_give_mains_messages(r):
    """Names with no backtick, no control byte, no hidden character and no "(log:" (accents, $, a "|", brackets): every
    message of every case above is main's sentence byte for byte."""
    total, fails = 0, []
    for group in ("train-ordinary", "forge-ordinary", "files-ordinary"):
        n, f = check_group(r, group, "o", "real", lambda raw: raw)
        total, fails = total + n, fails + f
    settle(total, built(r, ["train-ordinary", "forge-ordinary", "files-ordinary"], "o"), 70, fails)
    return "%d messages: main's bytes" % total


def log_readers(r):
    """The kit's readers of the "(log: …)" note, as they are: setup.py's LOG_NOTE (the module imported) and every
    expression dash.html's replace() calls drop it with (JavaScript's syntax here is Python's)."""
    spec = importlib.util.spec_from_file_location("uak_msg_setup", str(r.package / ".uak/bin/lib/setup.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    dash = (r.package / ".uak/bin/lib/dash.html").read_text(encoding="utf-8")
    js = [x for x in re.findall(r'\.replace\(/((?:\\/|[^/\n])*)/g, ""\)', dash) if "(log: " in x]
    expect(len(js) >= 2, "dash.html's readers of the note were found: %r" % js)
    return [("setup.py LOG_NOTE", mod.LOG_NOTE)] + [("dash.html /%s/g" % x, re.compile(x)) for x in js]


def next_written(rest):
    """What the kit writes first after a value, REST the line after it: past the "}" that closes ${x:+…}, and
    rm_path_owner's text (" (Paths of ID)" or nothing) as a space."""
    if rest.startswith("}"):
        rest = rest[1:]
    return " " if rest.startswith("$(rm_path_owner ") else rest[:1]


def cleaned_places(text):
    """Each place the engine's source shows a cleaned value: (line, what is written right before, right after). A
    $(rm_reason_text …) call, and each use of a variable a function sets from one (red=$(rm_reason_text …)) in that
    function; rm_prepare_candidate's $shown and rm_gate_log's line are checked by their own lines."""
    out, lines = [], text.split("\n")
    func, assigned = None, {}
    for no, line in enumerate(lines, 1):
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\(\) *\{", line)
        if m:
            func, assigned = m.group(1), {}
        if line.lstrip().startswith("#"):
            continue
        k = 0
        while True:
            a = line.find("$(rm_reason_text ", k)
            if a < 0:
                break
            depth, j = 0, a + 1
            while j < len(line):
                depth += {"(": 1, ")": -1}.get(line[j], 0)
                if depth == 0:
                    break
                j += 1
            before, after = line[a - 1:a], next_written(line[j + 1:])
            v = re.search(r"([A-Za-z_][A-Za-z0-9_]*)=$", line[:a])
            if v and func:
                assigned[v.group(1)] = True
            else:
                out.append((no, before, after))
            k = j
        for var in list(assigned) + (["shown"] if func == "rm_prepare_candidate" else []):
            for m in re.finditer(r"\$\{?%s\b\}?" % var, line):
                out.append((no, line[m.start() - 1:m.start()], next_written(line[m.end():])))
    return out


def no_value_completes_the_log_marker(r):
    """The marker the readers drop up to its ")" is the six bytes "(log: ". At every place of the eight regions (and the
    places of other functions they share) a value ends or starts next to it (END_TAILS, HEADS, two values side by side,
    a cut right after "(log:"): run on the real engine, the message holds "(log: " only where the kit wrote its own
    note (rm_gate_log's, one in a failed command's reason, none elsewhere); each reader (setup.py's LOG_NOTE imported,
    dash.html's expressions) shows the message without that note and nothing less; the kit's words of the sentence,
    the way out included, are in what it shows, in order. And in the source: right before each cleaned value the kit
    writes a space, a "(", a quote, ": " or nothing; right after it a space, ":", ")", ",", ".", ";", a quote or nothing;
    after a "(" only ")" or ",": so the end rule (a "(log" that only colons follow gets a ")") and the start rule (a
    value that starts "log: " loses that colon) leave no way to finish the marker."""
    readers = log_readers(r)
    src = (r.package / ".uak/bin/lib/review-merge.sh").read_text(encoding="utf-8")
    fails = []
    places = cleaned_places(src)
    for no, before, after in places:
        if before not in (" ", "(", '"', "") or after not in (" ", ":", ")", ",", ".", ";", '"', "") or \
                (before == "(" and after not in (")", ",")):
            fails.append("review-merge.sh:%d: a cleaned value between %r and %r" % (no, before, after))
    if "printf ': %s (log: %s)' \"$line\" \"$dst\"" not in src:
        fails.append("rm_gate_log no longer writes its line as ': LINE (log: PATH)'")
    groups, got = results(r)
    n = 0
    for group in ("prop-train", "files-prop"):
        for label, c in sorted(groups[group].items()):
            n += 1
            res = got[group][label]["real"]
            msg = seen(c, res)
            marks = [m.start() for m in re.finditer(re.escape(MARK + " "), msg)]
            kit = [m.start() + m.group(0).index("(") for m in KIT_NOTE.finditer(msg)]
            bare = KIT_NOTE.sub("", msg)
            why = []
            if res["rc"] != want_rc(c):
                why.append("status %s, want %s" % (res["rc"], want_rc(c)))
            if marks != kit or len(kit) != (1 if c["prefix"] else 0):
                why.append("\"(log: \" at %r, the kit's note at %r" % (marks, kit))
            for name, rx in readers:
                if rx.sub("", msg) != bare:
                    why.append("%s shows %r" % (name, rx.sub("", msg)))
            pos = 0
            for part in re.split(r"\{[a-z]+\}", c["template"].replace("{SHA}", SHA)):
                i = bare.find(part, pos) if part else pos
                if i < 0:
                    why.append("the kit's words %r are not shown" % part)
                    break
                pos = i + len(part)
            if why:
                fails.append("%s (%s): %r\n  %s" % (label, c["kind"], msg, "; ".join(why)))
    settle(n, built(r, ["prop-train", "files-prop"], "p"), 110, fails)
    return "%d messages: \"(log: \" only in the kit's own note, every reader drops only it; %d places in the source" % (
        n, len(places))


TESTS = [train_messages_show_check_names_cleaned, forge_answers_are_shown_cleaned,
         generated_file_names_and_commands_are_cleaned, a_name_ending_in_the_log_marker_hides_nothing,
         the_verdicts_are_taken_on_the_raw_values, ordinary_names_give_mains_messages, no_value_completes_the_log_marker]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--only", default="", help="comma-separated test names")
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.only or t.__name__ in args.only.split(",")]
    with tempfile.TemporaryDirectory(prefix="uak-merge-messages-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        out = []
        for test in tests:
            started = time.monotonic()
            try:
                note = test(runner)
                out.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                out.append((test.__name__, False, str(exc)[:8000]))
    for name, ok, info in out:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in out if ok)
    print("MERGE_MESSAGES_OUTSIDE_TEXT_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(out) else "FAIL", passed,
                                                                         len(out) - passed))
    return 0 if passed == len(out) else 1


if __name__ == "__main__":
    raise SystemExit(main())
