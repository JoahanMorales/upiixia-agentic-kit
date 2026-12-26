# done and integrate: the gates at the moment of shipping (UI shots, test-first) and the records they write.
# Sourced by .uak/bin/uak (docs/ARCHITECTURE.md: where to change what). Bash 3.2+, POSIX tools.

# At claim: a task in UI-Paths is told what to open before the first line of UI. Why (frontend audit, Oct 2026):
# product-ui reached agents only when its description happened to match, and DESIGN.md was read by a few.
ui_brief() {
  local ui= r=
  ui=$(coord_source_field UI-Paths -); [ -n "$ui" ] && [ "$ui" != - ] || return 0
  normalize_paths "$ui" > "$TXROOT/ui-paths" 2>/dev/null && normalize_paths "$PATHS" > "$TXROOT/ui-task" 2>/dev/null || return 0
  overlaps "$TXROOT/ui-task" "$TXROOT/ui-paths" || return 0
  r=$(awk -v id="$ID" '/^## / { on = ($2 == id) } on && /Recipe:/ { s = $0; sub(/.*Recipe:[* ]*/, "", s); print s; exit }' "$BACKLOG" 2>/dev/null)
  say "UI TASK: before the first line, read web/DESIGN.md (your row of ## Screens${r:+: $r}), open the locked screen with that recipe in web/public/design-lock/screens/ (Read the PNG), and load the skill product-ui. Build only from web/src/lib/ui."
  if ui_gate --widths; then say "Before done: capture ${UI_WIDTHS// / and } into .uak-shots/$ID/ and run the design-critic subagent; done checks its SHIP verdict."
  else say "Before done: capture the screens into .uak-shots/$ID/ and run the design-critic subagent; done checks its SHIP verdict. $UI_WIDTHS_ERR"; fi
}
# At claim: the task's tests and the red, before the first line of code. Why (v5.10, harness review): the agent heard
# of the test-first gate only when done refused it, one round trip late; a rule reaches agents at the moment it applies.
test_brief() { # [next]: only where the gate is on (next keeps its 15-line budget)
  local policy= names= t=
  case "$(rm_task_value Test-First)" in no*|No*|off*) return 0;; esac
  policy=$(coord_source_field Test-First warn); t=$(rm_task_value Type)
  case "$t" in bug*|Bug*|fix*) [ "$policy" = no ] || policy=yes;; esac
  [ "$policy" != no ] || return 0
  [ "${1:-}" != next ] || [ "$policy" = yes ] || return 0
  names=$(rm_task_value Tests)
  case "$names" in ''|-|none|None)
    local rule="done warns if you skip the red"
    case "$policy" in yes|required) rule="done requires a red";; esac
    say "TEST FIRST: $ID names no tests and $rule. Write one test that fails on its assertion, then run bash .uak/bin/uak red $ID. If nothing can fail first, explain why with done $ID ... --no-red \"why\"."
    return 0;;
  esac
  say "TEST FIRST: write the tests $names (their names are the spec), the stub (signature, wrong value), then bash .uak/bin/uak red $ID: it must fail on its assertion; then implement until Verify is green. Never change an existing test to pass: done refuses it (skill test-first)."
}
# A task that writes where screens live (UI-Paths in PROJECT.md) ships with what someone saw: screenshots at 1280 and
# 390 wide and the design critic's verdict on this commit, in <worktree>/.uak-shots/ID/ (git-ignored). Why
# (Hacktoberfest): approvals said "UI not walked in browser" and "no 390x844 screenshot", the critic ran on a few PRs,
# and ten screens shipped as copies of one template.
# The widths come from UI-Widths in PROJECT.md (UAK-257; default "1280, 390"): an iPhone-only app asks for 390, a desktop tool
# for 1280. `ui_gate --widths` only reads them: UI_WIDTHS ("1280 390"), UI_WIDTHS_SET (yes when the key is there) and, with
# status 1, UI_WIDTHS_ERR when the value is not 1 to 6 whole numbers from 200 to 4000.
ui_gate() {
  local ui= d= f= missing= short= raw= raw_ok= tok= w= seen= shotwords=
  if [ "${1:-}" = --widths ]; then
    UI_WIDTHS="1280 390" UI_WIDTHS_SET= UI_WIDTHS_ERR=; raw=
    if [ -f "$TXROOT/coord-source" ]; then CFG=@absent@; uak_cfg_scan UI-Widths < "$TXROOT/coord-source"; raw=$CFG; fi
    [ "$raw" != @absent@ ] || return 0
    UI_WIDTHS_SET=yes; UI_WIDTHS=
    tok=${raw// /}; case ",$tok," in *,,*) tok=x;; esac  # an empty entry ("390,,1280") is a typo, not a list
    case "$tok$raw" in *[!0-9,\ ]*) raw_ok=no;; *) raw_ok=yes;; esac  # nothing a glob or a word split could turn into something else
    for tok in $([ "$raw_ok" = yes ] && printf '%s\n' "$raw" | tr ',' ' '); do
      case "$tok" in ""|*[!0-9]*) UI_WIDTHS=; break;; esac
      w=${tok#"${tok%%[!0]*}"}
      if [ -z "$w" ] || [ "${#w}" -gt 4 ] || [ "$w" -lt 200 ] || [ "$w" -gt 4000 ]; then UI_WIDTHS=; break; fi
      case " $seen " in *" $w "*) continue;; esac
      seen="$seen $w"; UI_WIDTHS="${UI_WIDTHS:+$UI_WIDTHS }$w"
    done
    if [ -z "$UI_WIDTHS" ] || [ "$(printf '%s\n' $UI_WIDTHS | wc -l)" -gt 6 ]; then
      UI_WIDTHS="1280 390"
      # UI-Widths comes from the project's base. Only its display is cleaned, after validation.
      raw=$( . "${UAK_BIN:-${BASH_SOURCE[0]%/lib/*}}/lib/untrusted.sh" && printf '%s' "$raw" | uak_clean 80 ) || raw='[value not shown]'
      UI_WIDTHS_ERR="UI-Widths in .uak/PROJECT.md is \"$raw\": it must be 1 to 6 widths in px, whole numbers from 200 to 4000, comma-separated (default: 1280, 390; an iPhone-only app: 390)."
      return 1
    fi
    return 0
  fi
  ui=$(coord_source_field UI-Paths -); [ -n "$ui" ] && [ "$ui" != - ] || return 0
  normalize_paths "$ui" > "$TXROOT/ui-paths" 2>/dev/null || return 0
  normalize_paths "$(rm_task_value Paths)" > "$TXROOT/ui-task" 2>/dev/null || return 0
  overlaps "$TXROOT/ui-task" "$TXROOT/ui-paths" || return 0
  if [ -n "$NO_UI_TEXT" ]; then EVIDENCE="$EVIDENCE · no visible change: $NO_UI_TEXT"; return 0; fi
  ui_gate --widths || UAK_CODE=invalid-option conflict "$UI_WIDTHS_ERR"
  d="$2/.uak-shots/$ID"; short=$(printf '%s' "$1" | cut -c 1-7)
  # 1280.png / 390.png, or exactly one <screen>-1280.png / <screen>-390.png. Why (DevDay hackathon, 2026-11-08): the critic
  # approved landing-1280.png and voz-1280.png and done refused twice for the exact name; two candidates stay ambiguous.
  for f in $UI_WIDTHS; do
    [ ! -s "$d/$f.png" ] || continue
    cand=; ncand=0
    for c in "$d"/*-"$f".png; do [ -s "$c" ] || continue; cand="$cand ${c##*/}"; ncand=$((ncand + 1)); done
    [ "$ncand" -eq 1 ] && continue
    if [ "$ncand" -gt 1 ]; then
      UAK_CODE=ui-shots-missing conflict "$ID has several $f shots in .uak-shots/$ID/:$cand and no $f.png. Which is the main screen? Save it as $f.png (copy it) and run done again."
    fi
    missing="$missing $f.png"
  done
  if [ -n "$UI_WIDTHS_SET" ]; then
    case "$UI_WIDTHS" in
      *' '*) shotwords=${UI_WIDTHS% *}; shotwords="${shotwords// /, } and ${UI_WIDTHS##* }";;
      *) shotwords=$UI_WIDTHS;;
    esac
    shotwords="at $shotwords px wide (the widths of UI-Widths in .uak/PROJECT.md)"
  else shotwords="at 1280x720 and 390x844"; fi
  [ -s "$d/critic.txt" ] || missing="$missing critic.txt"
  [ -z "$missing" ] || UAK_CODE=ui-shots-missing conflict "$ID writes UI ($ui): it ships with what was seen. Missing in .uak-shots/$ID/:$missing. Capture the screens it changed $shotwords there (skill webapp-testing), then run the design-critic subagent on them: it writes critic.txt. design-critic not in your Agent tool list? Give any subagent the prompt file .claude/agents/design-critic.md, writing the same critic.txt (VERDICT: SHIP|FIX <sha7> on line 1). No visible change? done $ID ... --no-ui \"why\"."
  grep -q '^VERDICT: SHIP' "$d/critic.txt" ||
    UAK_CODE=critic-fix conflict "The design critic said FIX for $ID ($(grep -m 1 '^VERDICT' "$d/critic.txt" 2>/dev/null)). Fix its P1s (.uak-shots/$ID/critic.txt), capture again and rerun it."
  grep -q "$short" "$d/critic.txt" || critic_covers_tip "$1" "$2" "$d/critic.txt" ||
    UAK_CODE=critic-stale conflict "critic.txt in .uak-shots/$ID/ is about another commit; this one is $short. Capture again and rerun design-critic on it. design-critic not in your Agent tool list? Give any subagent the prompt file .claude/agents/design-critic.md, writing the same critic.txt (VERDICT: SHIP|FIX <sha7> on line 1)."
}
# A critique of commit A holds at commit B when A..B touches no UI path (the paths that make done ask for shots).
# Why (private sprint, v6.4.0): "critic.txt is about another commit" x3 in one night after docs and test commits.
# Nor does what a merge of the base brought (UAK-451: the critic's commit against the tip counted other tasks' screens).
# A changed file counts when the tip differs both from origin/BASE and from the merge base of the two (the base may have
# moved on since the merge), or when the task had already changed it at A (so dropping that change for the base's content
# counts too). Without origin/BASE or a merge base, every changed file counts.
# UAK-482: the base is the remote's own ref (a local branch or a tag may be called origin/main too), and the names are read
# with -z and compared whole: one name that Git quotes made every critique stale. When the name or the value of UI-Paths
# holds a character normalize_paths treats specially, its reading of both sides must say "outside" too: a critique asked
# again is the cheap mistake. "Outside" is as normalize_paths reads the value: an entry it misreads is misread for every name
# alike. A name with a new line is judged by its first line.
# $1 tip, $2 worktree, $3 critic.txt; uses $TXROOT/ui-paths and $ui (the value of UI-Paths) from ui_gate, its caller.
critic_covers_tip() {
  local tok= full= files= mb= seen= f= odd= all= base="refs/remotes/${REMOTE:-origin}/$BASE"
  local names="diff --no-renames --name-only -z"
  # One name a line: NUL ends the line and a new line in a name is \033. The characters normalize_paths reads as syntax or
  # trims (tab, VT, FF, CR, space # ( ) * , : ? [ \ ] ` { }) become control characters, in the UI paths too.
  local from='\011\013\014\015\040\043\050\051\052\054\072\077\133\134\135\140\173\175'
  local to='\002\004\005\006\007\010\016\017\020\021\022\023\024\025\026\027\030\031'
  case "${ui:-}" in *[\#\(\)\*,:\?\[\\\]\{\}]*|*$'\t'*) all=1;; esac
  for tok in $(sed -n 's/^VERDICT: [A-Z]* *\([0-9a-f][0-9a-f]*\).*/\1/p' "$3" | head -n 1); do
    [ "${#tok}" -ge 7 ] || continue
    full=$(git -C "$2" rev-parse -q --verify "$tok^{commit}" 2>/dev/null) || continue
    git -C "$2" merge-base --is-ancestor "$full" "$1" 2>/dev/null || continue
    git -C "$2" $names "$full" "$1" -- > "$TXROOT/ui-now.z" 2>/dev/null || continue
    # A name that already holds one of those control characters could be taken for another one: stale, as Git quotes it.
    odd=$(LC_ALL=C tr -dc '\001-\010\016-\037\177' < "$TXROOT/ui-now.z") && [ -z "$odd" ] || continue
    files=$(LC_ALL=C tr "\n\000$from" "\033\n$to" < "$TXROOT/ui-now.z") || continue
    if mb=$(git -C "$2" merge-base "$1" "$base" 2>/dev/null) && seen=$(git -C "$2" merge-base "$full" "$base" 2>/dev/null) &&
      git -C "$2" $names "$mb" "$1" -- > "$TXROOT/ui-own.z" 2>/dev/null &&
      git -C "$2" $names "$base" "$1" -- > "$TXROOT/ui-vs-base.z" 2>/dev/null &&
      git -C "$2" $names "$seen" "$full" -- > "$TXROOT/ui-seen.z" 2>/dev/null; then
      for f in ui-own ui-vs-base ui-seen; do LC_ALL=C tr "\n\000$from" "\033\n$to" < "$TXROOT/$f.z" > "$TXROOT/$f" || continue 2; done
      files=$(printf '%s\n' "$files" | awk 'f == 1 { own[$0] = 1; next } f == 2 { vs[$0] = 1; next } f == 3 { seen[$0] = 1; next }
        ($0 in seen) || (($0 in own) && ($0 in vs))' f=1 "$TXROOT/ui-own" f=2 "$TXROOT/ui-vs-base" f=3 "$TXROOT/ui-seen" f=4 -) || continue
    fi
    [ -n "$files" ] || return 0
    normalize_paths "$files" > "$TXROOT/ui-changed" 2>/dev/null || continue
    cut -f 1 "$TXROOT/ui-paths" > "$TXROOT/ui-parsed" && LC_ALL=C tr "$from" "$to" < "$TXROOT/ui-parsed" > "$TXROOT/ui-whole" || continue
    # The names normalize_paths reads as written (a space alone, \007, is no reason), added to the same two lists. One that
    # Git quotes for more than a quote or a letter (tab, CR, a backslash) is stale.
    odd=$(printf '%s\n' "$files" | awk -v all="$all" '{ special = /[\002-\006\010-\031]/ }
      special && /[\002-\006\025\033]/ { exit 2 }
      (special || all) && !/^\033/ { sub(/\033.*/, "/\033"); print }') || continue
    if [ -n "$odd" ]; then
      odd=$(printf '%s\n' "$odd" | LC_ALL=C tr "$to" "$from") && normalize_paths "$odd" > "$TXROOT/ui-odd" 2>/dev/null &&
        cut -f 1 "$TXROOT/ui-odd" >> "$TXROOT/ui-changed" && cat "$TXROOT/ui-parsed" >> "$TXROOT/ui-whole" || continue
    fi
    # Inside a UI path, or a parent of one (a submodule); a failing awk (2) is no "outside".
    awk 'f == 1 { ui[++n] = $0; next }
      { p = $0; cutat = index(p, "\033"); if (cutat) p = substr(p, 1, cutat - 1)
        for (i = 1; i <= n; i++) if (p == "." || ui[i] == "." || p == ui[i] || index(p, ui[i] "/") == 1 || (!cutat && index(ui[i], p "/") == 1)) { hit = 1; exit } }
      END { exit hit }' f=1 "$TXROOT/ui-whole" f=2 "$TXROOT/ui-changed" && return 0
  done
  return 1
}
# Tests only grow, a task's named tests exist, and its test failed before its code. Why (v5.10, test-first): agents
# optimize toward green; stuck on red they edit the assertion, add a skip or delete the test, and a test written after
# the code passes by construction. Each rule is a check here, not a line of prose (lib/tests.sh).
test_gate() { # $1 tip, $2 worktree
  local range= findings= policy= f= names= missing= red= sha= reason= ttype= fails= warns= allowed= count= why=
  [ -d "$2" ] || return 0
  range="refs/remotes/${REMOTE:-origin}/$BASE...$1"  # the full ref: a tag may be called origin/main too (UAK-482)
  # Silence is an answer only from a reading that came to its end (UAK-489): `why` is what kept it from that. A human's
  # `allow --tests` allows a change that was read, so it is looked at after.
  if ! tf_findings "$2" "$range" "$TXROOT" > "$TXROOT/tf-findings" 2> "$TXROOT/tf-err"; then why="the reading failed"
  else
    IFS= read -r count 2>/dev/null < "$TXROOT/tf-read"
    case "$count" in ''|*[!0-9]*) why="the reading left no count of files";; esac
  fi
  [ -n "$why" ] || fails=$(grep '^FAIL' "$TXROOT/tf-findings") || [ $? -eq 1 ] || why="grep failed on the findings"
  [ -n "$why" ] || warns=$(grep '^WARN' "$TXROOT/tf-findings") || [ $? -eq 1 ] || why="grep failed on the findings"
  if [ -z "$why" ] && [ -n "$fails" ] && [ -f "$TX/backlog/TEST-CHANGES.md" ]; then
    allowed=$(grep "^- $ID |" "$TX/backlog/TEST-CHANGES.md") || [ $? -eq 1 ] || why="grep failed on TEST-CHANGES.md"
  fi
  # rm_task_value answers with the same silence for an awk that failed and for a task that names no test, so the backlog is
  # asked here first, by its status.
  if [ -f "${BACKLOG:-}" ] && typeset -f task_field >/dev/null 2>&1; then
    names=$(task_field Tests) || why=${why:-"awk failed on the Tests: line of $ID"}
  fi
  [ -n "$names" ] || [ -n "$why" ] || names=$(rm_task_value Tests)
  case "$names" in ''|-|none|None) names=;; esac
  if [ -z "$why" ] && [ -n "$names" ] && { [ -z "$fails" ] || [ -n "$allowed" ]; }; then
    missing=$(tf_missing_names "$2" "$range" "$names" "$TXROOT" 2> "$TXROOT/tf-err") || why="the reading failed"
  fi
  if [ -n "$why" ]; then
    while IFS= read -r f; do case "$f" in 'UNREAD: '*) why=${f#UNREAD: }; break;; esac; done < "$TXROOT/tf-err"
    UAK_CODE=tests-unread conflict "The test files of $ID could not be checked ($why), so done does not say that they only grew. Nothing was written. Run it again; if it fails again: git fetch, and look at git, grep and awk on this machine."
  fi
  # What was read is said here once. The lines under the refusal's text are in no region of this file (its text starts at
  # column 0), so they stay as they were and find nothing more to read: no finding, and the names in TF_KNOWN.
  local TF_KNOWN="$missing"
  if [ -n "$warns" ] && { [ -z "$fails" ] || [ -n "$allowed" ]; }; then
    findings=$(printf '%s\n' "$warns" | head -n 3 | sed 's/^WARN /WARN: /') && [ -n "$findings" ] || findings=$warns
    printf '%s\n' "$findings" >&2
    : > "$TXROOT/tf-findings"
  fi
  # Refused here, on what was read: the lines below read the Tests: line again, and an empty answer there passes.
  if [ -n "$missing" ]; then
    missing=$(printf '%s\n' "$missing" | head -n 5 | tr '\n' ',' | sed 's/,$//; s/,/, /g')
    UAK_CODE=tests-missing conflict "$ID names tests the branch does not add: $missing. They are the task's spec: write each one (its name in the test), see it fail (uak red $ID), then implement."
  fi
  if [ -n "$fails" ]; then
    if [ -n "$allowed" ]; then
      EVIDENCE="$EVIDENCE · existing tests changed with a human's approval ($(printf '%s\n' "$allowed" | head -n 1 | cut -d '|' -f 3 | tr -d ' '))"
    else
      findings=$(printf '%s\n' "$fails" | head -n 4 | sed 's/^FAIL /  /')
      UAK_CODE=tests-weakened conflict "Tests only grow on $ID: an existing test is a spec, not a suggestion.
$findings
Restore them and fix the code. If a test is wrong, do not change it: uak msg human \"$ID · file:test · why it is wrong\"; a human allows it with UAK_HUMAN=NAME bash .uak/bin/uak allow $ID --tests --reason TEXT."
    fi
  fi
  grep '^WARN' "$TXROOT/tf-findings" | head -n 3 | sed 's/^WARN /WARN: /' >&2
  names=$(rm_task_value Tests)
  case "$names" in ''|-|none|None) ;; *)
    missing=$(tf_missing_names "$2" "$range" "$names" | head -n 5 | tr '\n' ',' | sed 's/,$//; s/,/, /g')
    [ -z "$missing" ] || UAK_CODE=tests-missing conflict "$ID names tests the branch does not add: $missing. They are the task's spec: write each one (its name in the test), see it fail (uak red $ID), then implement.";;
  esac
  policy=$(coord_source_field Test-First warn)
  ttype=$(rm_task_value Type)
  case "$ttype" in bug*|Bug*|fix*) [ "$policy" = no ] || policy=yes;; esac
  case "$(rm_task_value Test-First)" in no*|No*|off*) policy=no;; esac
  [ "$policy" != no ] || return 0
  if [ -n "$NO_RED_TEXT" ]; then EVIDENCE="$EVIDENCE · no red: $NO_RED_TEXT"; return 0; fi
  red="$(git -C "$2" rev-parse --absolute-git-dir 2>/dev/null)/uak-red/$ID.txt"
  sha=$(sed -n 's/^SHA: //p' "$red" 2>/dev/null | head -n 1)
  if [ -n "$sha" ] && git -C "$2" merge-base --is-ancestor "$sha" "$1" 2>/dev/null; then
    reason=$(sed -n 's/^Reason: //p' "$red" | head -n 1 | cut -c 1-120)
    EVIDENCE="$EVIDENCE · red at $(printf '%s' "$sha" | cut -c 1-7): $reason"
    return 0
  fi
  f="No red recorded for $ID$([ -z "$sha" ] || printf ' on this branch'): with the test written and the code not yet, run bash .uak/bin/uak red $ID (it must fail on its assertion). Nothing a test can show first (docs, config, styling)? done $ID ... --no-red \"why\"."
  case "$ttype" in bug*|Bug*|fix*) f="$f A bug starts with the test that reproduces it.";; esac
  case "$policy" in yes|required) UAK_CODE=red-missing conflict "$f";; *) say "WARN: $f" >&2;; esac
}
# What landed on the base with the approved commit SHA and nobody read, for integrate_name_landed; run in a subshell ($(…)), as it
# reads the history as it is (no graft, no replace ref, no list of cut commits of the caller: UAK-358). The rule, in sets:
# - READ: SHA and every commit under it (its tree against the base it was made on is what the reviewer saw), and everything the base
#   had before the first commit of its own line that contains the work: M^1. A clean merge of the base brings only that.
# - THE TASK'S SIDE: the branch's own line over SHA (the line of first parents that goes through SHA, off the base's own line), all of
#   its tip when that landed, and whatever those commits merged. What is there and is not READ is unread. A commit of that line is
#   another task's (a task built on this one, a train started on this commit) only when words say so: the merge that brought the
#   line, then the commit's own subject; only an id of the backlog or of claims counts. When nothing says so, it is this task's.
#   Where SHA is on the base's own line (a fast-forward) every branch cut there looks the same, so there only this task's id tells.
# - THE ROAD: the merges by which the work reached the base (into a train, that train into another, into the base; of any number of
#   parents) and the merges on the task's side. Each must be what Git makes of its parents by itself; else a person changed it.
# - SHA is not on the base (squash, cherry-pick, rebase, amended): the commits that first gave a file of SHA the content it has
#   there are the landing. A file in one of them that SHA never touched is unread, and so is another commit there whose subject begins
#   with this task's id. Their road is asked too.
# Not told: a commit somebody makes by itself on a train or on the base that is not on the task's line (it is the train's), and a
# late commit whose own subject names another task, brought by a merge that names none.
# Prints a line each: "squash" (SHA is not on the base), "parts" (the tip landed apart from SHA, or was pushed as the base), "U COMMIT"
# (unread), "L COMMIT" and "H COMMIT" (a merge a person changed: on the task's side, on the road), "X COMMIT" (a squash with more), and
# "end", without which nothing is proven.
# Why (review of UAK-501, 2026-12-26): the first form asked about ONE merge commit. A task landed by a train was unreviewed for main's
# own commits, and a late commit in a train, in a merge of three parents or in a second merge was credited.
integrate_landing() { # APPROVED_SHA TIP
  local sha=$1 tip=$2 base=refs/uak/base f="$TXROOT/landing" pr= only= skip= rc=0 kind= c= what= who= one=
  export GIT_NO_REPLACE_OBJECTS=1 GIT_GRAFT_FILE="$TXROOT/no-grafts"; unset GIT_SHALLOW_FILE
  # Does Git make the tree $1 of the parents $2…, by itself? Asked as rm_clean_merge_tree does, and when that says no (a Git before
  # 2.38 reads whole files only there, and it takes two parents) the merge is made again, in an empty repository of its own over the
  # same objects: no config of the person (a hook, a filter, a signature asked for); the project's .gitattributes are read, for merge=union.
  remade() {
    local want=$1 w= got=; shift
    # Its status counts too: a newer Git prints the tree of a conflict, with the marks in the files, and fails.
    if [ "$#" -eq 2 ] && got=$(rm_clean_merge_tree "$1" "$2") && [ "$got" = "$want" ]; then return 0; fi
    w=$(mktemp -d "$TXROOT/again.XXXXXX") || return 1
    ( unset GIT_CONFIG_GLOBAL GIT_CONFIG_SYSTEM GIT_CONFIG_PARAMETERS GIT_CONFIG_COUNT
      export HOME="$w" XDG_CONFIG_HOME="$w" GIT_CONFIG_NOSYSTEM=1 GIT_AUTHOR_NAME=uak GIT_AUTHOR_EMAIL=uak@invalid GIT_COMMITTER_NAME=uak GIT_COMMITTER_EMAIL=uak@invalid
      git init -q --template= "$w" && mkdir -p "$w/.git/info" && export GIT_OBJECT_DIRECTORY="$TX/.git/objects" || exit 1
      git -C "$w" cat-file blob "$1:.gitattributes" > "$w/.git/info/attributes"
      [ ! -s "$TX/.git/shallow" ] || cp "$TX/.git/shallow" "$w/.git/shallow" || exit 1
      git -C "$w" update-ref HEAD "$1" && git -C "$w" read-tree HEAD && shift &&
        git -C "$w" merge -q --no-commit --no-ff --allow-unrelated-histories "$@" < /dev/null && [ "$(git -C "$w" write-tree)" = "$want" ]
    ) > /dev/null 2>&1
  }
  pr=$(printf '%s' "$PR_URL" | sed -n 's#.*/pull/\([0-9][0-9]*\).*#\1#p')
  { for one in "$TX"/tasks/*.md; do one=${one##*/}; printf '%s\n' "${one%.md}"; done; [ ! -f "${BACKLOG:-}" ] || awk '/^## / { print $2 }' "$BACKLOG"; } > "$f-ids"
  # first(): whose a subject is, by the first id in it (a PR number when it has none); others(): does it name another task?
  who="$MERGE_NAMES_AWK"'
    function first(l,   i, k, w) { k = split(tolower(l), w, /[^0-9a-z-]+/)
      for (i = 1; i <= k; i++) { if (w[i] == tolower(id)) return "this"; if (w[i] in known) return "other" }
      return names(l, id, pr) ? "this" : "" }
    function others(l,   i, k, w) { k = split(tolower(l), w, /[^0-9a-z-]+/)
      for (i = 1; i <= k; i++) if (w[i] != tolower(id) && (w[i] in known)) return 1
      return 0 }'
  git -C "$TX" log --topo-order --no-show-signature --format='%H%x09%h%x09%P%x09%s' "$base" --not "$sha" > "$f-log" || return 1
  # A commit whose parents this clone does not have hides what it descends from.
  [ ! -s "$TX/.git/shallow" ] || { cut -f 1 "$f-log" | grep -qxFf "$TX/.git/shallow"; [ "$?" -eq 1 ]; } || return 1
  git -C "$TX" merge-base --is-ancestor "$sha" "$base" || rc=$?
  case "$rc" in
    0) # The branch was moved to the base after its merge ("merge on GitHub, then pull main"): its tip says nothing more.
      [ "$sha" = "$tip" ] || ! rm_main_merges_only "$sha" "$tip" || skip=1;;
    1) printf 'squash\n'
      c=$(git -C "$TX" merge-base "$base" "$sha") || { printf 'end\n'; return 0; }
      { sed 's/^/i/' "$f-ids" &&
        git -C "$TX" -c core.quotePath=true diff --raw --no-abbrev --no-renames --no-ext-diff --ignore-submodules=none "$c" "$sha" | sed 's/^/w/' &&
        git -C "$TX" -c core.quotePath=true log --no-merges --no-renames --no-show-signature --ignore-submodules=none --root --name-only --format= "$sha" --not "$base" | sed 's/^/p/' &&
        git -C "$TX" -c core.quotePath=true log --topo-order --reverse --no-merges --raw --no-abbrev --no-renames --no-show-signature --ignore-submodules=none --root \
          --format='c%H%x09%h %s' "$base" --not "$sha" && printf 'c\n'; } > "$f-files" || return 1
      awk -F '\t' -v id="$ID" -v pr="$pr" "$who"'
        function told(   brings, more, late, i, p, mine) {
          for (i = 1; i <= np; i++) { p = path[i]
            if (!(p in own)) more = 1
            else if ((p in want) && ver[i] == want[p] && !(p in got)) { got[p]; brings++ }
            else if ((p in got) && ver[i] != want[p]) late = 1 }
          mine = names(sub1, id, pr)
          if (brings && (mine || brings == nw || !others(sub1))) { print "R " sha; if (more) print "X " sub1 }
          else if ((more || late) && first(sub1) == "this" && sub1 !~ /^[0-9a-f]+ Revert "/) print "U " sub1 }
        { k = substr($0, 1, 1) }
        k == "i" { known[tolower(substr($0, 2))]; next }
        k == "p" { if (length($0) > 1) own[substr($0, 2)]; next }
        k == "w" { split($1, r, " "); own[$2]; want[$2] = r[2] " " r[4]; nw++; next }
        k == "c" { if (sha != "") told(); sha = substr($1, 2); sub1 = substr($0, length($1) + 2); np = 0; next }
        k == ":" { split($1, r, " "); path[++np] = $2; ver[np] = r[2] " " r[4] }' "$f-files" > "$f-found" || return 1
      while read -r kind what; do
        if [ "$kind" = R ]; then only="$only $what"; else printf '%s %s\n' "$kind" "$what"; fi
      done < "$f-found";;
    *) return 1;;
  esac
  awk -F '\t' -v s="$sha" -v t="$tip" -v skip="$skip" -v only="$only" -v squash="$rc" -v id="$ID" -v pr="$pr" "$who"'
    # below: X and what descends from it. above(): X and what it descends from, as far as SHA. road[1..nr]: the merges by which X
    # reached the base, the one on its own line first; at each, the line of the parent that holds X is followed down.
    function down(x,   i, j, m, p) { split("", below); below[x]
      for (i = n; i > 0; i--) { m = split(pa[ord[i]], p, " "); for (j = 1; j <= m; j++) if (p[j] in below) below[ord[i]] } }
    function above(x, set,   i, j, m, p) { split("", set); set[x]
      for (i = 1; i <= n; i++) if (ord[i] in set) { m = split(pa[ord[i]], p, " "); for (j = 1; j <= m; j++) set[p[j]] } }
    function route(x,   c, h, j, m, p) { down(x); nr = 0; h = ord[1]
      while (h != "") { c = h; while (c != x && (p1[c] in below)) c = p1[c]
        if (c == x) return
        road[++nr] = c; m = split(pa[c], p, " "); h = ""
        for (j = 2; j <= m; j++) if (p[j] == x || (h == "" && (p[j] in below))) h = p[j] } }
    function asked(   j) { for (j = 1; j <= nr; j++) if (!(road[j] in ask)) ask[road[j]] = "H" }
    function before() { split("", had); if (nr) above(p1[road[1]], had) }
    function take(set,   i, c) { for (i = 1; i <= n; i++) { c = ord[i]
      if ((c in set) && !(c in had)) { if (np[c] < 2) unread[c]; else ask[c] = "L" } } }
    FILENAME == ARGV[1] { known[tolower($1)]; next }
    { ord[++n] = $1; pa[$1] = $3; np[$1] = split($3, q, " "); p1[$1] = q[1]
      text[$1] = $2 " " substr($0, length($1) + length($2) + length($3) + 4); seen[$1] }
    END {
      for (c = ord[1]; c in seen; c = p1[c]) line[c]
      if (c == s) line[s]
      if (squash) { m = split(only, x, " "); for (i = 1; i <= m; i++) { route(x[i]); asked() } }
      else if (n) {
        route(s); asked(); first1 = nr ? road[1] : ""
        if (t != s && (t in seen) && !(skip && (t in line) && !(s in line))) {
          route(t); asked(); before(); above(t, set); take(set)
          if ((s in line) || (t in line) || road[1] != first1) print "parts" }
        for (i = n; i > 0; i--) { c = ord[i]; if (!(c in line) && (p1[c] == s || (p1[c] in mine))) { mine[c]; inner[p1[c]] } }
        for (i = 1; i <= n; i++) { h = ord[i]; if (!(h in mine) || (h in inner)) continue
          route(h); before(); any = 0; m = text[road[nr]]; a = names(m, id, pr); b = others(m)
          for (c = h; c != s; c = p1[c]) {
            k = (a && !b) ? "this" : first(text[c]); if (k == "") k = (b && !a) || (s in line) ? "other" : "this"
            if (k != "this") continue
            any = 1; split("", set); set[c]; if (np[c] > 1) { m = split(pa[c], x, " "); for (j = 2; j <= m; j++) { above(x[j], more); for (k in more) set[k] } }
            take(set) }
          if (any) asked() }
        if (s in line) for (i = 1; i <= n; i++) { c = ord[i]; if ((c in line) && np[c] < 2 && first(text[c]) == "this") unread[c] } }
      for (i = 1; i <= n; i++) { c = ord[i]
        if (c in unread) print "U " text[c]
        else if (c in ask) print ask[c] " " c " " pa[c] }
      print "end" }' "$f-ids" "$f-log" > "$f-sets" || return 1
  while read -r kind c what; do
    case "$kind" in
      U) printf 'U %s %s\n' "$c" "$what";;
      L|H) remade "$(git -C "$TX" rev-parse "$c^{tree}")" $what || printf '%s %s\n' "$kind" "$(git -C "$TX" log -1 --no-show-signature --format='%h %s' "$c")";;
      *) printf '%s\n' "$kind";;
    esac
  done < "$f-sets"
}
# What landed with the approved commit and nobody read (integrate_landing), told (say) and kept for the event (INT_UNREVIEWED).
# INT_CARRIED=yes: the base got the approved commit and clean merges of the base, nothing else, squashed or not. A tip that landed
# apart from the approved commit, or that was pushed as the base, or a squash of a tip with more merges, gets the answer of
# integrate_name_unreviewed (UAK-358), which names all of it.
# Why (review of UAK-358, 2026-12-24): a change by hand inside the merge commit, and commits pushed after `done` whose branch
# was deleted, reached main under the approval of an older commit and nobody was told.
integrate_name_landed() { # APPROVED_SHA TIP
  local kind= what= named= n=0 hand= more= side= apart= squash= whole=
  INT_UNREVIEWED= INT_CARRIED=
  while read -r kind what; do
    case "$kind" in
      squash) squash=yes;; parts) apart=yes;; end) whole=yes;;
      U) n=$((n + 1)); named="$named${named:+; }$what";;
      X) more="$more${more:+; }$what";;
      L|H) hand="$hand${hand:+; }$what"; [ "$kind" = H ] || side=yes;;
    esac
  done <<< "$(integrate_landing "$1" "$2")"
  if [ "$n" -gt 0 ]; then
    INT_UNREVIEWED="$n commit$([ "$n" -eq 1 ] || printf 's') after the approved SHA $([ "$n" -eq 1 ] && printf 'is' || printf 'are') on $BASE without a review: $named"
    say "NOTE integrate $ID: $INT_UNREVIEWED"
  elif [ -z "$whole" ]; then
    integrate_name_unreviewed "$1" "$2"; INT_CARRIED=
    say "NOTE integrate $ID: Git could not tell everything that reached $BASE with the approved commit, so nothing is credited"; return 0
  elif [ -n "$apart" ] || { [ -n "$squash" ] && [ "$1" != "$2" ]; }; then integrate_name_unreviewed "$1" "$2"; INT_CARRIED=
  elif [ -n "$side" ]; then say "NOTE integrate $ID: every commit after the approved SHA came from $BASE, but nothing proves that the merges hold nothing else."
  elif [ -z "$hand$more" ]; then INT_CARRIED=yes; fi
  if [ -n "$hand" ]; then
    hand="in the history of $BASE and not what Git makes of its parents by itself (a change by hand or a conflict somebody resolved), so nobody reviewed that part: $hand"
    INT_UNREVIEWED="$INT_UNREVIEWED${INT_UNREVIEWED:+. }$hand"; say "NOTE integrate $ID: $hand"
  fi
  if [ -n "$more" ]; then
    more="on $BASE in one commit with files that the approved commit does not have, so nobody reviewed them: $more"
    INT_UNREVIEWED="$INT_UNREVIEWED${INT_UNREVIEWED:+. }$more"; say "NOTE integrate $ID: $more"
  fi
}
# approval_check for work the base has already. Read against that base, any branch merged into the task's after the approval
# looks like a merge of the base, so what landed is asked too (integrate_landing), squashed or not: more than the approved commit
# and merges of the base is the row "an approval of an older SHA" of PROTOCOL.md. In gh mode GitHub's approval names the tip.
# Why (review of UAK-358, 2026-12-24): a task approved, then another branch merged into it, then landed with a merge commit,
# was recorded with its reviewer and no Unreviewed.
integrate_approval() { # TIP
  local sha= got=
  approval_check "$1" "$PR_URL" || return 1
  [ "$RM_REVIEW_MODE" = claims ] || return 0
  sha=$(field "$TX/reviews/$ID.md" SHA)
  if git -C "$TX" merge-base --is-ancestor "$1" refs/uak/base; then
    integrate_name_landed "$sha" "$1" > /dev/null
    [ "$INT_CARRIED" != yes ] || return 0
  else # integrated_check compares the tree; here only what came besides it is asked
    got=$(integrate_landing "$sha" "$1")
    printf '%s\n' "$got" | grep -q '^[ULHX] ' || [ "${got##*$'\n'}" != end ] || return 0
  fi
  RM_REASON="The history of $BASE does not show that only the approved commit of $ID and merges of $BASE landed, and nobody reviewed the rest (uak integrate $ID names it and records the task)"; return 1
}
# integrate: an agent records a merged PR of a task in REVIEW whose merged tip has a valid approval (the proof is
# verifiable), and the record credits that reviewer (Reviewer). With no valid approval of the merged tip nobody is
# recorded as its reviewer (UAK-287): the record says Approval: none (or REVIEWER@SHA of an older approval),
# Integrated-Outside: yes, Unreviewed: yes and Recorded-By, and where a human's word replaces the review or the owner it
# is a human's (integrate_human_only) with --reason in every mode. A no-op (MUTATE_NOOP) when the task is already
# INTEGRATED. Work that reached main outside the gate (squash, a PR merged after more commits, base merges in the
# branch, equivalent content, a task never claimed) is recorded with Integrated-Outside: yes when its own diff is on main
# (integrated_outside_check); the normal proof is tried first and `uak merge` is untouched.
# Why (deus-ex-machina, 2026-11-09): 11 integrate refusals and 6 of 23 integrated while the product had shipped. Why
# UAK-287 (review of UAK-260, 2026-12-03): a human's record of a merge nobody approved said `Reviewer: human:NAME`, and a
# later reader could not tell "someone reviewed this" from "someone let it through".
integrate_normal() { # TIP: the approval and the proof of the reviewed content; INT_WHY says what failed
  INT_WHY= INT_ASKS_HUMAN= INT_APPROVED= INT_PROVED=
  # INT_APPROVED: the tip has a valid approval, so a line naming the commit credits its reviewer (UAK-260).
  if integrate_approval "$1"; then INT_APPROVED=yes; else
    # INT_ASKS_HUMAN: INT_WHY ends with the human's line, which integrate_mutate completes when it refuses (UAK-260).
    INT_WHY="$RM_REASON. Approve the merged SHA first: uak review $ID --sha ${1:-SHA} --verdict approve. A human merged it? That human records it: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate $ID --reason \"…\""; INT_ASKS_HUMAN=yes
    # A human's word is no review (UAK-287): the proof below is still read for the human, and a proved merge is recorded
    # unreviewed (INT_PROVED, integrate_mutate), never as the human's review. An agent stops here, as before.
    integrate_human_only || return 1
    # A human merge over a reject that still covers this code is a decision: it says why, it is logged, and the
    # rejecter hears it. Why (Hacktoberfest): a task rejected for files outside its Paths was merged on GitHub a
    # minute later and recorded as human-approved; the reject stayed on record and nobody was told.
    if rm_standing_reject; then
      [ -n "$WHY_TEXT" ] || conflict "$RM_REJECTER rejected this code of $ID. A human who merged it anyway records why: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate $ID --reason \"why the reject does not apply\""
      [ -f "$TX/DECISIONS.md" ] || printf "# DECISIONS\n" > "$TX/DECISIONS.md"
      printf '%s\n' "- $NOW | $ID | merged by $HUMAN over the reject of $RM_REJECTER | Why: $(one_line "$WHY_TEXT")" >> "$TX/DECISIONS.md"
      msg_append "agent:$RM_REJECTER,task:$ID" info "$ID" "$ID was merged by $HUMAN over your reject at ${1%"${1#???????}"}: $(one_line "$WHY_TEXT")"
      INT_DEC=reject
    fi
  fi
  if [ -n "$MERGE_COMMIT" ]; then
    merged=$(git -C "$TX" rev-parse --verify "$MERGE_COMMIT^{commit}" 2>/dev/null) || conflict "COMMIT not in the remote history of $BASE."
  elif [ "$RM_REVIEW_MODE" = gh ] && [ -n "$RM_GH_MERGE" ]; then merged=$RM_GH_MERGE
  else merged=$(git -C "$TX" rev-parse refs/uak/base); fi
  integrated_check "$1" "$merged" || { INT_WHY="$RM_REASON (squash merge: pass --integrated COMMIT)"; return 1; }
  [ "$INT_APPROVED" = yes ] || { INT_PROVED=$merged; return 1; }
}
# The commit on the base that brought this task's tip in, for the Merge-Commit field. Sets MERGE_REC (a full SHA, or
# "unknown") and MERGE_WHY. Ancestry: the earliest first-parent commit of the base that contains the tip (found by
# bisection: containment only grows along the chain); it is the task's when it is the tip itself or a merge with the tip as
# a parent, else the first commit from there on whose subject names the task (its ID or its PR number): another task's
# merge that carried this tip along does not count. Not an ancestor (squash, rebase): the first commit since the fork whose
# tree is the tip's, else the first single-parent commit whose subject names the task. Never the base's tip by default.
# Why (review of UAK-117, 2026-11-21): UAK-030 and UAK-013 recorded another task's merge, so metrics stopped trusting it.
# Does the subject on stdin name this task (its ID, as a whole word) or its PR number (#N)?
MERGE_NAMES_AWK='
  function names(l, id, pr,   t, i, k, a, b, s) {
    t = tolower(l); i = tolower(id); k = index(t, i); s = 0
    while (k > 0) { a = substr(t, k + length(i), 1); b = k > 1 ? substr(t, k - 1, 1) : " "
      if (a !~ /[0-9a-z-]/ && b !~ /[0-9a-z-]/) s = 1
      t = substr(t, k + 1); k = index(t, i) }
    if (pr != "" && (l ~ ("#" pr "[^0-9]") || l ~ ("#" pr "$"))) s = 1
    return s }'
merge_names_task() { # ID PR_NUMBER
  awk -v id="$1" -v pr="$2" "$MERGE_NAMES_AWK"'
    { if (names($0, id, pr)) f = 1 }
    END { exit !f }'
}
find_merge_commit() { # TIP
  local tip=$1 base=refs/uak/base chain= lo= hi= mid= n= c= p= pr= ttree= sub=
  MERGE_REC=unknown MERGE_WHY=
  pr=$(printf '%s' "$PR_URL" | sed -n 's#.*/pull/\([0-9][0-9]*\).*#\1#p')
  git -C "$TX" cat-file -e "$tip^{commit}" 2>/dev/null || { MERGE_WHY="the task tip is not in the repository"; return 0; }
  if git -C "$TX" merge-base --is-ancestor "$tip" "$base"; then
    chain=$TXROOT/merge-chain
    git -C "$TX" log --first-parent --format='%H %s' "$base" > "$chain" 2>/dev/null
    n=$(wc -l < "$chain" | tr -d ' ')
    # Line 1 is the base's tip, line n the oldest. The largest line whose commit still contains the tip is the earliest one.
    lo=1 hi=$n
    git -C "$TX" merge-base --is-ancestor "$tip" "$(sed -n 1p "$chain" | cut -d' ' -f1)" || { MERGE_WHY="the tip is not in the first-parent history of $BASE"; return 0; }
    while [ "$lo" -lt "$hi" ]; do
      mid=$(( (lo + hi + 1) / 2 ))
      if git -C "$TX" merge-base --is-ancestor "$tip" "$(sed -n "${mid}p" "$chain" | cut -d' ' -f1)"; then lo=$mid; else hi=$((mid - 1)); fi
    done
    c=$(sed -n "${lo}p" "$chain" | cut -d' ' -f1)
    if [ "$c" = "$tip" ]; then MERGE_REC=$c; return 0; fi
    for p in $(git -C "$TX" rev-list --parents -n 1 "$c" | cut -d' ' -f3-); do
      [ "$p" != "$tip" ] || { MERGE_REC=$c; return 0; }
    done
    while [ "$lo" -ge 1 ]; do
      if sed -n "${lo}p" "$chain" | cut -d' ' -f2- | merge_names_task "$ID" "$pr"; then MERGE_REC=$(sed -n "${lo}p" "$chain" | cut -d' ' -f1); return 0; fi
      lo=$((lo - 1))
    done
    MERGE_WHY="no merge of $ID on $BASE: the first commit with this tip is another task's merge and none names $ID"; return 0
  fi
  # Not an ancestor: a squash or a rebase. One git log from the base back to the fork point (--not tip), oldest first; awk
  # compares the trees and the subjects in that one pass (a process per commit made 2000 commits cost 1995 calls, 45 s).
  # The first single-parent commit with the tip's own tree, else the first non-root commit (a merge too) that names the task.
  # No cap: the walk is bounded by BASE --not TIP, and a window of the newest commits would pick the wrong "first" one.
  local res= bytree= byname= seen=
  ttree=$(git -C "$TX" rev-parse "$tip^{tree}" 2>/dev/null)
  res=$(git -C "$TX" log --first-parent --reverse --format='%H %T %P%x09%s' "$base" --not "$tip" 2>/dev/null | awk -v tt="$ttree" -v id="$ID" -v pr="$pr" "$MERGE_NAMES_AWK"'
    { n = split(substr($0, 1, index($0, "\t") - 1), a, " "); if (n < 3) next
      if (t == "" && n == 3 && a[2] == tt) t = a[1]
      if (m == "" && names(substr($0, index($0, "\t") + 1), id, pr)) m = a[1] }
    END { print t "," m "," NR }')
  IFS=, read -r bytree byname seen <<EOF_MERGE
$res
EOF_MERGE
  if [ -n "$bytree" ]; then MERGE_REC=$bytree; return 0; fi
  if [ -n "$byname" ]; then MERGE_REC=$byname; return 0; fi
  MERGE_WHY="the tip is not in the history of $BASE (squash or rebase) and no commit has its tree or names $ID"
  return 0
}
# A task nobody claimed (or whose claim never reached REVIEW) gets its record here, from the backlog and the branch
# feat/<id> by the kit's own naming; the claim, if any, is released below with the rest.
integrate_new_record() {
  local pri= paths=
  load_task; pri=$PRIORITY; paths=$PATHS
  WL="worklog/WL-$NOW-$AGENT-$ID-$(basename "$TXROOT").md"
  BRANCH=feat/$(printf '%s' "$ID" | tr '[:upper:]' '[:lower:]')
  {
    printf '# %s\n' "$ID"
    printf '%s\n' "ID: $ID" "State: AVAILABLE" "Owner: $AGENT" "Branch: $BRANCH" "Worktree: -" "Worklog: $WL" "Priority: $pri" \
      "Paths: $(one_line "$paths")" "Depends: $(one_line "$DEPENDS")" "Verify: $(one_line "$VERIFY")" "Lease-Until: 0" "Updated: $NOW" \
      "Next: recorded outside the gate" "PR: -" "Evidence: -"
  } > "$RECORD"
  DONE_TEXT="Recorded by integrate; the work reached $BASE outside the gate"; DECISION_TEXT="Integrated-Outside"
  WHY_TEXT="The task's own diff is on $BASE"; FAILS_TEXT="-"; COMMANDS_TEXT="-"; NEXT_TEXT="Integrated"
  set_summary
}
# Commits after the approved SHA that are ALREADY on the base: unreviewed code in main. Named (say + the event), never refused:
# it is there already. Sets INT_UNREVIEWED.
# The base's own commits, merged into the branch after the approval, are left out only on proof (UAK-358), and INT_CARRIED=yes
# says that nothing else follows the approval: AGENTS.md 4.7, merging main needs no new review. The proof, or every commit is
# named as before (a squash, a rebase, a branch pushed as the base or landed in parts, a git error):
# - a merge M of two parents brought the tip, its second; the base before it is M^1. Never the base as it is now;
# - from the approved SHA to the tip the branch's own line has only its commits and merges of commits of M^1's own line, and
#   nothing else in between descends from the approved SHA (the task's later work that reached the base by a side branch);
# - no commit the base brought names the task (that work again, cherry-picked or squashed).
#   One that somebody put on the base by itself and that does not name the task counts as the base's.
# INT_CARRIED needs too that the own line has only merges, and that each, and M, is what Git makes of its parents again.
# The proof reads the history as it is, with no graft, replace ref or list of cut commits of the caller (as
# integrated_outside_check, UAK-491), in a subshell so that nothing else reads another history than before.
# Why (v6.13, 2026-12-04): commits of another task, approved, that came with a merge of main were recorded as unreviewed.
integrate_name_unreviewed() { # APPROVED_SHA TIP
  local sha=$1 tip=$2 n=0 line= sub= c= p1= p2= more= last= before= brought= clean=yes told= rc=0 f="$TXROOT/unreviewed"
  INT_UNREVIEWED= INT_CARRIED=
  git -C "$TX" merge-base --is-ancestor "$sha" "$tip" 2>/dev/null || return 0
  ( export GIT_NO_REPLACE_OBJECTS=1 GIT_GRAFT_FILE="$TXROOT/no-grafts"; unset GIT_SHALLOW_FILE
    while [ "$sha" != "$tip" ]; do # once: a break is "no proof"
      find_merge_commit "$tip"
      read -r c before p2 more <<< "$(git -C "$TX" rev-list --parents -n 1 "$MERGE_REC" 2>/dev/null)"
      [ "$p2" = "$tip" ] && [ -z "$more" ] && [ -n "$(git -C "$TX" rev-list -n 1 "$tip" --not "$before")" ] || break
      # A commit whose parents this clone does not have (the transaction's own clone is cut, on claims) hides what it descends from.
      git -C "$TX" rev-list "$sha..$tip" > "$f-all" || break
      [ ! -s "$TX/.git/shallow" ] || { grep -qxFf "$TX/.git/shallow" "$f-all"; [ "$?" -eq 1 ]; } || break
      git -C "$TX" rev-list --first-parent "$before" > "$f-base" && git -C "$TX" rev-list --first-parent --parents "$sha..$tip" > "$f-own" || break
      while read -r c p1 p2 more; do
        last=$p1
        [ -n "$p2" ] || { clean=; continue; }
        [ -z "$more" ] && grep -qxF "$p2" "$f-base" || { last=; break; }
        brought="$brought $p2"
        [ -n "$clean" ] && line=$(rm_clean_merge_tree "$p1" "$p2") && [ -n "$line" ] && [ "$line" = "$(git -C "$TX" rev-parse "$c^{tree}")" ] || clean=
      done < "$f-own"
      [ "$last" = "$sha" ] && [ -n "$brought" ] || break
      [ "$(git -C "$TX" rev-list --count --ancestry-path "$sha..$tip")" = "$(wc -l < "$f-own" | tr -d ' ')" ] || break
      git -C "$TX" log --no-show-signature --format=%B $brought --not "$sha" > "$f-said" || break
      LC_ALL=C merge_names_task "$ID" "$(printf '%s' "$PR_URL" | sed -n 's#.*/pull/\([0-9][0-9]*\).*#\1#p')" < "$f-said" || rc=$?
      [ "$rc" -eq 1 ] || break
      [ -n "$clean" ] && line=$(rm_clean_merge_tree "$before" "$tip") && [ -n "$line" ] && [ "$line" = "$(git -C "$TX" rev-parse "$MERGE_REC^{tree}")" ] || clean=no
      line=$(git -C "$TX" log --no-show-signature --first-parent --no-merges --format='%h %s' "$sha..$tip") && printf '%s\n' "$clean" "$line"
      break
    done
  ) > "$f-told" # nothing: no proof; else yes or no (INT_CARRIED), then the commits of the task's own
  read -r told < "$f-told"
  [ "$told" != yes ] || INT_CARRIED=yes
  while IFS=' ' read -r line sub; do
    [ -n "$line" ] && { [ -n "$told" ] || git -C "$TX" merge-base --is-ancestor "$line" refs/uak/base; } || continue
    n=$((n + 1)); INT_UNREVIEWED="$INT_UNREVIEWED${INT_UNREVIEWED:+; }$line $sub"
  done < <(if [ -n "$told" ]; then sed 1d "$f-told"; else git -C "$TX" log --no-merges --format='%h %s' "$sha..$tip"; fi)
  [ -z "$told" ] || [ -n "$INT_CARRIED" ] || [ "$n" -gt 0 ] ||
    say "NOTE integrate $ID: every commit after the approved SHA came from $BASE, but nothing proves that the merges hold nothing else."
  if [ "$n" -gt 0 ]; then
    INT_UNREVIEWED="$n commit$([ "$n" -eq 1 ] || printf 's') after the approved SHA $([ "$n" -eq 1 ] && printf 'is' || printf 'are') on $BASE without a review: $INT_UNREVIEWED"
    say "NOTE integrate $ID: $INT_UNREVIEWED"
  fi
}
# The approved SHA is already on the base and the branch has commits after it (a reviewer's nit, a review note): the
# approval covers the SHA, so that is what is recorded, and the later commits are named. Only a valid approval of THAT
# SHA counts (the full approval_check, claims mode), the SHA must be on the task branch and be task work. UAK-092.
# Why (UpiixSol, Nov 2026): "UPS-031 is in main (PR #50) but stays AVAILABLE: integrate blocked by an unmerged review commit".
integrate_approved_ancestor() { # TIP; sets INT_SHA, RM_PROOF, APPROVED_BY; fails (and records nothing) otherwise
  local tip=$1 sha= tb= n=0 line=
  sha=$(field "$TX/reviews/$ID.md" SHA); INT_SHA=
  case "$sha" in ''|*[!0-9a-f]*) return 1;; esac
  [ "$sha" != "$tip" ] && git -C "$TX" cat-file -e "$sha^{commit}" 2>/dev/null || return 1
  git -C "$TX" merge-base --is-ancestor "$sha" "$tip" && git -C "$TX" merge-base --is-ancestor "$sha" refs/uak/base || return 1
  tb=$(field "$RECORD" Task-Base); case "$tb" in ''|-|*[!0-9a-f]*) return 1;; esac
  [ "$sha" != "$tb" ] && ! git -C "$TX" diff --quiet "$tb" "$sha" || return 1
  approval_check "$sha" "$PR_URL" && [ "$RM_REVIEW_MODE" = claims ] || return 1
  INT_SHA=$sha; RM_PROOF="approved-ancestor:$sha"
  while IFS= read -r line; do n=$((n + 1)); [ "$n" -gt 1 ] || INT_FIRST=$line; done < <(git -C "$TX" log --format='%h %s' "$tip" --not "$sha" refs/uak/base)
  [ "$n" -eq 0 ] || say "NOTE integrate $ID: $n commit$([ "$n" -eq 1 ] || printf 's') after the approved SHA $([ "$n" -eq 1 ] && printf 'is' || printf 'are') not on $BASE: $INT_FIRST$([ "$n" -eq 1 ] || printf ' (+%s more)' $((n - 1)))"
  integrate_name_landed "$sha" "$tip"
  return 0
}
# A human, not an agent that set UAK_HUMAN to its own name: the human acts under their own identity (UAK_AGENT empty,
# so AGENT is HUMAN) and that name is no identity that ever worked on claims as an agent (coord_mark_human gives a
# human `Role: human`). Why (review of UAK-114): UAK_AGENT=agent-1 UAK_HUMAN=agent-1 passed the plain check.
integrate_human_only() {
  [ -n "$HUMAN" ] && [ "$AGENT" = "$HUMAN" ] || return 1
  # land checks this before touching the forge. Validate without writing a role to claims.
  coord_mark_human --check-only
  case "$HUMAN" in *[!A-Za-z0-9_.-]*) return 1;; esac
  [ ! -f "$TX/meta/agents/$HUMAN.md" ] || [ "$(coord_read "$TX/meta/agents/$HUMAN.md" Role)" = human ] || return 1
  [ -z "${UAK_AGENT:-}" ]
}
# Work recorded with no valid approval of its merged tip (UAK-287): $1 is yes when a human's word replaces a review or an
# owner (a task in REVIEW with no approval or under a reject, a CLAIMED or BLOCKED task of another owner, a CANCELLED
# task, one matching file): only integrate_human_only passes, and the human says why in every mode. In
# marathon any unreviewed record is a human's with a reason, as before. The reason is written to DECISIONS.md once: the
# reject's or the cancel's line when one was written (as before), else `recorded INTEGRATED without a review by NAME`;
# marathon writes that line too, as before.
integrate_unreviewed_record() {
  local hline="UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate $ID --reason \"…\"" marathon=
  # The mode is read with the one config reader from PROJECT.md on the remote base (a branch cannot switch it):
  # spaces, CR and bold are trimmed there; the case is folded here.
  uak_cfg_var - Mode sprint < <(git -C "$TX" show "refs/uak/base:.uak/PROJECT.md" 2>/dev/null)
  case "$CFG" in [Mm][Aa][Rr][Aa][Tt][Hh][Oo][Nn]) marathon=yes;; esac
  if [ -n "$marathon" ]; then
    integrate_human_only || conflict "marathon mode: the work of $ID is on $BASE with no valid review of its tip; a human records it: $hline"
    [ -n "$WHY_TEXT" ] || conflict "marathon mode: say why $ID is recorded without a review: $hline"
  elif [ "$1" = yes ]; then
    integrate_human_only || conflict "the work of $ID is on $BASE with no valid review of its tip; a human records it: $hline"
    [ -n "$WHY_TEXT" ] || conflict "say why $ID is recorded without a review: $hline"
  fi
  if [ -n "$marathon" ] || { [ "$1" = yes ] && [ -z "${INT_DEC:-}" ]; }; then
    [ -f "$TX/DECISIONS.md" ] || printf "# DECISIONS\n" > "$TX/DECISIONS.md"
    printf '%s\n' "- $NOW | $ID | recorded INTEGRATED without a review by $HUMAN | Why: $(one_line "$WHY_TEXT")" >> "$TX/DECISIONS.md"
  fi
  say "NOTE integrate $ID: the code reached $BASE without a review (recorded Unreviewed: yes)"
}
integrate_mutate() {
  local st= outside=no approval=none owner= unreviewed=no rsha= mrec= deps= d= open= seen= one= were='it was' hline= word=no why= INT_DEC=
  hline="UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate $ID --reason \"…\""
  # Why (UpiixSol): a human merged on GitHub while the owner agent was offline; the task sat in REVIEW and
  # blocked its dependents for hours. The proof is verifiable: an agent records it when the merged tip has a valid
  # approval, or its own claim; otherwise a human records it, unreviewed, with a reason (UAK-287).
  [ ! -f "$RECORD" ] || st=$(field "$RECORD" State)
  if [ "$st" = INTEGRATED ]; then
    say "OK integrate $ID | already INTEGRATED ($(field "$RECORD" Merge-Commit | cut -c 1-7)); nothing to do"; MUTATE_NOOP=yes; return 0
  fi
  # The reason, once (UAK-419): line breaks and blanks around it go, the kit's cleaner takes the control and hidden
  # characters, and 300 characters are kept (it says how many it cut). One with nothing a person can see is no reason.
  # Before: spaces passed as one, and any byte and any length went to the claims branch. A retry of the transaction finds it done.
  if [ "${INT_REASON_READ:-}" != yes ]; then
    if [ -n "$WHY_TEXT" ]; then
      why=$( . "$UAK_BIN/lib/untrusted.sh" && one_line "$WHY_TEXT" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//' | tr -d '\n' | uak_clean 300 ) ||
        conflict "the reason of integrate $ID could not be cleaned on this machine (its awk), so nothing was recorded."
      # What is left without the blanks (ASCII and U+00A0, U+1680, U+2000-200A, U+202F, U+205F, U+3000) and, when the person
      # wrote no question mark, without the ? the cleaner put for what nobody sees.
      seen=${why// /}
      for one in 302\\240 341\\232\\200 342\\200\\20{0,1,2,3,4,5,6,7} 342\\200\\21{0,1,2} 342\\200\\257 342\\201\\237 343\\200\\200; do
        one=$(printf "\\$one"); seen=${seen//"$one"/}
      done; one=
      case "$WHY_TEXT" in *'?'*) ;; *) seen=${seen//\?/};; esac
      [ -n "$seen" ] || why=
      WHY_TEXT=$why seen=
    fi
    INT_REASON_READ=yes
  fi
  case "$st" in
    REVIEW) ;;
    CLAIMED|BLOCKED)
      owner=$(field "$RECORD" Owner)
      # Another owner's task: a human's word replaces the owner (word: integrate_human_only and a reason, in every mode,
      # asked below, where an agent that set UAK_HUMAN to its own name meets the words it met in marathon before).
      [ "$owner" = "$AGENT" ] || { [ -n "$HUMAN" ] && [ "$AGENT" = "$HUMAN" ] && word=yes; } ||
        conflict "$ID is $st, held by $owner: only its owner or a human records work that reached $BASE outside the gate: $hline";;
    ''|AVAILABLE)
      awk -v id="$ID" '/^## / && $2==id {f=1} END {exit !f}' "$BACKLOG" || conflict "$ID is not a task (uak status lists them)."
      integrate_new_record;;
    # A task cancelled before its PR was merged on the forge: its merge is on main, its dependents wait for a state that
    # never comes. A human records it, with the reason (UAK-092); an agent never does.
    CANCELLED)
      integrate_human_only || conflict "$ID is CANCELLED, not REVIEW; a human records its merge on $BASE: $hline"
      [ -n "$WHY_TEXT" ] || conflict "$ID is CANCELLED: say why it is recorded anyway: $hline"
      [ -f "$TX/DECISIONS.md" ] || printf "# DECISIONS\n" > "$TX/DECISIONS.md"
      printf '%s\n' "- $NOW | $ID | cancelled task recorded INTEGRATED by $HUMAN | Why: $(one_line "$WHY_TEXT")" >> "$TX/DECISIONS.md"
      word=yes INT_DEC=cancelled;;
    *) conflict "$ID is $st, not REVIEW; integrate records the merged work of a task under review, claimed or not yet claimed.";;
  esac
  WL=$(field "$RECORD" Worklog); valid_worklog "$WL" || die "Invalid worklog path."
  [ -f "$TX/$WL" ] || die "Missing worklog $WL."
  PR_URL=$(field "$RECORD" PR)
  git check-ref-format "refs/heads/$BASE" >/dev/null 2>&1 || die "Invalid UAK_BASE."
  git -C "$TX" fetch -q origin "refs/heads/$BASE:refs/uak/base" || gitfail "Could not verify remote base branch $BASE."
  resolve_task_tip || conflict "$RM_REASON"
  tip=$RM_TIP
  # A human who merged it on the forge is no approval (UAK-287): with a valid approval of the merged tip the record
  # credits that reviewer; a human records a proved merge with none (INT_PROVED) as unreviewed, with a reason, never
  # as its reviewer. Why (Chilangatón): PB-027 was merged on GitHub with no approval on claims; integrate refused, and
  # the task stayed in REVIEW after the event. Why UAK-287: that human was then recorded `Reviewer: human:NAME`.
  if [ "$st" = REVIEW ] && integrate_normal "$tip"; then :
  elif [ "$st" = REVIEW ] && [ -n "${INT_PROVED:-}" ]; then
    # The proof of integrate_normal (ancestry or tree) and the commit it proved; integrate_human_only was asked there.
    merged=$INT_PROVED outside=yes unreviewed=yes
    if [ -f "$TX/reviews/$ID.md" ] && [ "$(field "$TX/reviews/$ID.md" Verdict)" = approve ]; then
      approval="$(field "$TX/reviews/$ID.md" Reviewer)@$(field "$TX/reviews/$ID.md" SHA | cut -c 1-7)"
      integrate_name_landed "$(field "$TX/reviews/$ID.md" SHA)" "$tip"
    else word=yes; fi
    APPROVED_BY=
  elif [ "$st" = REVIEW ] && ! integrated_outside_check "$tip" && integrate_approved_ancestor "$tip"; then
    tip=$INT_SHA; merged=$(git -C "$TX" rev-parse refs/uak/base)
    # Later commits of the branch that are already ON the base are code in main nobody reviewed (UAK-092 names them).
    [ -z "${INT_UNREVIEWED:-}" ] || unreviewed=yes
  else
    # Not on the base: no human records it either, so the human's line is dropped (UAK-260: it ended in a stray ".").
    integrated_outside_check "$tip" || { [ "${INT_ASKS_HUMAN:-}" != yes ] || INT_WHY=${INT_WHY%". A human merged it? "*}
      # Its reason ended "(or BASE changed it again; merge it with uak merge or record it as a human)", false here: a
      # human is refused like anyone. Only a task under review whose file the base changed after it landed is recorded,
      # by naming the commit that merged it (integrated_check). Third review of UAK-260; the verdict is unchanged.
      # The line naming the commit only with a valid approval of the tip: without one, a human who pastes it is recorded
      # as the reviewer (Reviewer: human:NAME) of code nobody reviewed, with no reason. Fourth review of UAK-260.
      [ -z "${INT_WHY:-}" ] || [ "${INT_APPROVED:-}" = yes ] || INT_WHY=${INT_WHY%" (squash merge: pass --integrated COMMIT)"}
      hline=" (or $BASE changed it again; merge it with uak merge or record it as a human)"
      case "$RM_REASON" in *"$hline") RM_REASON="${RM_REASON%"$hline"}, or $BASE changed it again after it landed$(
        [ "$st" != REVIEW ] || { if [ "${INT_APPROVED:-}" = yes ]; then printf '. Changed again: uak integrate %s --integrated COMMIT, with COMMIT replaced by the commit of %s that merged it (git log --oneline --first-parent %s -- %s lists it after a git fetch); any identity runs it and the record credits the reviewer of the tip' "$ID" "$BASE" "$REMOTE/$BASE" "${RM_REASON%% is not on *}"
          else printf '. Changed again: the tip has no valid approval, so it needs a review first (uak review %s by a reviewer other than its author) or a human'"'"'s decision (Merged outside uak in .uak/docs/PROTOCOL.md says what a human'"'"'s record means)' "$ID"; fi
          printf '. Not landed: uak merge lands it once approved'; })";; esac
      conflict "${INT_WHY:+$INT_WHY. }${INT_WHY:+Not on $BASE either: }$RM_REASON"; }
    outside=yes
    if [ -f "$TX/reviews/$ID.md" ] && [ "$(field "$TX/reviews/$ID.md" Verdict)" = approve ]; then
      approval="$(field "$TX/reviews/$ID.md" Reviewer)@$(field "$TX/reviews/$ID.md" SHA | cut -c 1-7)"
      integrate_name_landed "$(field "$TX/reviews/$ID.md" SHA)" "$tip"
    fi
    # Valid = the full approval check of the approved SHA (another seen identity, claims mode). Without one the code is on
    # the base unreviewed: sprint records it and says so; marathon needs a human and a reason (UAK-114, audit #7).
    # What landed is what was approved only when nothing but merges of the base follows the approved SHA (INT_CARRIED, proved by
    # integrate_name_landed: UAK-358), and the content checked on the base is the tip's: a review of an older SHA covers none
    # of the later commits.
    unreviewed=yes
    rsha=$(field "$TX/reviews/$ID.md" SHA 2>/dev/null)
    if [ "$approval" != none ] && [ -n "$rsha" ] && [ "${INT_CARRIED:-}" = yes ] && approval_check "$rsha" "$PR_URL" && [ "$RM_REVIEW_MODE" = claims ]; then unreviewed=no; fi
    # Unreviewed work under review is a human's to record (integrate_human_only, in every mode: UAK-287), with a reason
    # (integrate_unreviewed_record); an approval of any earlier SHA, or a task whose owner records its own claim, or one
    # nobody claimed, needs no human here (marathon asks for one there). The refusal prints the human's whole line with
    # --reason (UAK-260, UAK-287). Never --integrated: the commit is found without it (find_merge_commit). Why (harvest,
    # 2026-11-20 to 2026-12-02): 11 refusals "Missing verifiable approval on claims" in 3 projects; review of UAK-260: a
    # human's line with --integrated recorded unreviewed work as reviewed; author of UAK-260 (2026-12-04): in sprint an
    # agent that set UAK_HUMAN to its own name recorded it.
    [ "$st" != REVIEW ] || [ "$approval" != none ] || { [ -n "$HUMAN" ] && [ "$AGENT" = "$HUMAN" ] && word=yes; } || conflict "${INT_WHY:-No approval on claims}"
    # Why (v6.1.0 review of UAK-033): one file whose content equals main by coincidence, with nobody's approval, would
    # be credited as integrated. Two or more matching files, or any approval, are proof enough for an agent.
    [ "$RM_PROOF" != outside:content:1 ] || [ "$approval" != none ] || { [ -n "$HUMAN" ] && [ "$AGENT" = "$HUMAN" ] && word=yes; } ||
      conflict "only one file matched $BASE and nobody approved it: a human records it, UAK_HUMAN=NAME uak integrate $ID with a reason, from the main checkout: $hline"
    if [ -n "$MERGE_COMMIT" ]; then
      merged=$(git -C "$TX" rev-parse --verify "$MERGE_COMMIT^{commit}" 2>/dev/null) || conflict "COMMIT not in the remote history of $BASE."
    else merged=$(git -C "$TX" rev-parse refs/uak/base); fi
    APPROVED_BY=
  fi
  [ "$unreviewed" != yes ] || integrate_unreviewed_record "$word"
  # A human's word with a valid approval of the tip (another owner's claim): still only a human (UAK-287).
  [ "$word" != yes ] || integrate_human_only || conflict "only a human records the work of $ID for its owner: $hline"
  STATE=INTEGRATED
  # The code is in the base, so it is recorded; a dependency that is not INTEGRATED (this task's code reached the base
  # by hand, outside the gate that waits for it) is named in the output, the record (Open-Dependencies) and the event (UAK-233):
  # the commit it stood on (Ahead-On) and the Depends on of the backlog now, else of the record.
  deps=$(rm_task_value "Depends on"); [ -n "$deps" ] || deps=$(field "$RECORD" Depends)
  for d in $(field "$RECORD" Ahead-On) $(dep_ids "$deps"); do
    case " $seen " in *" $d "*) continue;; esac; seen="$seen $d"
    fv "$TX/tasks/$d.md" State; [ "$FV" != INTEGRATED ] || continue
    open="${open:+$open, }$d (${FV:-AVAILABLE})"; [ -n "$one" ] || one=$d
    [ "$one" = "$d" ] || were='they were'
  done
  [ -z "$open" ] || say "NOTE integrate $ID: recorded INTEGRATED while it depends on $open, not INTEGRATED: the code of $ID reached $BASE before $were merged (by hand, outside the gate); each keeps its own state and review (uak status --task $one)."
  # Merge-Commit: the forge's own answer or the COMMIT given, else the commit that brought this tip in; `unknown` when
  # none is found (never the base's tip by default, UAK-132).
  if [ -n "$MERGE_COMMIT" ] || { [ "$RM_REVIEW_MODE" = gh ] && [ -n "$RM_GH_MERGE" ]; }; then mrec=$merged; MERGE_WHY=
  else find_merge_commit "$tip"; mrec=$MERGE_REC; fi
  put "$RECORD" Integration-Proof "$RM_PROOF"; put "$RECORD" Merge-Commit "$mrec"
  if [ "$outside" = yes ]; then put "$RECORD" Integrated-Outside yes; put "$RECORD" Approval "$approval"; put "$RECORD" Recorded-By "$AGENT"
    [ "$unreviewed" != yes ] || put "$RECORD" Unreviewed yes
  else put "$RECORD" Reviewer "$APPROVED_BY"; [ "$unreviewed" != yes ] || put "$RECORD" Unreviewed yes; fi
  [ -z "$open" ] || put "$RECORD" Open-Dependencies "$open"
  put "$RECORD" Task-Tip "$tip"; put "$RECORD" State INTEGRATED
  put "$RECORD" Next "Integrated in $BASE: $mrec; claim next P0"
  put "$RECORD" Lease-Until 0; put "$RECORD" Updated "$NOW"
  update_summary_field Next "Integrated in $BASE: $mrec (recorded by $AGENT)"
  rm -f "$CLAIM"
  event "integrate; recorded by $AGENT; PR $PR_URL; merged $mrec; proof $RM_PROOF$([ -z "$MERGE_WHY" ] || printf '; Merge-Commit unknown: %s' "$MERGE_WHY")$([ "$outside" != yes ] || printf '; outside the gate, approval %s' "$approval")$([ "$unreviewed" != yes ] || printf '; unreviewed')$([ -z "${INT_UNREVIEWED:-}" ] || printf '; %s' "$INT_UNREVIEWED")$([ -z "$open" ] || printf '; open dependencies: %s' "$open")"
  msg_notify_related "$ID" integrated "$ID integrated in $BASE ($mrec), recorded by $AGENT. If you depend on it: git fetch origin && git merge --no-edit origin/$BASE"
  # Work recorded unreviewed is offered to one reviewer for a review after the merge (UAK-289; UAK-288 records the verdict).
  [ "$unreviewed" != yes ] || msg_offer_after_merge "$tip"
}
# done --pr BRANCH (harvest 2026-11 x2): a branch name is not a URL; the PR's URL comes from wt pr. Same first words as
# done_args_check. `--pr none` and the branch this worktree is on (the task's own) go on to done_args_check and
# done_no_pr_check, which allow them only where no GitHub PR is reviewed; any other value is refused here, and the
# message names that way out.
done_pr_shape_check() {
  case "$PR_URL" in https://*/*|none|NONE|None) return 0;; esac
  [ "$PR_URL" != "$(git branch --show-current 2>/dev/null || true)" ] || return 0
  die "done needs --pr HTTPS URL$([ -n "$EVIDENCE" ] || printf ' and --evidence'). '$PR_URL' is a branch name, not a URL: push, then get the URL with bash .uak/bin/wt pr (with no GitHub PR, as on a non-GitHub remote or with Review-Mode: claims: --pr none). Usage: bash .uak/bin/uak done ${ID:-ID} --pr URL --evidence \"<Verify command> exit 0; <criteria checked>\""
}
# done: REVIEW with the PR and evidence after the gates (UI shots, test-first), and one reviewer asked; or, with
# --integrated, INTEGRATED after a human merge with a verified approval.
# --pr none or the task's branch: only where no GitHub PR is reviewed (a non-GitHub remote, or Review-Mode: claims).
done_no_pr_check() {
  local mode= remote=
  [ "$PR_URL" = none ] || [ "$PR_URL" = "$task_branch" ] ||
    die "--pr $PR_URL is neither a PR URL nor this task's branch ($task_branch). With no GitHub PR: --pr none"
  remote=$(git -C "$ROOT" config --get "remote.$REMOTE.url" 2>/dev/null || true)
  case "$remote" in *github.com*) ;; *) return 0;; esac
  # The mode of the base PROJECT.md, never the environment (as at merge): nothing in the shell of whoever runs done can turn a
  # GitHub repository that reviews PRs into one that takes a branch with no PR (UAK-155).
  mode=$(rm_config Review-Mode auto)
  [ "$mode" = claims ] || die "--pr $PR_URL: this repository is on GitHub and Review-Mode is $mode, so the PR is what gets reviewed. Open it (bash .uak/bin/wt pr) and pass its URL, or, to review on claims (another agent identity runs uak review), set Review-Mode: claims in .uak/PROJECT.md on $BASE."
}
# UAK-203: a file both sides changed that the base's PROJECT.md declares `Generated:` (once) is regenerated by the merge
# gate, so its drift line says that instead of "you both edit it"; "Fix now" stays only while another UPSTREAM line does.
# $1: the lines of map drift; prints them back. Every other line is unchanged.
done_drift_generated() {
  local line= p= g= n= cmd= out= left=no gl=
  case "$1" in *': you both edit it'*) ;; *) printf '%s\n' "$1"; return 0;; esac
  gl=$(git -C "$task_worktree" show "origin/$BASE:.uak/PROJECT.md" 2>/dev/null | uak_generated_list 2>/dev/null)
  [ -n "$gl" ] || { printf '%s\n' "$1"; return 0; }
  while IFS= read -r line; do
    case "$line" in
      'UPSTREAM: '*' too ('*'): you both edit it')
        p=${line#UPSTREAM: }; p=${p%% changed on *}; n=0; cmd=
        while IFS= read -r g; do [ "${g%%$'\t'*}" != "$p" ] || { n=$((n + 1)); cmd=${g#*$'\t'}; }; done <<EOF
$gl
EOF
        if [ "$n" -eq 1 ]; then
          out="$out${out:+$'\n'}GENERATED: $p changed on $BASE too: the merge gate regenerates it ($cmd) when it merges; nothing to fix."; continue
        fi
        left=yes;;
      'UPSTREAM: '*) left=yes;;
      'Fix now, not at merge:'*) [ "$left" = yes ] || continue;;
    esac
    out="$out${out:+$'\n'}$line"
  done <<EOF
$1
EOF
  printf '%s\n' "$out"
}
# UAK-210: a Markdown file both sides changed whose change on the base lies in rows the task does not hold, where the
# task changed only its rows, is joined by the merge gate: its drift line says so instead of "you both edit it" (the same
# regions.py rowjoin as the gate, with the merge base of the tip and origin/BASE, written under TXROOT, never in the
# worktree). "Fix now" stays only while another UPSTREAM line does. A task whose Paths name no row runs none of it.
# $1: the lines of map drift (after done_drift_generated); prints them back.
done_drift_rows() {
  local line= p= out= left=no paths= mb=
  case "$1" in *': you both edit it'*) ;; *) printf '%s\n' "$1"; return 0;; esac
  paths=$(rm_task_value Paths)
  case "$paths" in *'#'*row:*) ;; *) printf '%s\n' "$1"; return 0;; esac
  normalize_paths "$paths" > "$TXROOT/done-row-specs" 2>/dev/null &&
    mb=$(git -C "$task_worktree" merge-base "$tip" "origin/$BASE" 2>/dev/null) || { printf '%s\n' "$1"; return 0; }
  while IFS= read -r line; do
    case "$line" in
      'UPSTREAM: '*' too ('*'): you both edit it')
        p=${line#UPSTREAM: }; p=${p%% changed on *}
        case "$p" in *.[mM][dD]|*.[mM][aA][rR][kK][dD][oO][wW][nN])
          rm -f "$TXROOT/done-row-out"
          if regions_py rowjoin --repo "$task_worktree" --mb "$mb" --base "origin/$BASE" --tip "$tip" --path "$p" --specs "$TXROOT/done-row-specs" --out "$TXROOT/done-row-out" > /dev/null 2>&1 < /dev/null; then
            out="$out${out:+$'\n'}ROWS: $p changed on $BASE too, in rows $ID does not hold: the merge gate joins them when it merges; nothing to fix."; continue
          fi;;
        esac
        left=yes;;
      'UPSTREAM: '*) left=yes;;
      'Fix now, not at merge:'*) [ "$left" = yes ] || continue;;
    esac
    out="$out${out:+$'\n'}$line"
  done <<EOF
$1
EOF
  printf '%s\n' "$out"
}
# The lines a task changed in a file it holds by regions (UAK-204) lie in its regions, as lib/regions.py finds them in the
# version it forked from (the merge base with the base branch) and in its tip; and it deletes no region another live claim
# holds. Refused with the hunk and the region it fell in (or "outside every region"). The gate checks the same on the merge.
# The generated files of lib/ among the changes (done-genlib, UAK-213), held to the merge gate's rule so SCOPE? says what
# the gate will do. A file leaves the warning only when the base says Merge-Engine ci, `ci` may release it (directly under
# lib/, nothing the base's gate loads names it), nothing was let in by Additive-Paths or as an empty file, the task changes
# neither its generator nor anything beside it, no other live claim holds it (rm_genlib_guard, rm_genlib_claims), and the
# BASE's command, run on the tip in a throwaway shared clone in the temp dir (never the author's worktree; no stdin, the
# caller's PATH), changes nothing: no tracked file, no new untracked file, HEAD where it was. The gate checks the merge
# commit again; this only decides the warning. Prints " FILE" for each file that keeps it.
done_genlib() { # $1 worktree, $2 tip
  local wt=$1 tip=$2 f= b= cmd= line= head0= ok=yes bad= proof="$TXROOT/done-proof" tab=
  tab=$(printf '\t')
  git -C "$wt" show "origin/$BASE:.uak/PROJECT.md" > "$TXROOT/done-project" 2>/dev/null || : > "$TXROOT/done-project"
  uak_cfg_var "$TXROOT/done-project" Merge-Engine human; [ "$CFG" = ci ] || ok=no
  [ ! -s "$TXROOT/done-exempt" ] || ok=no
  [ "$ok" = no ] || rm_released_lib "$wt" "origin/$BASE" > "$TXROOT/done-libok" 2>/dev/null || ok=no
  [ "$ok" = no ] || git -C "$wt" -c core.quotePath=false diff --no-renames --name-only "origin/$BASE...$tip" > "$TXROOT/done-changed" 2>/dev/null || ok=no
  cut -f 1 "$TXROOT/done-gen" > "$TXROOT/done-outputs"
  : > "$TXROOT/done-genok"; : > "$TXROOT/done-cmdok"
  while IFS= read -r f; do
    [ "$ok" = yes ] || { bad="$bad $f"; continue; }
    cmd=$(UAK_GENF=$f awk -F'\t' '$1 == ENVIRON["UAK_GENF"] { print substr($0, length($1) + 2); exit }' "$TXROOT/done-gen")
    b=$(printf '%s' "${f##*/}" | tr '[:upper:]' '[:lower:]')
    case "${f%/*}" in .uak/bin/lib|*/.uak/bin/lib) ;; *) bad="$bad $f"; continue;; esac
    grep -qxF -- "$b" "$TXROOT/done-libok" && [ -n "$cmd" ] &&
      rm_genlib_guard "$wt" "origin/$BASE" "$f" "$cmd" "$TXROOT/done-changed" "$TXROOT/done-outputs" && rm_genlib_claims "$f" ||
      { bad="$bad $f"; continue; }
    printf '%s\t%s\n' "$f" "$cmd" >> "$TXROOT/done-genok"
  done < "$TXROOT/done-genlib"
  if [ -s "$TXROOT/done-genok" ]; then
    rm -rf "$proof"
    if git clone -q --shared --no-checkout "$wt" "$proof" > /dev/null 2>&1 && git -C "$proof" checkout -q --detach "$tip" > /dev/null 2>&1 &&
       head0=$(git -C "$proof" rev-parse HEAD 2>/dev/null); then
      # Per command: failed, moved HEAD or left an untracked file: none of its files is proven. Otherwise each of its files
      # it left alone is proven ("PATH<TAB>COMMAND" in done-cmdok), unless it changed a file that is not one of them.
      cut -f 2- "$TXROOT/done-genok" | awk '!seen[$0]++' > "$TXROOT/done-cmds"
      while IFS= read -r cmd; do
        UAK_GENC=$cmd awk -F'\t' 'substr($0, length($1) + 2) == ENVIRON["UAK_GENC"] { print $1 }' "$TXROOT/done-genok" > "$TXROOT/done-mine"
        (cd "$proof" && bash -c "$cmd" < /dev/null) > "$TXROOT/done-proof.log" 2>&1 &&
          [ "$(git -C "$proof" rev-parse HEAD 2>/dev/null)" = "$head0" ] && git -C "$proof" diff --cached --quiet 2>/dev/null &&
          [ -z "$(git -C "$proof" ls-files --others --exclude-standard 2>/dev/null)" ] &&
          git -C "$proof" -c core.quotePath=false diff --name-only HEAD > "$TXROOT/done-touched" 2>/dev/null &&
          ! grep -vxF -f "$TXROOT/done-mine" "$TXROOT/done-touched" > /dev/null || break
        grep -vxF -f "$TXROOT/done-touched" "$TXROOT/done-mine" | while IFS= read -r f; do printf '%s\t%s\n' "$f" "$cmd"; done >> "$TXROOT/done-cmdok"
        git -C "$proof" checkout -q -f "$head0" > /dev/null 2>&1 || break
      done < "$TXROOT/done-cmds"
    fi
    rm -rf "$proof"
  fi
  while IFS= read -r line; do
    grep -qxF -- "$line" "$TXROOT/done-cmdok" || bad="$bad ${line%%$tab*}"
  done < "$TXROOT/done-genok"
  printf '%s' "$bad"
}
done_region_check() { # $1 worktree, $2 tip
  local c= fork= out=
  # The others: what each live task holds now (held_norm), not its whole Paths. It differs when a narrowed task freed a
  # region and the task that took it deletes or renames it (test_claim_narrow_readers, the_hand_in_reader_can_fail).
  awk -F'\t' '{ print "self\t" $1 "\t" $2 }' "$TXROOT/done-regions" > "$TXROOT/done-region-specs"
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] && [ "$(field "$c" ID)" != "$ID" ] || continue
    held_norm "$c" 2>/dev/null | awk -F'\t' -v l="$(field "$c" ID) ($(field "$c" Owner))" 'NF == 2 { print l "\t" $1 "\t" $2 }' >> "$TXROOT/done-region-specs"
  done
  fork=$(git -C "$1" merge-base "origin/$BASE" "$2" 2>/dev/null) || UAK_CODE=region-scope conflict "$ID: no merge base between origin/$BASE and $2, so its regions cannot be checked: git fetch origin, then done again."
  out=$(regions_py check --repo "$1" --old "$fork" --new "$2" --files "$TXROOT/done-region-files" --specs "$TXROOT/done-region-specs" --task "$ID") || {
    # The way out an author can take alone (UAK-279): the first region the sentences name that `uak extend` would take now,
    # by extend's own checks (extend_args, extend_mutate) run on the state this refusal leaves, up to the first write: a
    # copy of nothing, so the one rule judges the added path as the planned ones. Never offered when it does not pass.
    local way="a human amends its Paths (a new function or block is PATH#new:NAME; the whole file is PATH)." line= cand= n=0 rest=
    if [ "${DONE_EXTEND_OFFER:-yes}" = yes ]; then
      printf '%s\n' "$out" > "$TXROOT/done-region-out"
      while IFS= read -r line; do
        case "$line" in *": the change at "*" falls in region "*", not a region of "*) ;; *) continue;; esac
        n=$((n + 1)); [ "$n" -le 3 ] || break
        cand=${line%%": the change at "*}; rest=${line#*" falls in region "}; rest=${rest%%", not a region of "*}; cand=$cand#$rest
        [ "${#cand}" -le 200 ] || continue
        if ( EXTEND_ID= EXTEND_ADD= EXTEND_WHY= EXTEND_WAY=
             die() { exit 2; }; conflict() { exit 3; }; require_owner() { :; }; put() { exit 0; }
             field() { if [ "$2" = State ] && { [ "$1" = "$RECORD" ] || [ "$1" = "$CLAIM" ]; }; then printf '%s\n' "$DONE_PREV_STATE"
                       else fv "$1" "$2"; [ -z "$FV" ] || printf '%s\n' "$FV"; fi; }
             extend_args "$ID" --add "$cand" --why "dry run" && extend_mutate ) > /dev/null 2>&1; then
          way="run uak extend $ID --add $cand --why \"...\" (it passes extend's checks now), or a human amends its Paths (a new function or block is PATH#new:NAME; the whole file is PATH)."
          break
        fi
      done < "$TXROOT/done-region-out"
    fi
    UAK_CODE=region-scope conflict "$ID changes lines outside its regions: $(printf '%s\n' "$out" | head -n 8 | tr '\n' ' ')Move the change into a region of $ID, or $way"
  }
}
# What a live task holds (UAK-226). At the hand-in (done, the move to REVIEW) its reserve shrinks to what its branch
# changed: the files, and inside a file with regions the regions (lib/regions.py written). That is a field of its own on
# the claim and the task record, never a rewrite of Paths (an amend writes Paths into the claim and would widen it unseen):
#   Holds: what it holds now (a Paths value; empty: nothing)   Held: what it held before   Narrowed: when (epoch)
#   Not-Narrowed: why it keeps its whole reserve (a branch not pushed, a file that does not parse, …)
# Every reader of "what a live task holds" asks held_paths / held_norm: the claim, uak next, wait --for free, the hand-in's
# check of the regions of others and the merge gate's two. A narrowed task in REVIEW holds its Holds; after a reject (a
# reject later than the narrowing) it also holds every entry of its Paths no other live claim holds, so a part nobody took
# comes back at once and a part another task took is that task's ("Lost" in status; done refuses a change there). Two
# rejected tasks that want one free part: the earlier reject (then the smaller ID) has it. Release, handover and cancel
# change nothing here: a released claim holds nothing. Why: on 2026-11-30 a task held every file of its Paths from its
# claim to its merge, hours of review, rejects and CI for code that was already written.
held_static() { # $1 claim file: HS = Holds of a narrowed REVIEW claim, else its Paths (no reject read)
  fv "$1" Paths; HS=$FV
  fv "$1" Narrowed; [ -n "$FV" ] || return 0
  fv "$1" State; [ "$FV" = REVIEW ] || return 0
  fv "$1" Holds; HS=$FV
}
held_rejected() { # $1 claim file, $2 its Narrowed: true when its review is a reject given at or after the narrowing; HR_AT
  local hr_d=${1%/claims/*}
  fv "$1" ID; fv "$hr_d/reviews/$FV.md" Verdict; [ "$FV" = reject ] || return 1
  fv "$1" ID; fv "$hr_d/reviews/$FV.md" Reviewed; HR_AT=$FV
  case "$HR_AT:$2" in *[!0-9:]*|:*|*:) return 1;; esac
  [ "$HR_AT" -ge "$2" ]
}
held_value() { # normalized lines on stdin -> one Paths value ("path", "path#spec"; a # of the path written \#)
  awk -F'\t' '{ p = ""; s = $1; while ((i = index(s, "#")) > 0) { p = p substr(s, 1, i - 1) "\\#"; s = substr(s, i + 1) }
    printf "%s%s%s", (n++ ? ", " : ""), p s, (NF > 1 ? "#" $2 : "") } END { if (n) printf "\n" }'
}
held_paths_var() { # $1 claim file: HP = what that live task holds now (a Paths value); HP_BACK=yes after a reject (HR_AT: its time)
  local hp_f=$1 hp_nar= hp_at= hp_me= hp_c= hp_oid= hp_line=
  HP_BACK=no; held_static "$hp_f"; HP=$HS
  fv "$hp_f" Narrowed; hp_nar=$FV
  [ -n "$hp_nar" ] || return 0
  fv "$hp_f" State; [ "$FV" = REVIEW ] || return 0
  held_rejected "$hp_f" "$hp_nar" || return 0
  hp_at=$HR_AT; fv "$hp_f" ID; hp_me=$FV
  : > "$TXROOT/held-others"
  for hp_c in "${hp_f%/claims/*}"/claims/*.md; do
    [ -f "$hp_c" ] && [ "$hp_c" != "$hp_f" ] || continue
    held_static "$hp_c"
    normalize_paths "$HS" >> "$TXROOT/held-others" 2>/dev/null || return 0
    fv "$hp_c" Narrowed; [ -n "$FV" ] || continue
    fv "$hp_c" State; [ "$FV" = REVIEW ] && held_rejected "$hp_c" "$(fv "$hp_c" Narrowed; printf '%s' "$FV")" || continue
    fv "$hp_c" ID; hp_oid=$FV
    if [ "$HR_AT" -lt "$hp_at" ] || { [ "$HR_AT" = "$hp_at" ] && [ "$hp_oid" \< "$hp_me" ]; }; then
      fv "$hp_c" Paths; normalize_paths "$FV" >> "$TXROOT/held-others" 2>/dev/null || return 0
    fi
  done
  fv "$hp_f" Paths; normalize_paths "$FV" > "$TXROOT/held-mine" 2>/dev/null || return 0
  { [ -z "$HP" ] || normalize_paths "$HP" 2>/dev/null
    while IFS= read -r hp_line; do
      printf '%s\n' "$hp_line" > "$TXROOT/held-one"
      overlaps "$TXROOT/held-one" "$TXROOT/held-others" || printf '%s\n' "$hp_line"
    done < "$TXROOT/held-mine"; } | sort -u | awk -F'\t' 'NF == 1 { w[$1] = 1; print; next } !($1 in w)' > "$TXROOT/held-back"
  HP=$(held_value < "$TXROOT/held-back"); HP_BACK=yes; HR_AT=$hp_at
}
held_paths() { held_paths_var "$1"; printf '%s\n' "$HP"; }
held_norm() { held_paths_var "$1"; normalize_paths "$HP"; } # the same, one normalized line per entry (normalize_paths)
# Parts of the task's Paths (claim file $1) another live claim holds now, as "ENTRY<TAB>ID<TAB>OWNER" lines: after a
# narrowing, what another task took since. Empty for a task that holds all of its Paths.
held_lost() {
  local hl_c= hl_line= hl_who=
  held_paths_var "$1"; normalize_paths "$HP" > "$TXROOT/lost-held" 2>/dev/null || return 0
  fv "$1" Paths; normalize_paths "$FV" > "$TXROOT/lost-mine" 2>/dev/null || return 0
  while IFS= read -r hl_line; do
    printf '%s\n' "$hl_line" > "$TXROOT/lost-one"
    ! overlaps "$TXROOT/lost-one" "$TXROOT/lost-held" || continue
    for hl_c in "${1%/claims/*}"/claims/*.md; do
      [ -f "$hl_c" ] && [ "$hl_c" != "$1" ] || continue
      held_norm "$hl_c" > "$TXROOT/lost-other" 2>/dev/null || continue
      overlaps "$TXROOT/lost-one" "$TXROOT/lost-other" || continue
      printf '%s\t%s\t%s\n' "$(printf '%s\n' "$hl_line" | held_value)" "$(field "$hl_c" ID)" "$(field "$hl_c" Owner)"; break
    done
  done < "$TXROOT/lost-mine"
}
# The hand-in narrows the reserve (UAK-226): what the branch changed against its merge base with the base, from its pushed
# tip (the local tip must be the one on origin). A branch that cannot be read keeps the whole reserve and says why. A task
# that was narrowed before (a second hand-in) is refused for a change in a part another live claim holds now. The
# transaction's retries reuse the first reading of the branch (DONE_NARROW_KEY).
done_narrow() { # $1 worktree, $2 tip
  local wt=$1 tip=$2 why= remote= fork= before= holds= c= line=
  held_paths_var "$CLAIM"; before=$HP
  if [ "${DONE_NARROW_KEY:-}" != "$tip" ]; then
    DONE_NARROW_KEY=$tip; DONE_NARROW_OUT=; why=
    if [ ! -d "$wt" ]; then why="its worktree is not on this machine, so its branch was not read"
    elif ! remote=$(git -C "$wt" ls-remote origin "refs/heads/$task_branch" 2>/dev/null); then why="origin could not be read"
    elif [ "${remote%%[[:space:]]*}" != "$tip" ]; then
      why="its branch is not pushed (origin has ${remote:+${remote%"${remote#???????}"}}${remote:-no $task_branch}, the hand-in is ${tip%"${tip#???????}"}): git push, then done again"
    elif ! fork=$(git -C "$wt" merge-base "origin/$BASE" "$tip" 2>/dev/null); then why="it has no merge base with origin/$BASE"
    elif ! normalize_paths "$(field "$CLAIM" Paths)" > "$TXROOT/narrow-paths" 2>/dev/null; then why="its Paths do not parse"
    elif ! DONE_NARROW_OUT=$(regions_py written --repo "$wt" --old "$fork" --new "$tip" --paths "$TXROOT/narrow-paths"); then
      why=$(printf '%s\n' "$DONE_NARROW_OUT" | head -n 1 | tr -d '\r'); DONE_NARROW_OUT=
    fi
    DONE_NARROW_WHY=$why
  fi
  if [ -n "$DONE_NARROW_WHY" ]; then
    put "$CLAIM" Not-Narrowed "$DONE_NARROW_WHY"; put "$RECORD" Not-Narrowed "$DONE_NARROW_WHY"
    # Narrowed before: what it holds stays what it held (never back to all of Paths: a part another task took is theirs).
    if [ -n "$(field "$CLAIM" Narrowed)" ]; then
      for c in "$CLAIM" "$RECORD"; do put "$c" Holds "$before"; put "$c" Held "$before"; put "$c" Narrowed "$NOW"; done
    fi
    DONE_HINT="${DONE_HINT}${DONE_HINT:+
}NARROW: $ID keeps what it holds until its merge, because $DONE_NARROW_WHY."
    return 0
  fi
  printf '%s\n' "$DONE_NARROW_OUT" | grep -v '^$' > "$TXROOT/narrow-mine" || :
  holds=$(held_value < "$TXROOT/narrow-mine")
  if [ -n "$(field "$CLAIM" Held)" ] && [ -s "$TXROOT/narrow-mine" ]; then
    for c in "$TX"/claims/*.md; do
      [ -f "$c" ] && [ "$c" != "$CLAIM" ] || continue
      held_norm "$c" > "$TXROOT/narrow-other" 2>/dev/null || continue
      while IFS= read -r line; do
        printf '%s\n' "$line" > "$TXROOT/narrow-one"
        overlaps "$TXROOT/narrow-one" "$TXROOT/narrow-other" || continue
        line=$(printf '%s\n' "$line" | held_value)
        UAK_CODE=overlap conflict "$ID changes $line, which $(field "$c" ID) ($(field "$c" Owner)) holds: it took that part after the hand-in of $ID freed it. Undo that change on the branch (git checkout origin/$BASE -- FILE, or the region as the base has it), or wait once: uak wait $(field "$c" ID) --for free $line"
      done < "$TXROOT/narrow-mine"
    done
  fi
  for c in "$CLAIM" "$RECORD"; do put "$c" Holds "$holds"; put "$c" Held "$before"; put "$c" Narrowed "$NOW"; put "$c" Not-Narrowed ""; done
  DONE_HINT="${DONE_HINT}${DONE_HINT:+
}NARROW: $ID now holds what its branch changed: ${holds:-nothing} (it held: $before). The rest of its Paths is free for other tasks; a reject gives back what nobody took (uak status --task $ID)."
}
# The way out of a refused claim (UAK-226), the lines after the CONFLICT: what the holder's pushed branch changed so far
# in the paths this task asks for, whether the holder is handed in, and this task's Paths that would not wait for it,
# ready for an amend. $1 the holder's claim; $TXROOT/paths-request and $TXROOT/other-paths as check_collisions wrote them.
# One fetch of the base and one of the holder's branch, in this checkout; never under UAK_PROBE (the caller checks).
claim_way_out() {
  local c=$1 hid= hst= hb= tip= fork= out= changed="nothing yet" e= ref= way= name=
  hid=$(field "$c" ID); hst=$(field "$c" State); hb=$(field "$c" Branch)
  ref="$REMOTE/$BASE"
  git -C "$ROOT" fetch -q "$REMOTE" "$BASE" > /dev/null 2>&1 || :
  if ! git check-ref-format "refs/heads/$hb" > /dev/null 2>&1; then changed="unknown (its branch name is not valid)"
  elif ! git -C "$ROOT" ls-remote --exit-code --heads "$REMOTE" "$hb" > /dev/null 2>&1; then changed="nothing yet ($hb is not on $REMOTE)"
  elif git -C "$ROOT" fetch -q "$REMOTE" "refs/heads/$hb" > /dev/null 2>&1 && tip=$(git -C "$ROOT" rev-parse -q --verify "FETCH_HEAD^{commit}" 2>/dev/null) &&
       fork=$(git -C "$ROOT" merge-base "$ref" "$tip" 2>/dev/null); then
    cut -f 1 "$TXROOT/paths-request" | sort -u > "$TXROOT/way-paths"
    if out=$(regions_py written --repo "$ROOT" --old "$fork" --new "$tip" --paths "$TXROOT/way-paths"); then
      [ -z "$out" ] || changed=$(printf '%s\n' "$out" | held_value)
    else changed="unknown ($(printf '%s\n' "$out" | head -n 1 | tr -d '\r'))"; fi
  else changed="unknown ($hb could not be fetched)"; fi
  printf '%s\n' "$hid's pushed branch changed so far: $changed"
  if [ "$hst" = REVIEW ] && [ -n "$(field "$c" Narrowed)" ]; then
    held_paths_var "$c"
    if [ "$HP_BACK" = yes ]; then printf '%s\n' "$hid is handed in (REVIEW) and was rejected: it holds what it changed and took back the rest of its Paths that nobody held."
    else printf '%s\n' "$hid is handed in (REVIEW): it holds only what it changed; the rest of its Paths is free."; fi
  elif [ "$hst" = REVIEW ]; then printf '%s\n' "$hid is handed in (REVIEW) but holds all of its Paths: $(field "$c" Not-Narrowed)."
  else printf '%s\n' "$hid is not handed in ($hst): it holds all of its Paths until uak done $hid."; fi
  : > "$TXROOT/way-keep"
  while IFS= read -r e; do
    [ -n "$e" ] || continue
    printf '%s\n' "$e" > "$TXROOT/way-one"
    if ! overlaps "$TXROOT/way-one" "$TXROOT/other-paths"; then printf '%s\n' "$e" >> "$TXROOT/way-keep"; continue; fi
    # A whole file the holder holds only by regions: its other regions, as the base has them, would not wait. Each one is
    # asked of overlaps (lib/backlog.sh), the rule the claim itself asks, never a copy of it: a copy did not know the
    # entries of a list (UAK-223) and offered LIST while the holder held LIST:item:KEY (UAK-236). A region whose parent
    # is offered is not offered again (Gamma, not Gamma.run too).
    case "$e" in *"$(printf '\t')"*) continue;; esac
    awk -F'\t' -v p="$e" 'NF == 1 && ($1 == "." || $1 == p || index(p, $1 "/") == 1) { f = 1 } END { exit f }' "$TXROOT/other-paths" || continue
    git -C "$ROOT" show "$ref:$e" > "$TXROOT/way-file" 2>/dev/null || continue
    regions_py list "$TXROOT/way-file" --as "$e" > "$TXROOT/way-list" 2>/dev/null || continue
    cut -f 1 "$TXROOT/way-list" > "$TXROOT/way-names"
    : > "$TXROOT/way-free"
    while IFS= read -r name; do
      [ -n "$name" ] || continue
      printf '%s\t%s\n' "$e" "$name" > "$TXROOT/way-region"
      overlaps "$TXROOT/way-region" "$TXROOT/other-paths" || printf '%s\n' "$name" >> "$TXROOT/way-free"
    done < "$TXROOT/way-names"
    awk -v p="$e" '{ k = $0; while ((j = match(k, /\.[^.]*$/)) > 0) { k = substr(k, 1, j - 1); if (k in kept) next }
      kept[$0] = 1; print p "\t" $0 }' "$TXROOT/way-free" >> "$TXROOT/way-keep"
  done < "$TXROOT/paths-request"
  way=$(held_value < "$TXROOT/way-keep")
  if [ -n "$way" ]; then printf '%s\n' "Paths of $ID that would not wait for $hid: $way (a human amends them: uak plan FILE --amend)"
  else printf '%s\n' "Paths of $ID that would not wait for $hid: none (each of its entries waits for $hid)"; fi
}
# The read footprint at the hand-in (UAK-207): each file or region the task reads (`Reads:`), compared between the base it
# was claimed on (Task-Base) and the base now (origin, fetched once): READ-CHANGED / READ-UNKNOWN lines in the hint, the
# list in the record (Reads-Changed-Since-Claim) and in the worklog's done event. Then READS? suggestions: what the lines it
# changed inside its own regions call outside its Paths and Reads. Never refuses and never fails the hand-in; the
# transaction's retries reuse the first answer. A task with no Reads and no regions runs none of it.
done_reads() { # $1 worktree, $2 tip
  local reads= key= lines= sug= fork=
  DONE_READS_NOTE=
  reads=$(rm_task_value Reads)
  if [ -n "$reads" ]; then
    key="$(field "$RECORD" Task-Base) $reads"
    if [ "$key" != "${DONE_READS_KEY:-}" ]; then
      DONE_READS_KEY=$key
      git -C "$1" fetch -q origin "$BASE" 2>/dev/null || :
      if normalize_paths "$reads" > "$TXROOT/done-reads" 2> "$TXROOT/done-reads-err"; then
        DONE_READS_LINES=$(reads_compare "$1" "$(field "$RECORD" Task-Base)" "$(git -C "$1" rev-parse -q --verify "refs/remotes/origin/$BASE^{commit}" 2>/dev/null)" "$TXROOT/done-reads")
      else
        DONE_READS_LINES="READ-UNKNOWN Reads: it does not parse ($(head -n 2 "$TXROOT/done-reads-err" | tr '\r\n|' '  /')); nothing it names was compared"
      fi
    fi
    lines=$DONE_READS_LINES
    put "$RECORD" Reads-Changed-Since-Claim "$( [ -n "$lines" ] && printf '%s\n' "$lines" | reads_summary || printf 'none')"
    [ -z "$lines" ] || { DONE_READS_NOTE="reads changed: $(printf '%s\n' "$lines" | reads_summary)"
      DONE_HINT="${DONE_HINT}${DONE_HINT:+
}$lines
READ: the task reads what changed above since its claim; the hand-in is not refused. Check it still holds (the git diff), merge origin/$BASE and run Verify again."; }
  fi
  [ -s "$TXROOT/done-region-files" ] || return 0
  if [ "${DONE_SUGGEST_KEY:-}" != "$2" ]; then
    DONE_SUGGEST_KEY=$2; DONE_SUGGEST=
    fork=$(git -C "$1" merge-base "origin/$BASE" "$2" 2>/dev/null) || return 0
    { awk -F'\t' '{ print "self\t" $1 "\t" $2 }' "$TXROOT/done-regions"
      { normalize_paths "$(rm_task_value Paths)" 2>/dev/null; [ -z "$reads" ] || normalize_paths "$reads" 2>/dev/null; } |
        awk -F'\t' '{ print "held\t" $1 "\t" (NF > 1 ? $2 : "") }'; } > "$TXROOT/done-suggest-specs"
    DONE_SUGGEST=$(regions_py suggest --repo "$1" --old "$fork" --new "$2" --files "$TXROOT/done-region-files" --specs "$TXROOT/done-suggest-specs" 2>/dev/null | grep '^READS? ' | head -n 5)
  fi
  sug=$DONE_SUGGEST
  [ -z "$sug" ] || DONE_HINT="${DONE_HINT}${DONE_HINT:+
}$sug
READS?: your diff calls these and neither Paths nor Reads of $ID names them: a suggestion for the next plan (Reads: PATH#NAME); nothing was changed."
}
# Dependencies at the hand-in and at the merge (UAK-227): the first dependency of $ID that is not INTEGRATED, of its
# Depends on as the backlog has it now and of the commit it stands on (Ahead-On of $1, its claim or record), into DO_DEP and
# DO_ST; fails when there is none. A Depends on added after the claim counts too: nothing is merged before what it needs.
deps_open() { # $1 the claim or record of $ID
  local on= d= deps=
  DO_DEP= DO_ST=
  fv "$1" Ahead-On; on=$FV
  deps=$(rm_task_value "Depends on"); [ -n "$deps" ] || deps=$(field "$RECORD" Depends)
  for d in $on $(dep_ids "$deps"); do
    fv "$TX/tasks/$d.md" State; [ "$FV" = INTEGRATED ] && continue
    DO_DEP=$d DO_ST=${FV:-AVAILABLE}; return 0
  done
  return 1
}
# What the reviewer of a task that started ahead is told (AHEAD_NOTE): which commits on its branch are the dependency's,
# reviewed as the dependency and not under this review, and the diff that is. $1 a repository with the task's history, $2
# its tip; RECORD is the task's record.
ahead_commits_note() {
  local on= ac= db= st= m= list= n= what= dt= kept= rc=
  AHEAD_NOTE= AHEAD_KEPT=
  fv "$RECORD" Ahead-On; on=$FV; [ -n "$on" ] || return 0
  fv "$RECORD" Ahead-Commit; ac=$FV
  fv "$TX/tasks/$on.md" Task-Base; db=$FV; fv "$TX/tasks/$on.md" State; st=${FV:-AVAILABLE}; fv "$TX/tasks/$on.md" Merge-Commit; m=$FV
  case "$m" in *[!0-9a-f]*) m=;; esac
  # Were they reviewed as $on? Only while $on's last hand-in (its Task-Tip, what was reviewed and merged) still holds the
  # commit $ID stood on. A history rewritten after a reject does not: those commits were rejected, and what is left of
  # them in the tip is $ID's diff. Not checked (a commit not in this repository): the sentence says neither (UAK-233).
  fv "$TX/tasks/$on.md" Task-Tip; dt=$FV; kept=unknown
  case "$dt$ac" in *[!0-9a-f]*|'') ;; *)
    rc=0; git -C "$1" merge-base --is-ancestor "$ac" "$dt" 2> /dev/null || rc=$?
    case "$rc" in 0) kept=yes;; 1) kept=no;; esac;;
  esac
  AHEAD_KEPT=$kept
  list=; n=0
  case "$db$ac" in *[!0-9a-f]*|'') ;; *)
    list=$(git -C "$1" log --format=%h "$db..$ac" 2> /dev/null | head -n 6 | tr '\n' ' ')
    n=$(git -C "$1" rev-list --count "$db..$ac" 2> /dev/null) || n=0;;
  esac
  if [ -n "$list" ]; then
    what="The $n commit(s) $(short7 "$db")..$(short7 "$ac") (${list% }$([ "$n" -le 6 ] || printf ' and more'))"
  else what="The commits of $on up to $(short7 "$ac") (git log --oneline $(short7 "$ac"))"; fi
  case "$kept" in
    yes) what="$what are $on's, reviewed as $on and not under this review";;
    no) what="$what were $on's hand-in before its history was rewritten (its last hand-in $(short7 "$dt") does not hold them): rejected, never merged as $on, and what is left of them in $(short7 "$2") is under this review";;
    *) what="$what are $on's and not under this review";;
  esac
  AHEAD_NOTE="AHEAD: $ID started on $on's handed-in commit $(short7 "$ac") ($on is $st${m:+, merged in $(short7 "$m")}). $what; what $ID changed is git diff origin/$BASE...$(short7 "$2") (the PR's diff)."
}
# The hand-in of a task whose dependency is not INTEGRATED is refused (UAK-227), with the one command that waits. A task
# that started ahead hands in once its dependency is merged and the base that merged it is in its tip (a merge, never a
# rewrite): its base becomes that commit (Task-Base), the outcome is recorded (Ahead-Result: paid, with the redos), and
# the hand-in names the dependency's commits as not under review (DONE_AHEAD).
done_ahead_gate() { # $1 tip, $2 worktree
  local on= ac= m= n= since= way= f= take= first= w="Wait once"
  DONE_AHEAD= DONE_AHEAD_REV=
  fv "$CLAIM" Ahead-On; on=$FV; fv "$CLAIM" Ahead-Commit; ac=$FV
  # A new hand-in of $on that $ID has not taken in (UAK-233): while $on is not merged, done asks for it first, before
  # the wait. At the hand-in after $on's merge the base brought it in: it is counted as the redo it was, recorded by a
  # heartbeat or not (Ahead-Result never says "0 redo(s)" over a change of $on that reached $ID).
  fv "$CLAIM" Ahead-Take; take=$FV
  case "$take" in ''|*[!0-9a-f]*) take=;; *)
    git -C "$2" merge-base --is-ancestor "$take" "$1" 2> /dev/null || {
      first="$on was handed in again at $(short7 "$take") after the commit $ID stands on, and $ID has not taken it in: first take it in, a merge and no rewrite: git fetch origin $(field "$TX/tasks/$on.md" Branch) && git merge --no-edit $take, push. "; w="Then wait once"; };;
  esac
  if deps_open "$CLAIM"; then
    if [ "$DO_ST" = CANCELLED ]; then way="$DO_DEP never merges$([ "$DO_DEP" != "$on" ] || printf ' and the branch of %s carries its commits' "$ID"): its human decides (uak msg human \"$ID depends on cancelled $DO_DEP\")"
    elif [ "$DO_DEP" = "$on" ]; then way="$first$w: uak wait $on --for integrated; then git fetch origin && git merge --no-edit origin/$BASE, push, and done again"
    else way="$first$w: uak wait $DO_DEP --for integrated, then done again"; fi
    [ "$DO_DEP" != "$on" ] || UAK_CODE=dependency-pending conflict "$ID stands on $on's handed-in commit $(short7 "$ac"), and $on is $DO_ST, not INTEGRATED: nothing of $ID is handed in before $on is merged. $way."
    UAK_CODE=dependency-pending conflict "$ID depends on $DO_DEP, and $DO_DEP is $DO_ST, not INTEGRATED: $ID is handed in after $DO_DEP is merged. $way."
  fi
  [ -n "$on" ] || return 0
  fv "$TX/tasks/$on.md" Merge-Commit; m=$FV
  git -C "$2" fetch -q origin "$BASE" 2> /dev/null || :
  case "$m" in ''|*[!0-9a-f]*) m=$(git -C "$2" rev-parse -q --verify "refs/remotes/origin/$BASE^{commit}" 2> /dev/null);; esac
  [ -n "$m" ] || UAK_CODE=ahead-base conflict "$ID stands on $on, which is integrated, but neither its record (Merge-Commit) nor origin/$BASE names the commit that merged it, so the hand-in cannot check that the base is in: git fetch origin, then done again."
  git -C "$2" merge-base --is-ancestor "$m" "$1" 2> /dev/null ||
    UAK_CODE=ahead-base conflict "$ID stands on $on, which is integrated in $BASE ($(short7 "$m")), and its tip $(short7 "$1") does not contain $(short7 "$m"): take the base in, a merge and no rewrite: git fetch origin && git merge --no-edit origin/$BASE, push, then done again."
  fv "$CLAIM" Ahead-Redos; n=${FV:-0}; fv "$CLAIM" Ahead-Since; since=$FV
  case "$n" in *[!0-9]*) n=0;; esac; [ -z "$take" ] || n=$((n + 1))
  for f in "$CLAIM" "$RECORD"; do
    put "$f" Task-Base "$m"; put "$f" Ahead-Take ""
    put "$f" Ahead-Result "paid: $on integrated in $(short7 "$m"), handed in at epoch $NOW; $n redo(s) since the start at epoch ${since:--}"
  done
  ahead_commits_note "$2" "$1"; DONE_AHEAD=$AHEAD_NOTE
  if [ "$AHEAD_KEPT" = no ]; then
    DONE_AHEAD_REV=" · stood on $on's $(short7 "$ac"), a hand-in rejected and rewritten since ($on integrated in $(short7 "$m")): what is left of it is under this review; review git diff origin/$BASE...$(short7 "$1")"
  else DONE_AHEAD_REV=" · stood on $on's $(short7 "$ac") ($on integrated in $(short7 "$m")): its commits are not under this review; review git diff origin/$BASE...$(short7 "$1")"; fi
}
# $ID is handed in at a new commit ($1): every live task standing on an earlier one of its commits is told once which to
# take in (Ahead-Take; uak next repeats it until it is merged in, the heartbeat records it). A second hand-in of the same
# commit tells nobody.
done_ahead_notify() { # $1 the handed-in commit, $2 the worktree of $ID
  local c= cid= cur= ow= rec= st= br= after= gone=
  DONE_AHEAD_TOLD=
  br=$(field "$RECORD" Branch)
  [ "$(field "$TX/reviews/$ID.md" Verdict)" != reject ] || after=" after a reject"
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] && [ "$c" != "$CLAIM" ] || continue
    fv "$c" Ahead-On; [ "$FV" = "$ID" ] || continue
    fv "$c" State; st=$FV; case "$st" in CLAIMED|BLOCKED) ;; *) continue;; esac
    fv "$c" Ahead-Commit; cur=$FV; fv "$c" Ahead-Take
    [ "$1" != "$cur" ] && [ "$1" != "$FV" ] || continue
    fv "$c" ID; cid=$FV; fv "$c" Owner; ow=$FV; rec="$TX/tasks/$cid.md"
    gone=; git -C "$2" merge-base --is-ancestor "$cur" "$1" 2> /dev/null || gone=" Its history no longer holds $(short7 "$cur") (rewritten): the merge may conflict; resolve it in $cid, or wait for $ID's merge."
    put "$c" Ahead-Take "$1"; [ ! -f "$rec" ] || { put "$rec" Ahead-Take "$1"; ahead_log "$rec" "$st" "ahead: $ID handed in again at $(short7 "$1")$after; $cid stands on $(short7 "$cur"): to take in"; }
    DONE_AHEAD_TOLD="${DONE_AHEAD_TOLD:+$DONE_AHEAD_TOLD, }$cid ($ow)"
    msg_append "agent:$ow" request "$cid" "$ID was handed in again at $1$after; $cid stands on its earlier commit $(short7 "$cur"). Take it in, a merge and no rewrite: git fetch origin $br && git merge --no-edit $1, then push (uak next says it until it is merged in).$gone"
  done
}
# UAK-450: what the merge gate would refuse in the commit handed in, said and recorded before a reviewer spends a round;
# it refuses nothing. Why (autopsy, 2026-12-16): 12 merges of one project went to the human after an approval, 8 of them for a
# red product smoke, and an approved task never landed on a base that had moved. $1 the tip, $2 the worktree. Read when
# every refusal of the hand-in is behind and origin/BASE was just fetched (the drift check). Two answers:
# - Product-Check: with a product smoke in the tip, `pass` when the stamp of `smoke --affected` (UAK-449) is the tip,
#   else `none` and one line. The stamp is one for the machine (the last pass), so another commit in it is named.
# - Base-Conflict: the paths that conflict when the tip and the base are merged in memory (git merge-tree, no checkout is
#   touched), and one line. A conflict that is only in files the gate regenerates (`Generated:`) or in rows and list entries it joins is not
#   one it refuses, so it is not announced. Git older than 2.38 cannot do it: said once for this clone.
# DONE_GATE_NOTE is what the review request adds.
done_gate_preview() {
  local tip=$1 wt=$2 cd= sha= said= base= rc=0 p= paths= n=0 left=no build= un= nl=$'\n'
  DONE_GATE_NOTE=
  [ -d "$wt" ] || return 0
  cd=$(cd "$wt" && cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd -P) || cd=
  if git -C "$wt" cat-file -e "$tip:.uak/bin/smoke-project" 2>/dev/null; then
    [ -z "$cd" ] || [ ! -f "$cd/uak-out/smoke-affected" ] || IFS= read -r sha < "$cd/uak-out/smoke-affected" || :
    sha=${sha%$'\r'}
    if [ "$sha" = "$tip" ]; then put "$RECORD" Product-Check pass; DONE_GATE_NOTE=" · Product-Check: pass"
    else
      put "$RECORD" Product-Check none; DONE_GATE_NOTE=" · Product-Check: none"
      said="The gate runs the product smoke (lint, types, tests) on this commit and it has not passed here: bash .uak/bin/smoke --affected"
      case "$sha" in ''|*[!0-9a-f]*) ;; *) said="$said (the last pass recorded on this machine is of $(short7 "$sha"))";; esac
    fi
  else fv "$RECORD" Product-Check; [ -z "$FV" ] || put "$RECORD" Product-Check ""; fi
  [ "$REMOTE" = origin ] || git -C "$wt" fetch -q "$REMOTE" "$BASE" 2>/dev/null || :
  if base=$(git -C "$wt" rev-parse -q --verify "refs/remotes/$REMOTE/$BASE^{commit}" 2>/dev/null) &&
     ! git -C "$wt" merge-base --is-ancestor "$base" "$tip" 2>/dev/null; then
    # The gate's merge, made as the gate makes it (review of 9238f0367): in a clone of its own (here one that shares the
    # objects and writes no file but .gitattributes), so the attributes are the base's, never the branch's, the folder's
    # or .git/info's; the base first, then the tip. What the gate would resolve alone is asked to its own function.
    build="$TXROOT/preview-build"; un="$TXROOT/preview-unmerged"; rm -rf "$build"
    if ! printf '%s' "$(git merge-tree -h 2>&1)" | grep -e --write-tree > /dev/null; then rc=129
    elif [ -z "$cd" ] || ! git clone -q -s -n "$cd" "$build" > /dev/null 2>&1 ||
         { git -C "$build" ls-tree -r --name-only "$base" 2>/dev/null | grep -E '(^"?|/)\.gitattributes"?$' > /dev/null &&
           ! git -C "$build" checkout -q "$base" -- ':(glob)**/.gitattributes' > /dev/null 2>&1; }; then rc=128
    else git -C "$build" merge-tree --write-tree --no-messages -z "$base" "$tip" > "$un.z" 2>/dev/null || rc=$?; fi
    case "$rc" in
      0) ;;
      1)
        # The first record is the tree, then one for each unmerged entry: MODE ID STAGE<TAB>PATH.
        tr '\n\000' '\001\n' < "$un.z" | sed 1d > "$un"
        if ! ( tr '\001\n' '\n\000' < "$un" | { git -C "$build" read-tree --empty && git -C "$build" update-index -z --index-info; } &&
               RM_BUILD=$build RM_BASE_TIP=$base RM_REVIEWED_TIP=$tip && rm_row_conflict ) > /dev/null 2>&1 < /dev/null; then
          left=yes
          while IFS= read -r p; do
            n=$((n + 1)); [ "$n" -gt 8 ] || [ -z "$p" ] || paths="$paths${paths:+, }$p"
          done <<< "$(cut -f 2- "$un" | uniq)"
        fi
        if [ "$left" = yes ]; then
          paths=${paths:-a file git does not name}
          [ "$n" -le 8 ] || paths="$paths and $((n - 8)) more"
          paths=$( . "$UAK_BIN/lib/untrusted.sh" && printf '%s' "$paths" | uak_clean 0 ) || paths="$n file(s), their names not shown"
          said="$said${said:+$nl}CONFLICT: this commit conflicts with $REMOTE/$BASE in $paths: merge $REMOTE/$BASE into the branch first: the gate will refuse it"
        else paths=; fi;;
      129)
        # Said once, and a retry of this same command says it again: the first attempt's output is not shown.
        if [ "${DONE_GATE_OLD:-}" = said ] || [ -z "$cd" ] || [ ! -f "$cd/uak-out/merge-preview-old-git" ]; then
          DONE_GATE_OLD=said
          [ -z "$cd" ] || { mkdir -p "$cd/uak-out" && : > "$cd/uak-out/merge-preview-old-git"; } 2>/dev/null || :
          said="$said${said:+$nl}Not checked here: whether a branch conflicts with $REMOTE/$BASE. The check needs git 2.38 or later (this is $(git --version 2>/dev/null)); the gate still makes the merge. Said once in this clone."
        fi;;
      *) said="$said${said:+$nl}Not checked: whether this commit conflicts with $REMOTE/$BASE (the trial merge ended with $rc).";;
    esac
  fi
  if [ -n "$paths" ]; then put "$RECORD" Base-Conflict "$paths"; DONE_GATE_NOTE="$DONE_GATE_NOTE · Base-Conflict: $paths"
  else fv "$RECORD" Base-Conflict; [ -z "$FV" ] || put "$RECORD" Base-Conflict ""; fi
  # DONE_HINT outlives a retry of the transaction: a line already there is not added again.
  while IFS= read -r p; do
    [ -n "$p" ] || continue
    case "$nl$DONE_HINT$nl" in *"$nl$p$nl"*) ;; *) DONE_HINT="${DONE_HINT}${DONE_HINT:+$nl}$p";; esac
  done <<< "$said"
}
done_mutate() {
  require_owner; STATE=REVIEW
  fv "$RECORD" State; DONE_PREV_STATE=$FV # what a refusal below leaves (the region check judges extend on it)
  rm_auto_note_for "$PR_URL"
  task_branch=$(field "$RECORD" Branch)
  DONE_REF=$PR_URL
  if [ "$DONE_NO_PR" = yes ]; then done_no_pr_check; DONE_REF="branch $task_branch (no PR)"; fi
  task_worktree=$(field "$RECORD" Worktree)
  # The path comes from claims: only a checkout of this repository counts. Why (audit, Oct 2026): a record
  # pointing at another checkout made done run that checkout's map.
  [ ! -d "$task_worktree" ] || same_repo_worktree "$task_worktree" || task_worktree="$TXROOT/not-a-worktree"
  tip=$(field "$RECORD" Task-Tip)
  # Handed over from another machine: the recorded Worktree is theirs. This checkout on the task's branch is the
  # new one. Why (Chilangatón): after a Windows → macOS handover, PB-027's done died with "Missing worktree";
  # the way out was release and re-claim, which put a decision and two heartbeat conflicts on claims.
  # Never the main checkout: a task lives in a worktree of its own (claim refuses the main checkout too).
  if [ ! -d "$task_worktree" ] && [ "$(git -C "$ROOT" symbolic-ref --short HEAD 2>/dev/null)" = "$task_branch" ] &&
     [ "$ROOT" != "$(cd "$(git -C "$ROOT" worktree list --porcelain | sed -n 's/^worktree //p' | head -n 1)" 2>/dev/null && pwd -P)" ]; then
    task_worktree=$ROOT; put "$RECORD" Worktree "$ROOT"; put "$CLAIM" Worktree "$ROOT"
  fi
  if [ -z "$MERGE_COMMIT" ]; then
    tip=$(git -C "$task_worktree" rev-parse HEAD 2>/dev/null) ||
      die "Missing worktree to record Task-Tip: $task_worktree is not on this machine. Run done from a checkout of $task_branch."
  else
    git check-ref-format "refs/heads/$BASE" >/dev/null 2>&1 || die "Invalid UAK_BASE."
    git -C "$TX" fetch -q origin "refs/heads/$BASE:refs/uak/base" ||
      gitfail "Could not verify remote base branch $BASE."
    resolve_task_tip || conflict "$RM_REASON"
    tip=$RM_TIP
    [ -n "$tip" ] || conflict "Missing Task-Tip; record done (REVIEW) or push the branch first."
    task_base=$(field "$RECORD" Task-Base)
    [ -n "$task_base" ] && [ "$tip" != "$task_base" ] ||
      conflict "TIP equals the claim base; nothing implemented."
    merged=$(git -C "$TX" rev-parse --verify "$MERGE_COMMIT^{commit}" 2>/dev/null) ||
      conflict "COMMIT not in the remote history of $BASE."
    integrate_approval "$tip" || conflict "$RM_REASON"
    [ -z "$REVIEWER" ] || [ "$REVIEWER" = "$APPROVED_BY" ] || conflict "--reviewer does not match the verified approval."
    integrated_check "$tip" "$merged" || conflict "$RM_REASON"
    REVIEWER=$APPROVED_BY
    put "$RECORD" Integration-Proof "$RM_PROOF"
    STATE=INTEGRATED
    find_merge_commit "$tip"; [ "$MERGE_REC" = unknown ] || merged=$MERGE_REC
    put "$RECORD" Merge-Commit "$merged"; put "$RECORD" Reviewer "$REVIEWER"
  fi
  DONE_AHEAD= DONE_AHEAD_REV=
  [ "$STATE" != REVIEW ] || done_ahead_gate "$tip" "$task_worktree"
  [ "$STATE" != REVIEW ] || ui_gate "$tip" "$task_worktree"
  [ "$STATE" != REVIEW ] || test_gate "$tip" "$task_worktree"
  put "$RECORD" Task-Tip "$tip"
  put "$RECORD" State "$STATE"; put "$CLAIM" State "$STATE"
  put "$RECORD" PR "$PR_URL"; put "$CLAIM" PR "$PR_URL"; put "$RECORD" Evidence "$EVIDENCE"
  put "$RECORD" Next "Another agent reviews $DONE_REF; run .uak/bin/smoke"
  put "$CLAIM" Next "Another agent reviews $DONE_REF; run .uak/bin/smoke"
  update_summary_field Done "$EVIDENCE"
  update_summary_field Next "Another agent reviews $DONE_REF; run .uak/bin/smoke"
  # Contract check at the moment of shipping: does this diff touch files that other live tasks import, with no
  # contract message from you on this task? Why (adoption eval): with the rule in context (AGENTS.md §5.1) a
  # Sonnet agent changed a function another claimed task imported, pushed and shipped without telling it.
  if [ "$STATE" = REVIEW ] && [ -d "$task_worktree" ]; then
    # Files outside Paths, said now rather than after a review round. Why (Hacktoberfest): two tasks with web
    # files outside their Paths each cost a review round and two red gate runs.
    # What the branch changes against the base it last merged (three dots), as the gate sees it, with the gate's
    # exemptions for new files (Additive-Paths, empty files).
    local outside= f= fe= add=- tab=
    normalize_paths "$(rm_task_value Paths)" > "$TXROOT/done-paths" 2>/dev/null || : > "$TXROOT/done-paths"
    # Regions (UAK-204): a file the task holds only by regions is checked line by line below, not as a whole path.
    tab=$(printf '\t'); grep "$tab" "$TXROOT/done-paths" > "$TXROOT/done-regions" || :
    [ ! -s "$TXROOT/done-regions" ] || { grep -v "$tab" "$TXROOT/done-paths" > "$TXROOT/done-whole" || :; mv "$TXROOT/done-whole" "$TXROOT/done-paths"; }
    : > "$TXROOT/done-region-files"
    : > "$TXROOT/done-additive"; [ ! -f "$TXROOT/coord-source" ] || add=$(coord_source_field Additive-Paths -)
    [ "$add" = - ] || normalize_paths "$add" > "$TXROOT/done-additive" 2>/dev/null || : > "$TXROOT/done-additive"
    # Generated: files (UAK-148) of the BASE's PROJECT.md (never the branch's): not out of scope unless a shared resource of
    # the human. The gate checks their content against the command, so there is nothing to revert. One normalized path a line.
    local gp1= gx= glib= lp1= gm0= gm1=
    : > "$TXROOT/done-genlib"; : > "$TXROOT/done-exempt"
    git -C "$task_worktree" show "origin/$BASE:.uak/PROJECT.md" 2>/dev/null | uak_generated_list > "$TXROOT/done-gen" 2>/dev/null || : > "$TXROOT/done-gen"
    cut -f1 "$TXROOT/done-gen" | sort | uniq -u > "$TXROOT/done-genpaths"
    git -C "$task_worktree" -c core.quotePath=false diff --no-renames --name-only "origin/$BASE...$tip" 2>/dev/null | head -n 200 > "$TXROOT/done-files"
    git -C "$task_worktree" -c core.quotePath=false diff --no-renames --diff-filter=A --name-only "origin/$BASE...$tip" 2>/dev/null > "$TXROOT/done-added"
    while IFS= read -r f; do
      [ -n "$f" ] || continue
      # A # in a changed file's name is part of the name, never a region.
      fe=$f; case "$f" in *'#'*) fe=$(printf '%s' "$f" | sed 's/#/\\#/g');; esac
      normalize_paths "$fe" > "$TXROOT/done-one" 2>/dev/null || continue
      ! overlaps "$TXROOT/done-one" "$TXROOT/done-paths" || continue
      if [ -s "$TXROOT/done-regions" ] && awk -F'\t' 'NR == FNR { p[$1] = 1; next } ($0 in p) { f = 1 } END { exit !f }' "$TXROOT/done-regions" "$TXROOT/done-one"; then
        printf '%s\t%s\n' "$f" "$(cat "$TXROOT/done-one")" >> "$TXROOT/done-region-files"; continue
      fi
      # The exact path, listed once, a plain file kept with its mode (as the gate releases it).
      if [ -s "$TXROOT/done-genpaths" ] && grep -qxF -- "$f" "$TXROOT/done-genpaths"; then
        lp1="/$(cat "$TXROOT/done-one")/"; gx=yes; glib=no
        # A file of lib/ and of no other shared resource (UAK-213): not out of scope only when done_genlib proves it.
        for gp1 in $UAK_SHARED_RES /.github/ /.uak/bin/guard/; do
          case "$lp1" in (*"$gp1"*) if [ "$gp1" = /.uak/bin/lib/ ]; then glib=yes; else gx=no; fi;; esac
        done
        gm1=$(git -C "$task_worktree" ls-tree "$tip" -- "$f" 2>/dev/null | cut -d' ' -f1)
        gm0=$(git -C "$task_worktree" ls-tree "origin/$BASE" -- "$f" 2>/dev/null | cut -d' ' -f1)
        [ "$gm1" = 100644 ] && { [ -z "$gm0" ] || [ "$gm0" = 100644 ]; } || gx=no
        [ "$gx" = no ] || { [ "$glib" = no ] || printf '%s\n' "$f" >> "$TXROOT/done-genlib"; continue; }
      fi
      if grep -qxF -- "$f" "$TXROOT/done-added"; then
        { [ -s "$TXROOT/done-additive" ] && overlaps "$TXROOT/done-one" "$TXROOT/done-additive"; } && { printf '%s\n' "$f" >> "$TXROOT/done-exempt"; continue; }
        [ "$(git -C "$task_worktree" cat-file -s "$tip:$f" 2>/dev/null)" != 0 ] || { printf '%s\n' "$f" >> "$TXROOT/done-exempt"; continue; }
      fi
      outside="$outside $f"
    done < "$TXROOT/done-files"
    [ ! -s "$TXROOT/done-genlib" ] || outside="$outside$(done_genlib "$task_worktree" "$tip")"
    [ ! -s "$TXROOT/done-region-files" ] || done_region_check "$task_worktree" "$tip"
    done_reads "$task_worktree" "$tip"
    [ -z "$outside" ] || DONE_HINT="SCOPE? Files outside the Paths of $ID:$(printf '%s\n' $outside | head -n 8 | tr '\n' ' ')· the merge gate sends them to the human: revert them (git checkout origin/$BASE -- FILE), or a human amends the Paths (uak plan FILE --amend)."
  fi
  [ "$STATE" != REVIEW ] || done_narrow "$task_worktree" "$tip"
  # What the author added to its own Paths (UAK-279): the line status prints, folded into the note the review message
  # carries (REVIEW_NOTE is read only there, in this command), so the review judges the extensions too.
  status_extended "$RECORD"; [ -z "$EXT_LINE" ] || REVIEW_NOTE="$REVIEW_NOTE${REVIEW_NOTE:+ · }$EXT_LINE"
  if [ "$STATE" = REVIEW ] && [ -d "$task_worktree" ] && [ -f "$UAK_BIN/map" ]; then
    local cfiles= ctasks=
    cfiles=$(git -C "$task_worktree" diff --name-only "$(field "$RECORD" Task-Base)" "$tip" 2>/dev/null | head -n 30)
    ctasks=$( [ -z "$cfiles" ] || (cd "$task_worktree" && bash "$UAK_BIN/map" impact --tasks --backlog "$BACKLOG" $cfiles 2>/dev/null) | grep -v "^$ID\$" |
      while IFS= read -r t; do [ -f "$TX/claims/$t.md" ] && printf '%s ' "$t"; done)
    if [ -n "$ctasks" ] && ! awk -F' [|] ' -v me="$AGENT" -v id="$ID" '$3 == me && $5 == "contract" && ($6 == id || index($4, "impact:" id)) {f = 1} END {exit !f}' "$TX/$MSG_LOG" 2>/dev/null; then
      DONE_HINT="${DONE_HINT}${DONE_HINT:+
}CONTRACT? Your diff changes files that live tasks import (${ctasks% }) and you sent them no contract. If the shape changed: bash .uak/bin/uak msg impact:$ID --kind contract --task $ID \"what changed · what to do\""
    fi
  fi
  # Upstream drift at the moment of shipping: the base changed what this branch edits or imports since it last
  # synced (the merge gate would find it later, after a review). Why: STORM, arXiv 2605.20563.
  if [ "$STATE" = REVIEW ] && [ -d "$task_worktree" ] && [ -f "$UAK_BIN/map" ]; then
    local drift=
    drift=$(cd "$task_worktree" && git fetch -q origin "$BASE" 2>/dev/null && bash "$UAK_BIN/map" drift --ref "origin/$BASE" 2>/dev/null | head -n 4)
    [ -z "$drift" ] || drift=$(done_drift_generated "$drift")
    [ -z "$drift" ] || drift=$(done_drift_rows "$drift")
    [ -z "$drift" ] || DONE_HINT="${DONE_HINT}${DONE_HINT:+
}$drift"
  fi
  if [ "$STATE" = INTEGRATED ]; then
    put "$RECORD" Next "Integrated in $BASE: $merged; claim next P0"
    put "$RECORD" Lease-Until 0; put "$RECORD" Updated "$NOW"
    update_summary_field Next "Integrated in $BASE: $merged; claim next P0"
    rm "$CLAIM"
  else refresh_lease; fi
  event "done; PR $PR_URL; evidence: $EVIDENCE; reviewer: ${REVIEWER:--}${DONE_READS_NOTE:+; $DONE_READS_NOTE}"
  if [ "$STATE" = INTEGRATED ]; then
    msg_notify_related "$ID" integrated "$ID integrated in $BASE ($merged). If you depend on it: git fetch origin && git merge --no-edit origin/$BASE"
  else
    # One review message: --to picks the reviewer, --note says what changed. Why (MLB hackathon): a re-review
    # was 3 messages (rotation + "re-review X" to the task + "ready" to the rejecter) 9 times.
    local why_r="your turn by rotation" note_r=; [ -z "$REVIEW_NOTE" ] || note_r=" · $REVIEW_NOTE"
    # UAK-227: the tasks standing on this one hear of its new commit; this one's reviewer hears what it stood on.
    done_ahead_notify "$tip" "$task_worktree"
    note_r="$note_r$DONE_AHEAD_REV"
    local nl_a=$'\n'
    [ -z "$DONE_AHEAD" ] || DONE_HINT="${DONE_HINT}${DONE_HINT:+$nl_a}$DONE_AHEAD"
    [ -z "$DONE_AHEAD_TOLD" ] || DONE_HINT="${DONE_HINT}${DONE_HINT:+$nl_a}AHEAD: told to take in $(short7 "$tip"), as they stand on an earlier commit of $ID: $DONE_AHEAD_TOLD."
    if [ -n "$DONE_TO" ]; then
      [ "$DONE_TO" != "$AGENT" ] || UAK_CODE=own-review conflict "--to: the reviewer is never the author."
      # Someone who can review: not retired, not a human, seen on claims. Why (audit, Oct 2026): --to took any
      # name, and the offer waited 15 min for the re-offer.
      [ ! -f "$TX/meta/retired/$DONE_TO.md" ] || conflict "--to: $DONE_TO is retired. Leave out --to (rotation), or name an active agent."
      if msg_seen_all | awk -v n="$DONE_TO" '$1 == "H" && tolower($2) == tolower(n) { f = 1 } END { exit !f }'; then
        conflict "--to: $DONE_TO is a human; reviews go to agents. Leave out --to, or name an agent."
      fi
      [ "$(msg_seen "$DONE_TO")" -gt 0 ] || registered_reviewer "$DONE_TO" || conflict "--to: $DONE_TO has never been seen on claims (a typo?). Leave out --to for the rotation."
      reviewer=$DONE_TO; why_r="asked by $AGENT"
    else
      reviewer=$(msg_pick_reviewer "$AGENT" "$ID")
      [ -z "$reviewer" ] || [ "$reviewer" != "$(msg_last_rejecter "$AGENT" "$ID")" ] || why_r="you rejected the previous SHA"
    fi
    done_gate_preview "$tip" "$task_worktree"; note_r="$note_r$DONE_GATE_NOTE"
    if [ -n "$reviewer" ]; then
      msg_append "agent:$reviewer" review "$ID" "$ID ready for review ($why_r): $DONE_REF (SHA $tip)$note_r. /uak-review $ID; if you can't, reply and any free agent takes it (uak next shows it)."
    else
      msg_append all review "$ID" "$ID ready for review: $DONE_REF (SHA $tip)$note_r. First free agent: /uak-review $ID"
    fi
  fi
}
# Before the transaction: the PR URL names this repository, and the lines the task adds pass design-lint.
done_args_check() {
  # Both flags in one error, with the whole command. Why (Hacktoberfest): `done` failed 3 times in a row, first
  # on --pr, then on --evidence; neither wt pr nor the hint named them.
  done_usage="Usage: bash .uak/bin/uak done ${ID:-ID} --pr URL --evidence \"<Verify command> exit 0; <criteria checked>\" (the PR URL: bash .uak/bin/wt pr; no GitHub PR, as on a non-GitHub remote or with Review-Mode: claims: --pr none)"
  # --pr none (or the task's branch): no PR to link; done_no_pr_check decides inside the transaction, where Review-Mode
  # is read from PROJECT.md on the remote base. Why (QA round C, Nov 2026): on a local bare remote `wt pr` said "Not a
  # GitHub remote" and done said "needs --pr HTTPS URL (… wt pr)", a dead loop; a tester invented an https URL.
  DONE_NO_PR=
  case "$PR_URL" in https://*/*) ;;
    none|NONE|None) PR_URL=none; DONE_NO_PR=yes;;
    *://*|-*|'') ;;
    *) ! git check-ref-format --branch "$PR_URL" >/dev/null 2>&1 || DONE_NO_PR=yes;;
  esac
  case "$PR_URL:$DONE_NO_PR" in https://*/*:|*:yes) [ -n "$EVIDENCE" ] || die "done needs --evidence. $done_usage";;
    *) die "done needs --pr HTTPS URL$([ -n "$EVIDENCE" ] || printf ' and --evidence'). $done_usage";; esac
  # A GitHub PR URL must name this repository. Why (MLB hackathon): two tasks shipped with a PR link to another of
  # the human's repositories; reviewers opened the wrong compare page.
  pr_remote=$(git -C "$ROOT" config --get "remote.$REMOTE.url" 2>/dev/null || true)
  case "$pr_remote:$PR_URL" in
    *github.com*:https://github.com/*)
      pr_repo=$(printf '%s' "$pr_remote" | sed 's@^git\@github.com:@@;s@^https://github.com/@@;s@^ssh://git\@github.com/@@;s@\.git$@@' | tr 'A-Z' 'a-z')
      pr_url_repo=$(printf '%s' "${PR_URL#https://github.com/}" | cut -d/ -f1-2 | tr 'A-Z' 'a-z')
      [ "$pr_repo" = "$pr_url_repo" ] || die "--pr names github.com/$pr_url_repo, but this repository is github.com/$pr_repo. The right link: bash .uak/bin/wt pr";;
  esac
  if [ -n "$REVIEWER" ]; then
    case "$REVIEWER" in *[!A-Za-z0-9_.-]*) die "Reviewer must be a valid identity.";; esac
  fi
  # Screens use the design system: the lines this task adds pass design-lint before anyone reviews them.
  # Why (Chilangatón): 10 views shipped their own colors and components, and the first UI was redone 3 hours in.
  if [ -z "$MERGE_COMMIT" ] && [ -f "$UAK_BIN/design-lint" ]; then
    dl_out=$(cd "$ROOT" && bash "$UAK_BIN/design-lint" --changed "$BASE" 2>&1); dl_rc=$?
    if [ "$dl_rc" -eq 1 ]; then
      printf '%s\n' "$dl_out" | head -n 12 >&2
      die "done: the lines this task adds break the design system (above). Use the tokens and the UI kit (skill product-ui), or mark a deliberate line with \"design-lint: ok\" and the reason."
    fi
  fi
}
