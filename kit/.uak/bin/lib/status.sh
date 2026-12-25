# Reads: status, digest, a task's detail, and the de-duplication of repeated reads in one session.
# Sourced by .uak/bin/uak (docs/ARCHITECTURE.md: where to change what). Bash 3.2+, POSIX tools.

# Failed checks pr-sync told about task $1 since $2 (the epoch the tip was recorded with `done`): RS_CI is the first
# name, plus " +N" for N more, RS_CI_AT when the first one was told. pr-sync stores only failures, per check name and
# without a SHA, as a message from `github` to task:ID ("#N CI failed: NAME URL"); the time of that message against the
# time of the tip is what ties a failure to this tip: a failure told before the tip was pushed again does not count.
# A later green run leaves no trace (pr-sync does not record passes), so a failure stays until the next `done`.
review_ci_failed() {
  local l= r= t= from= to= kind= task= text= seg= name= names= n=0
  RS_CI= RS_CI_AT=0 RS_CI_N=0
  [ -f "$TX/$MSG_LOG" ] || return 0
  while IFS= read -r l || [ -n "$l" ]; do
    case "$l" in "- "[0-9]*" | "[0-9]*" | github | "*"CI failed: "*) ;; *) continue;; esac
    r=${l#* | }; t=${r%% | *}; r=${r#* | }; from=${r%% | *}; r=${r#* | }; to=${r%% | *}; r=${r#* | }
    kind=${r%% | *}; r=${r#* | }; task=${r%% | *}; text=${r#* | }
    [ "$task" = "$1" ] && [ "$t" -ge "$2" ] 2>/dev/null || continue
    while :; do
      case "$text" in *"CI failed: "*) ;; *) break;; esac
      text=${text#*CI failed: }; name=${text%% https://*}; name=${name%% · *}
      case "|$names|" in *"|$name|"*) continue;; esac
      names="$names|$name"; n=$((n + 1))
      [ "$n" -gt 1 ] || { RS_CI=$name; RS_CI_AT=$t; }
    done
  done < "$TX/$MSG_LOG"
  RS_CI_N=$n
  [ "$n" -le 1 ] || RS_CI="$RS_CI +$((n - 1))"
}
# One derived sub-state per task in REVIEW, from what claims already hold (no new stored state): the task's Task-Tip, the
# last verdict (reviews/ID.md), a live reviewer lock (reviews/ID.reviewing), the human merge queue (queue/ID.md), the
# failed checks pr-sync told (messages from github) and the worklog (every `done` and `review` event). Sets RS_TEXT (the words every
# surface prints: the dashboard's engine computes the same ones, test_review_substates compares them), RS_SINCE (epoch it began),
# RS_ROUNDS (review verdicts so far), RS_REJECTS, RS_LATE (yes: it sat longer than the review lease).
# Builtins only: status runs this per REVIEW task and its process count is tested.
# Why (the human, 2026-11-21): "a veces esta en In review por horas y visualmente no sabes si hubo un rejected, esta en
# CI o lo que sea"; v6.6: UAK-111 and UAK-114 went through a reject and several rounds under one REVIEW label.
review_substate() {
  local id=$1 tip= rsha= verdict= rtime= wl= line= t= rest= last_done=0 lock_who= lock_sha= lock_until= lock_start= qs= reason= qtime= lease=
  RS_TEXT= RS_SINCE=0 RS_ROUNDS=0 RS_REJECTS=0 RS_LATE=no
  fv "$TX/tasks/$id.md" Task-Tip; tip=$FV
  fv "$TX/tasks/$id.md" Worklog; wl=$FV
  fv "$TX/tasks/$id.md" Updated; last_done=$FV
  case "$last_done" in ''|*[!0-9]*) last_done=0;; esac
  if [ -n "$wl" ] && [ -f "$TX/$wl" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      case "$line" in "- "[0-9]*" | "*) ;; *) continue;; esac
      t=${line#- }; t=${t%% *}; rest=${line#*|}; rest=${rest#*|}; rest=${rest#*|}; rest=${rest# }
      case "$rest" in
        "done;"*) last_done=$t;;
        "review; reject;"*) RS_ROUNDS=$((RS_ROUNDS + 1)); RS_REJECTS=$((RS_REJECTS + 1));;
        "review; "*) RS_ROUNDS=$((RS_ROUNDS + 1));;
      esac
    done < "$TX/$wl"
  fi
  fv "$TX/reviews/$id.md" SHA; rsha=$FV
  fv "$TX/reviews/$id.md" Verdict; verdict=$FV
  fv "$TX/reviews/$id.md" Reviewed; rtime=$FV; case "$rtime" in ''|*[!0-9]*) rtime=$last_done;; esac
  fv "$TX/reviews/$id.reviewing" Reviewer; lock_who=$FV
  fv "$TX/reviews/$id.reviewing" SHA; lock_sha=$FV
  fv "$TX/reviews/$id.reviewing" Until; lock_until=$FV; case "$lock_until" in ''|*[!0-9]*) lock_until=0;; esac
  fv "$TX/reviews/$id.reviewing" Started; lock_start=$FV; case "$lock_start" in ''|*[!0-9]*) lock_start=$last_done;; esac
  if [ -n "$rsha" ] && [ "$rsha" = "$tip" ] && [ "$verdict" = approve ]; then
    fv "$TX/queue/$id.md" State; qs=$FV
    fv "$TX/queue/$id.md" Reason; reason=$FV
    fv "$TX/queue/$id.md" Updated; qtime=$FV; case "$qtime" in ''|*[!0-9]*) qtime=$rtime;; esac
    review_ci_failed "$id" "$last_done"
    if [ "$qs" = HUMAN ]; then RS_TEXT="approved, waiting for a human merge${reason:+: $reason}"; RS_SINCE=$qtime
    elif [ -n "$RS_CI" ]; then RS_TEXT="approved, CI failed: $RS_CI"; RS_SINCE=$RS_CI_AT
    else RS_TEXT="approved, waiting for the owner to merge"; RS_SINCE=$rtime; fi
  elif [ -n "$rsha" ] && [ "$rsha" = "$tip" ]; then
    RS_TEXT="changes requested (round $RS_ROUNDS)"; RS_SINCE=$rtime
  elif [ -n "$lock_who" ] && [ "$lock_sha" = "$tip" ] && [ "$NOW" -lt "$lock_until" ]; then
    RS_TEXT="in review by $lock_who"; RS_SINCE=$lock_start
  elif [ -n "$rsha" ]; then
    RS_TEXT="re-review (round $((RS_ROUNDS + 1)))"; RS_SINCE=$last_done
  else
    RS_TEXT="waiting for a reviewer"; RS_SINCE=$last_done
  fi
  lease=${REVIEW_LEASE:-0}; case "$lease" in ''|*[!0-9]*) lease=0;; esac
  if [ "$lease" -gt 0 ] && [ "$RS_SINCE" -gt 0 ] && [ $((NOW - RS_SINCE)) -gt "$lease" ]; then RS_LATE=yes; fi
  return 0
}
# Seconds as the board writes them: 45 s, 12 min, 3 h 05 min, 2 d 04 h.
review_age() {
  local s=$1; [ "$s" -ge 0 ] 2>/dev/null || s=0
  if [ "$s" -lt 90 ]; then RS_AGE="$s s"
  elif [ "$s" -lt 5400 ]; then RS_AGE="$(((s + 30) / 60)) min"
  elif [ "$s" -lt 172800 ]; then RS_AGE="$((s / 3600)) h $(printf %02d $(((s % 3600) / 60))) min"
  else RS_AGE="$((s / 86400)) d $(printf %02d $(((s % 86400) / 3600))) h"; fi
}
# "text · 12 min · 2 rejects · OVER the review lease": the line `status` and `status --task` print.
review_line() {
  review_substate "$1"; review_age $((NOW - RS_SINCE))
  RS_LINE="$RS_TEXT · $RS_AGE"
  [ "$RS_REJECTS" -eq 0 ] || RS_LINE="$RS_LINE · $RS_REJECTS reject$([ "$RS_REJECTS" -eq 1 ] || printf s)"
  [ "$RS_LATE" != yes ] || RS_LINE="$RS_LINE · OVER the review lease"
}
# The review lease the way `uak status` takes it (uak-coordination): UAK_LEASE_SECONDS wins over Lease-Seconds of the
# project config $1 (default 1800), Review-Lease-Seconds is that file's or 4 x the lease. Into LEASE and REVIEW_LEASE;
# a value that is not a positive integer falls back to the default (status dies on it, a board must still print).
review_lease_of() {
  local lease=${UAK_LEASE_SECONDS:-}
  case "$lease" in ''|*[!0-9]*|0) uak_cfg_var "$1" Lease-Seconds 1800; lease=$CFG;; esac
  case "$lease" in ''|*[!0-9]*|0) lease=1800;; esac
  LEASE=$lease
  uak_cfg_var "$1" Review-Lease-Seconds $((lease * 4)); REVIEW_LEASE=$CFG
  case "$REVIEW_LEASE" in ''|*[!0-9]*) REVIEW_LEASE=$((lease * 4));; esac
}
# What `uak board` prints after each REVIEW task (UAK-134): "ID<TAB>the line status prints" from a claims checkout $1 at epoch $2,
# the lease from the project config file $3 (the copy of PROJECT.md the board resolved from its fetch). Sourced by bin/board with
# lib/core.sh and lib/config.sh; no clone, no fetch. Free text loses its tabs and newlines (UAK-145): the first tab ends the ID.
board_substates() {
  local f= id=
  TX=$1; NOW=$2; MSG_LOG=inbox/log.md
  review_lease_of "$3"
  for f in "$TX"/tasks/*.md; do
    [ -f "$f" ] || continue
    fv "$f" State; [ "$FV" = REVIEW ] || continue
    fv "$f" ID; id=$FV; review_line "$id"
    RS_LINE=${RS_LINE//$'\t'/ }; RS_LINE=${RS_LINE//$'\n'/ }; RS_LINE=${RS_LINE//$'\r'/ }
    printf '%s\t%s\n' "$id" "$RS_LINE"
  done
}
# Who ran the task, on which harness and model, from the task-session records (UAK-118): "agent-1 codex/model-a; ...".
review_harnesses() {
  local d= f= who= h= m= seen=
  RS_HARNESS=
  for d in "$TX/meta/task-sessions/$1"/agent-*; do
    [ -d "$d" ] || continue
    who=${d##*/agent-}; h= m=
    for f in "$d"/session-*.md; do [ -f "$f" ] || continue; fv "$f" Harness; h=$FV; fv "$f" Model; m=$FV; done
    [ -n "$h$m" ] || continue
    RS_HARNESS="$RS_HARNESS${RS_HARNESS:+; }$who ${h:-unknown}/${m:-unknown}"
  done
}
# The task's Reads (UAK-207) and, while it is live, what of them changed between the base it was claimed on and the base
# now: the same READ-CHANGED / READ-UNKNOWN lines `done` prints, from this machine's checkout (its worktree when it is
# here) after one fetch. A landed task shows what its merge recorded. Nothing at all for a task with no Reads.
status_reads() { # $1 the state
  local rd= repo= lines=
  rd=$(task_field Reads); [ -n "$rd" ] || return 0
  say "Reads: $rd"
  case "$1" in
    CLAIMED|BLOCKED|REVIEW)
      repo=$ROOT; fv "$RECORD" Worktree
      [ -z "$FV" ] || [ ! -d "$FV" ] || ! same_repo_worktree "$FV" || repo=$FV
      git -C "$repo" fetch -q "${REMOTE:-origin}" "$BASE" 2>/dev/null || :
      if normalize_paths "$rd" > "$TXROOT/status-reads" 2>/dev/null; then
        fv "$RECORD" Task-Base
        lines=$(reads_compare "$repo" "$FV" "$(git -C "$repo" rev-parse -q --verify "refs/remotes/${REMOTE:-origin}/$BASE^{commit}" 2>/dev/null)" "$TXROOT/status-reads")
      else lines="READ-UNKNOWN Reads: it does not parse; nothing it names was compared"; fi
      if [ -n "$lines" ]; then say "$lines"; else say "READS: none of them changed since the claim"; fi;;
    INTEGRATED) fv "$RECORD" Reads-Changed; [ -z "$FV" ] || say "Reads-Changed (after the approval, at the merge): $FV";;
  esac
}
# What a live task holds after its hand-in (UAK-226, lib/done.sh held_paths): what it holds and since when, what it held,
# the parts another task took since (done refuses a change there), or why it keeps all of its Paths. Nothing for a task
# that was never handed in.
status_holds() { # $1 the state
  local c="$TX/claims/$ID.md" nar= line= owner=
  [ -f "$c" ] || return 0
  nar=$(field "$c" Narrowed)
  if [ -z "$nar" ]; then
    line=$(field "$c" Not-Narrowed)
    [ -z "$line" ] || [ "$1" != REVIEW ] || say "Holds: all of its Paths (not narrowed: $line)"
    return 0
  fi
  [ "$1" = REVIEW ] || return 0
  held_paths_var "$c"
  if [ "$HP_BACK" = yes ]; then
    say "Holds: ${HP:-nothing} (after the reject of epoch $HR_AT: what it changed, and back what nobody holds; it held: $(field "$c" Held))"
  else
    say "Holds: ${HP:-nothing} (narrowed at the hand-in, epoch $nar; it held: $(field "$c" Held))"
  fi
  line=$(field "$c" Not-Narrowed); [ -z "$line" ] || say "Not narrowed again: $line"
  held_lost "$c" | while IFS="$(printf '\t')" read -r line nar owner; do
    say "Lost: $line ($nar, $owner holds it since the hand-in of $ID freed it; done refuses a change there: uak wait $nar --for free $line)"
  done
}
# A task and the handed-in work it depends on (UAK-227). Not claimed: "Starts on: DEP at SHA (branch B; …)" when it may
# start ahead now (`wt new` reads that line to make the branch from SHA). Claimed: what it stands on, what to take in, why
# it is BLOCKED. In REVIEW or later: what it stood on, and that those commits are not under its review.
status_ahead() { # $1 the state
  local on= ac= st= m= take= lost= res= d= one= bad= tip=
  case "$1" in
    AVAILABLE)
      for d in $(dep_ids "$(task_field "Depends on")"); do
        fv "$TX/tasks/$d.md" State
        case "$FV" in INTEGRATED) ;; REVIEW) [ -z "$one" ] && one=$d || bad=yes;; *) bad=yes;; esac
      done
      # Its stderr is quiet: a depth the shell cannot hold is said by the claim (claim_ahead_check), never here.
      [ -n "$one" ] && [ -z "$bad" ] && ahead_target "$one" 2> /dev/null || return 0
      say "Starts on: $one at $AT_TIP (branch $AT_BRANCH; $one is handed in, not merged): bash .uak/bin/wt new $ID makes its branch from it; done waits for $one's merge."
      return 0;;
  esac
  fv "$RECORD" Ahead-On; on=$FV; [ -n "$on" ] || return 0
  fv "$RECORD" Ahead-Commit; ac=$FV; fv "$TX/tasks/$on.md" State; st=${FV:-AVAILABLE}; fv "$TX/tasks/$on.md" Merge-Commit; m=$FV
  case "$1" in
    CLAIMED|BLOCKED)
      if [ "$st" = INTEGRATED ]; then
        say "Stands on: $on's handed-in commit $(short7 "$ac") ($on is integrated in $(short7 "$m")): take the base in, then done: git fetch origin && git merge --no-edit origin/$BASE"
      else say "Stands on: $on's handed-in commit $(short7 "$ac") ($on is $st, not merged): done waits for $on's merge (uak wait $on --for integrated)"; fi
      fv "$RECORD" Ahead-Take; take=$FV
      [ -z "$take" ] || say "Take in: $(short7 "$take"), handed in by $on after $(short7 "$ac"): git fetch origin $(field "$TX/tasks/$on.md" Branch) && git merge --no-edit $take"
      fv "$RECORD" Ahead-Lost; lost=$FV; [ -z "$lost" ] || say "Blocked: $lost";;
    REVIEW|INTEGRATED)
      fv "$RECORD" Ahead-Result; res=$FV
      # The task's own tip in the command, never the word TIP (UAK-233); with no Task-Tip on record, its branch.
      fv "$RECORD" Task-Tip; tip=$FV; case "$tip" in ''|*[!0-9a-f]*) tip="origin/$(field "$RECORD" Branch)";; *) tip=$(short7 "$tip");; esac
      say "Stood on: $on's handed-in commit $(short7 "$ac") ($on is $st${m:+, merged in $(short7 "$m")}): its commits are $on's and not under this review; review git diff origin/$BASE...$tip${res:+ ($res)}";;
  esac
}
# What `uak next` adds for the agent's live task that stands on handed-in work (UAK-227), until it is done: the new commit
# of the dependency to take in, the base to merge once the dependency is integrated, why it is BLOCKED. A worktree of this
# machine that already holds the commit says nothing more.
next_ahead() {
  local c= id= on= st= take= m= wt= lost=
  [ -n "$AGENT" ] || return 0
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] || continue
    fv "$c" Owner; [ "$FV" = "$AGENT" ] || continue
    fv "$c" State; case "$FV" in CLAIMED|BLOCKED) ;; *) continue;; esac
    fv "$c" Ahead-On; on=$FV; [ -n "$on" ] || continue
    fv "$c" ID; id=$FV; fv "$c" Worktree; wt=$FV
    [ -n "$wt" ] && [ -d "$wt" ] && same_repo_worktree "$wt" || wt=
    fv "$c" Ahead-Lost; lost=$FV
    fv "$TX/tasks/$on.md" State; st=${FV:-AVAILABLE}
    if [ -n "$lost" ] && [ "$st" = CANCELLED ]; then
      say "AHEAD: $id is BLOCKED: $lost. $on never merges and the branch of $id carries its commits: its human decides (uak msg human \"$id stands on cancelled $on\")."
    elif [ -n "$lost" ] && [ "$st" != INTEGRATED ]; then
      say "AHEAD: $id is BLOCKED: $lost. Nothing of it can be handed in before $on is INTEGRATED: uak wait $on --for integrated (or give it up: uak release $id)."
    elif [ "$st" = INTEGRATED ]; then
      fv "$TX/tasks/$on.md" Merge-Commit; m=$FV
      [ -n "$wt" ] && git -C "$wt" merge-base --is-ancestor "$m" HEAD 2> /dev/null && continue
      say "AHEAD: $on is integrated ($(short7 "$m")): take the base in, then hand $id in: git fetch origin && git merge --no-edit origin/$BASE && git push"
    else
      fv "$c" Ahead-Take; take=$FV
      if [ -n "$take" ] && ! { [ -n "$wt" ] && git -C "$wt" merge-base --is-ancestor "$take" HEAD 2> /dev/null; }; then
        fv "$c" Ahead-Commit
        say "AHEAD: $on was handed in again at $(short7 "$take"); $id stands on $(short7 "$FV"). Take it in, a merge: git fetch origin $(field "$TX/tasks/$on.md" Branch) && git merge --no-edit $take"
      else
        say "AHEAD: $id stands on $on's handed-in work ($on is $st, not merged): done waits for its merge (uak wait $on --for integrated)."
      fi
    fi
  done
}
# What an author added to its own task (UAK-279): one line from the record's `Extended: ENTRY | NAME | EPOCH | WHY` lines
# (uak extend, UAK-278), EXT_LINE, empty when there are none. What an author typed is shown, never trusted: every control
# byte (ESC, a CR, DEL, the C1 ones) is a ?, an entry is cut at 120 characters, a name at 60, a why at 160, and five entries
# are shown, the rest counted. Only the shell reads it (no process), as print_task is the hot path of status; done puts the
# same line in its message to the reviewer.
status_extended() { # $1 the task record, --prepare to share print_task's existing awk
  local line=
  EXT_LINE= EXT_AWK=
  [ -f "$1" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in 'Extended: '*) break;; esac
  done < "$1"
  case "$line" in 'Extended: '*) ;; *) return 0;; esac
  . "${UAK_BIN:-${BASH_SOURCE[0]%/lib/*}}/lib/untrusted.sh" || return 1
  # Only the last input is the record. Take three delimiters, preserving any more in the reason.
  EXT_AWK="$UAK_CLEAN_AWK"'
    function ext_field(    pos, field) {
      pos = index(rest, " | ")
      field = pos ? substr(rest, 1, pos - 1) : rest
      rest = pos ? substr(rest, pos + 3) : ""
      return field
    }
    function ext_cut(value, limit,    cleaned) {
      cleaned = uak_clean(value, limit)
      return cleaned (UAK_NCH > UAK_KEPT ? "..." : "")
    }
    FILENAME == ARGV[ARGC - 1] && /^Extended: / {
      if (++entries > 5) next
      rest = substr($0, 11)
      path = ext_cut(ext_field(), 120)
      name = ext_cut(ext_field(), 60)
      ext_field()
      why = ext_cut(rest, 160)
      shown = shown (entries > 1 ? "; " : "") path
      if (name != "" || why != "") shown = shown " (" (name != "" ? name : "?") ": " (why != "" ? why : "?") ")"
    }
    END {
      if (entries > 5) shown = shown "; and " (entries - 5) " more"
      if (entries) print "Paths extended by the author: " shown
    }'
  [ "${2:-}" = --prepare ] || EXT_LINE=$(LC_ALL=C awk "$EXT_AWK" "$1")
}
print_task() {
  # Direct reads (fv), no state cache: handoff prints this inside its own transaction, after writing.
  local away= updated=
  RECORD="$TX/tasks/$ID.md"
  if [ -f "$RECORD" ]; then
    fv "$RECORD" Worklog; WL=$FV
    fv "$RECORD" State; local st=$FV; fv "$RECORD" Owner; say "$ID | $st | $FV"
    fv "$RECORD" Branch; say "Branch: $FV"
    fv "$RECORD" Worktree; say "Worktree: $FV"
    # What a reviewer needs, tasks published with uak plan included (they are not in main's TASKS.md). Why (audit,
    # Oct 2026): uak-reviewer is told to read PR, SHA, Verify and Paths here, and none of them was printed.
    fv "$RECORD" PR; [ -z "$FV" ] || say "PR: $FV"
    fv "$RECORD" Task-Tip; [ -z "$FV" ] || say "Task-Tip: $FV"
    # What `done` saw of the merge gate on that commit (UAK-450).
    fv "$RECORD" Product-Check; [ -z "$FV" ] || say "Product-Check: $FV"
    fv "$RECORD" Base-Conflict; [ -z "$FV" ] || say "Base-Conflict: $FV"
    local EXT_AWK= EXT_LINE=
    status_extended "$RECORD" --prepare || return 1
    if [ -f "$BACKLOG" ] && EXT_LINE=$(LC_ALL=C awk -v id="$ID" "$EXT_AWK"'
      FILENAME == ARGV[1] && /^## / && $2 == id { found = 1 }
      END { exit !found }' "$BACKLOG" "$RECORD"); then
      say "Paths: $(task_field Paths)"
      [ -z "$EXT_LINE" ] || say "$EXT_LINE"
      say "Verify: $(task_field Verify)"
      status_reads "$st"
      task_criteria
    fi
    status_holds "$st"
    status_ahead "$st"
    if [ "$st" = REVIEW ]; then review_line "$ID"; say "Review: $RS_LINE"; fi
    # Who took part and on what (UAK-118): where a reviewer or the human reads it, not on every live task (agents and
    # tests read the output of a CLAIMED task as it was).
    case "$st" in REVIEW|INTEGRATED)
      fv "$RECORD" Participants; [ -z "$FV" ] || say "Participants: $FV"
      review_harnesses "$ID"; [ -z "$RS_HARNESS" ] || say "Harness: $RS_HARNESS";;
    esac
    fv "$RECORD" Next; say "Next: $FV"
    fv "$RECORD" Progress; [ -z "$FV" ] || say "Progress: $FV"
    fv "$RECORD" Away; away=$FV; fv "$RECORD" Updated; updated=$FV
    [ -z "$away" ] || [ "$away" -lt "$updated" ] 2>/dev/null ||
      say "Away: its session closed $(( (NOW - away) / 60 )) min ago (uak away); the lease still runs"
    say "Worklog: $WL (claims branch)"
    if [ "$SHOW_SUMMARY" = yes ] || [ "$CMD" = handoff ]; then
      say "Live summary:"; summary_text
      [ ! -f "$TX/claims/$ID.md" ] || say "Read-token: $(read_token)"
    fi
    [ "$CMD" != handoff ] || coord_handoff
  elif [ -f "$TX/claims/$ID.md" ]; then
    # A claim without its task record yet (a claim in flight): never AVAILABLE. Why (Hacktoberfest): status said
    # AVAILABLE, wt new then failed with CONFLICT on the other agent's claim.
    fv "$TX/claims/$ID.md" State; local cst=$FV; fv "$TX/claims/$ID.md" Owner
    say "$ID | $cst | $FV"; say "Next: pick another task (uak next)"
  else
    load_task; say "$ID | AVAILABLE | $PRIORITY"; say "Next: $DEFAULT_NEXT"; say "Paths: $PATHS"; say "Verify: $VERIFY"
    status_ahead AVAILABLE
    status_reads AVAILABLE
    task_criteria
  fi
}
print_status() {
  [ -z "$ID" ] || { print_task; coord_status_budget; say "$CLOCK_NOTE"; return; }
  # One awk pass loads every record (lib/state.awk); the loops below read variables, no process per field.
  local state= count= id= n=0 version= until= expiry= scope= line=
  state_load
  [ -z "${UAK_JSON_DATA:-}" ] || status_data
  # A CRLF checkout (Git for Windows) keeps the \r on a builtin read (UAK-014: "uak v5.11.0\r").
  IFS= read -r version 2>/dev/null < "$UAK_BIN/../VERSION" || version=${version:-?}; version=${version%$'\r'}
  say "uak v$version | remote claims | epoch $NOW | lease ${LEASE}s"
  for state in AVAILABLE CLAIMED BLOCKED REVIEW INTEGRATED CANCELLED; do
    count=0
    for id in $UAK_S_tasks; do sv tasks "$id" State; [ "$SV" != "$state" ] || count=$((count + 1)); done
    if [ "$state" = AVAILABLE ] && [ -f "$BACKLOG" ]; then
      for id in $UAK_S_backlog; do [ -f "$TX/tasks/$id.md" ] || count=$((count + 1)); done
    fi
    printf '%s=%s ' "$state" "$count"
  done
  printf '\n'; say "Claims (max 12; use --task ID):"
  for id in $UAK_S_claims; do
    [ "$n" -lt 12 ] || break
    n=$((n + 1))
    sv claims "$id" Lease-Until; until=$SV; expiry=active
    [ "$NOW" -lt "$until" ] || expiry=EXPIRED
    sv claims "$id" ID; line="$SV | "; sv claims "$id" State; line="$line$SV | "; sv claims "$id" Owner
    line="$line$SV | $expiry | until $until"
    # The regions a claim holds (UAK-204), so a file shared by two tasks says who has which part. Bare paths: no change.
    sv claims "$id" Paths; case "$SV" in *'#'*) line="$line | regions: $(status_regions "$SV")";; esac
    say "$line"
  done
  n=0
  for id in $UAK_S_tasks; do
    sv tasks "$id" State; [ "$SV" = REVIEW ] || continue
    [ "$n" -gt 0 ] || say "Review (what each REVIEW task waits for; --task ID has the detail):"
    [ "$n" -lt 12 ] || break
    n=$((n + 1)); review_line "$id"; say "$id | $RS_LINE"
  done
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in "# UAK_SMOKE_SCOPE: "*) scope=${line#"# UAK_SMOKE_SCOPE: "}; scope=${scope%$'\r'}; break;; esac
  done 2>/dev/null < "$ROOT/.uak/bin/smoke"
  say "Smoke: ${scope:-scope not declared; check .uak/bin/smoke}"
  say "Next: run uak next."
  coord_status_budget; say "$CLOCK_NOTE"
}
# What waits on a person or a lead, for the top of `uak digest` (UAK-453): one line per thing, each with the command to run,
# in the order that unblocks most; 15 lines at most with the title (the rest is counted); nothing at all when nothing waits.
# Why (seen 2026-12-16): the digest did not tell an approved task from one waiting for a reviewer; an orchestrator called
# `uak status` 56 times through grep, cut and awk to find "approved, not merged"; one project ended with 9 tasks open whose
# pull requests were merged; in another about 120 of 155 commits on main were made outside any task.
# A task that is not INTEGRATED or CANCELLED is listed once, by the first of these that holds:
#   on the base   CLAIMED, REVIEW or AVAILABLE and its tip (the remote branch as fetched here, else the local branch, else
#                 Task-Tip) is an ancestor of the local REMOTE/BASE. In REVIEW the tip `done` recorded counts wherever it is;
#                 otherwise only a tip off the base's first-parent line (the branch was MERGED) that is not Task-Base and
#                 that no other record names. A task of the backlog with no record is AVAILABLE (origin/feat/<id>).
#   frozen        CLAIMED, BLOCKED or REVIEW after Freeze-Epoch, with no exception the merge gate takes (coord_freeze_allowed:
#                 FREEZE.md moved or lifted it, Freeze-Allowed: yes in the backlog, a line of ALLOW.md). The epoch and the
#                 backlog are the gate's: PROJECT.md and TASKS.md of the base as this command fetched it (refs/uak/config),
#                 with what `uak plan` published on claims; with no such fetch, what claims recorded and the local file.
#   human queue   queue/ID.md says HUMAN (with its reason)
#   to merge      REVIEW and a review file `uak review` wrote approves the Task-Tip (round 4 below)
# Then the commits of the last 50 of REMOTE/BASE (topological order, so every descendant of one of them is among them) that
# belong to no task: a commit belongs when a record names it as Merge-Commit, when it is the tip of a task listed as on the
# base, when it is a merge on the first-parent line that brought such a commit in, or when it is off that line and every
# commit that has it as a parent belongs (a commit ON that line belongs only by the first three). A root commit is not counted (the project before any task, as `uak metrics` reads it).
# Last, the worktrees `wt rm ID` would remove (MAIN-wt/id) of INTEGRATED tasks, with no uncommitted or untracked file.
# Round 2 (review of UAK-453, wording-false): each `integrate` line prints the form that works and who runs it: a REVIEW
# task with no approval of its tip: a human with --reason; CLAIMED: its owner or a human; AVAILABLE: any agent, by
# origin/feat/<id> only (integrate reads no other branch); in marathon every unreviewed record is a human's. The tip is the
# one `uak integrate` reads, and a line that hangs on the remote still having the branch says so. A tip already in the
# task's Task-Base is no work of this claim (a reused branch, a stale remote ref).
# Round 3 (amend 2026-12-22: a command is printed only where following it cannot record the wrong thing). A CLAIMED or
# AVAILABLE task whose branch was fast-forwarded is NOT listed: a task with no commit of its own, fast-forwarded over another
# person's direct commits, looked the same, and the printed integrate recorded that person's commit as the task's
# Merge-Commit. Its commits count among those outside tasks, and that line says so. No line says "it is approved" (the
# reviewer may have been retired since): where a review file `uak review` wrote approves the tip, the agent's command is
# printed and after it the human's, for when the first answers that a human records it; the same in marathon.
# `wt rm` is offered only where it loses nothing and git can do it (no submodule in the worktree).
# Round 4 (amend 2026-12-22, after the third review). The first line too never says "is approved": the owner asks to merge it,
# and after the command comes the way out `uak merge` itself gives a person with MERGE_HUMAN (a reviewer retired since, a
# check the gate sends to a human): merge the pull request on the forge, then the two forms of integrate. It needs the same
# fields of the review file as the other lines. When every file the task's own commits changed reads on the base as its tip
# has it (a squash, as `uak integrate` proves one: one `git log` and one `git diff-tree` per such task, of the 14 that can
# show), the line gives integrate and not merge. Wherever a review file approves, the two forms are printed (sprint takes an
# agent's command for an approval of an older commit as for a retired reviewer's, and records the work unreviewed); the
# human's form alone where an agent is refused (no review, or a reject). Two CLAIMED or AVAILABLE tasks whose branches sit at
# one merged tip: only the one on feat/<its id> is listed, and none when two are or none is (both commands would record the
# same merge). `wt rm` is not offered when the worktree's git folder has a `modules` folder at all: git tests that it is there.
# Round 5 (after the fourth review): a task approved at its Task-Tip whose branch, as fetched here, is at another commit is not
# told to ask for the merge (`uak merge` reads the branch and answers MERGE_WAIT for a stale approval, an answer the line did
# not name): its line says what a merge takes and that the owner hands it in again, with no command.
# No fetch, no forge call, nothing written outside the transaction's temporary folder. The records, the refs, the worktree
# list and the base's history are read by ONE awk, so the cost does not grow with the number of tasks; one `git status` and
# one `git ls-files` per clean worktree of an integrated task found on this machine. Free text of a record (an owner, a reason) is printed through the
# kit's cleaner; an ID is a file name of the form ABC-123, a state one of four words, a commit one git listed.
# The awk pass failing (an awk the cleaner refuses says why on stderr) prints one line that says so, never an empty success.
digest_waiting() {
  local fz= frozen=no f= out= kind= a= b= c= n=0 show=0 i=0 st= bl=${BACKLOG:-} lines=() mode= gd= s= l= ig=0 first= dirty= sm= on= home=
  # $TX is the digest's view, plain files with no Git in it (UAK-444): what the base says is read from the clone, $dg_clone.
  if git -C "${dg_clone:-$TX}" show refs/uak/config:.uak/PROJECT.md > "$TXROOT/dw-project" 2>/dev/null; then
    uak_cfg_var "$TXROOT/dw-project" Mode sprint; mode=$CFG; uak_cfg_var "$TXROOT/dw-project" Freeze-Epoch 0; fz=$CFG
  else coord_cfg Mode sprint 2>/dev/null; mode=$coord_v; coord_cfg Freeze-Epoch 0 2>/dev/null; fz=$coord_v; fi
  case "$mode" in [Mm][Aa][Rr][Aa][Tt][Hh][Oo][Nn]) mode=marathon;; *) mode=sprint;; esac
  case "$fz" in ''|*[!0-9]*) fz=0;; esac
  ! typeset -f backlog_canonical >/dev/null 2>&1 || ! TX=${dg_clone:-$TX} backlog_canonical "$TXROOT/dw-backlog" "$bl" 2>/dev/null || bl=$TXROOT/dw-backlog
  if [ "$fz" -gt 0 ] 2>/dev/null && [ "$NOW" -ge "$fz" ]; then
    frozen=yes
    ! typeset -f coord_freeze_allowed >/dev/null 2>&1 || ! coord_freeze_allowed --moved || frozen=no
  fi
  . "$UAK_BIN/lib/untrusted.sh" 2>/dev/null || { say "Waiting on a person or a lead: not read ($UAK_BIN/lib/untrusted.sh is missing: bash .uak/bin/doctor)"; return 0; }
  set --
  [ ! -f "$TX/backlog/ALLOW.md" ] || set -- "$@" k=allow "$TX/backlog/ALLOW.md"
  [ ! -f "$bl" ] || set -- "$@" k=backlog "$bl"
  set -- "$@" k=task; for f in "$TX"/tasks/*.md; do [ ! -f "$f" ] || set -- "$@" "$f"; done
  set -- "$@" k=review; for f in "$TX"/reviews/*.md; do [ ! -f "$f" ] || set -- "$@" "$f"; done
  set -- "$@" k=queue; for f in "$TX"/queue/*.md; do [ ! -f "$f" ] || set -- "$@" "$f"; done
  git -C "$ROOT" for-each-ref --format='%(objectname) %(refname)' "refs/remotes/$REMOTE" refs/heads > "$TXROOT/dw-refs" 2>/dev/null || : > "$TXROOT/dw-refs"
  git -C "$ROOT" worktree list --porcelain > "$TXROOT/dw-wt" 2>/dev/null || : > "$TXROOT/dw-wt"
  case "${HOME:-}" in /?*|[A-Za-z]:[\\/]?*) home=$(cd "$HOME" 2>/dev/null && pwd -P) || home=;; esac
  out=$({ git -C "$ROOT" rev-list --topo-order --parents "refs/remotes/$REMOTE/$BASE" 2>/dev/null || :; } |
    DW_HOME=$home DW_FROZEN=$frozen DW_MODE=$mode DW_REMOTE=$REMOTE DW_BASE=$BASE LC_ALL=C awk "$UAK_CLEAN_AWK"'
    function id_ok(s) { return s ~ /^[A-Z][A-Z0-9]*-[0-9]+$/ }
    # Is commit a (older in the list) reachable from b? A walk over the parents between the two; 20000 commits walked say yes.
    function isanc(a, b,   q, h, t, c, m, j, p, vis) { if (a == b) return 1
      if (!(a in pos) || !(b in pos) || pos[a] < pos[b]) return 0
      h = 1; t = 1; q[1] = b; vis[b] = 1
      while (h <= t) { c = q[h++]; m = split(par[c], p, " ")
        for (j = 1; j <= m; j++) { if (p[j] == a) return 1
          if (!(p[j] in vis) && (p[j] in pos) && pos[p[j]] < pos[a]) { vis[p[j]] = 1; q[++t] = p[j] } }
        if (t > 20000) return 1 }
      return 0 }
    FNR == 1 { split("", seen); id = ""
      if (k == "task" || k == "review" || k == "queue") { id = FILENAME; sub(/^.*\//, "", id); sub(/\.md$/, "", id)
        if (!id_ok(id)) id = ""; else if (k == "task" && !(id in st)) { order[++nt] = id; st[id] = "" } } }
    { sub(/\r$/, "") }
    k == "allow" { if (index($0, "- ") == 1 && (p = index($0, " |")) > 3) al[substr($0, 3, p - 3)] = 1; next }
    k == "backlog" { if ($0 ~ /^## /) { bid = $2; if (id_ok(bid) && !(bid in bk)) { bk[bid] = 1; bo[++nb] = bid } next }
      if (bid == "" || (bid in fseen)) next
      s = $0; gsub(/\*\*/, "", s); sub(/^[ \t]*-[ \t]*/, "", s); sub(/^[ \t]*/, "", s)
      if (index(s, "Freeze-Allowed:") == 1) { fseen[bid] = 1; sub(/^[^:]*:[ \t]*/, "", s); if (s == "yes") fa[bid] = 1 }
      next }
    k == "task" || k == "review" || k == "queue" { if (id == "" || !match($0, /^[A-Za-z][A-Za-z0-9-]*: /)) next
      key = substr($0, 1, RLENGTH - 2); if (key in seen) next
      seen[key] = 1; v = substr($0, RLENGTH + 1)
      if (k == "task") { if (key == "State") st[id] = v; else if (key == "Owner") ow[id] = v; else if (key == "Branch") br[id] = v
        else if (key == "Task-Tip") { tt[id] = v; if (!(v in sdo)) sdo[v] = id } else if (key == "Task-Base") tb[id] = v
        else if (key == "Worktree") wk[id] = v; else if (key == "Merge-Commit") { seed[v] = 1; sdo[v] = id } }
      else if (k == "review") { if (key == "SHA") rs[id] = v; else if (key == "Verdict") rv[id] = v; else if (key == "Owner") ro[id] = v
        else if (key == "Reviewer") rr[id] = v; else if (key == "Command") rc[id] = v; else if (key == "Eligible-Via") re[id] = v }
      else { if (key == "State") qs[id] = v; else if (key == "Reason") qr[id] = v }
      next }
    k == "ref" { ref[$2] = $1; next }
    k == "wt" { if (index($0, "worktree ") == 1) wt[++nw] = substr($0, 10); else if (index($0, "HEAD ") == 1) wh[nw] = substr($0, 6)
      else if (index($0, "branch refs/heads/") == 1) { wb[nw] = substr($0, 19); wtb[wt[nw]] = wb[nw] }
      next }
    k == "rev" { nr++; pos[$1] = nr; if (nr == 1) line = $1
      if ($1 == line) { ml[$1] = 1; line = $2; fp[$1] = $2 }
      if (NF > 2) mg[$1] = 1
      if (NF > 1) par[$1] = substr($0, length($1) + 2)
      if (nr <= 50) { w[nr] = $1; np[nr] = NF - 1; for (j = 2; j <= NF; j++) wp[nr, j - 1] = $j }
      next }
    END { if (UAK_BAD) exit UAK_BAD
      home = ENVIRON["DW_HOME"]; frozen = (ENVIRON["DW_FROZEN"] == "yes"); remote = ENVIRON["DW_REMOTE"]; base = remote "/" ENVIRON["DW_BASE"]
      sprint = (ENVIRON["DW_MODE"] != "marathon")
      for (r in ref) tips[ref[r]] = 1
      # A task of the backlog nobody claimed has no record: it is AVAILABLE, read by origin/feat/<id> like one with a record.
      for (i = 1; i <= nb; i++) if (!(bo[i] in st)) { order[++nt] = bo[i]; st[bo[i]] = "AVAILABLE" }
      # First the tip of each task as `uak integrate` would read it and whether it is on the base as merged work of
      # the task; then the lines, so that two tasks at one tip are seen before either is printed.
      for (i = 1; i <= nt; i++) { id = order[i]; s = st[id]; tip = ""; need = 0; b = ""
        if (s != "CLAIMED" && s != "REVIEW" && s != "AVAILABLE") continue
        # The tip `uak integrate` would read (resolve_task_tip): the branch on the remote, else the worktree the record names when it
        # is on this machine and on that branch, else Task-Tip. A task nobody holds is looked for on feat/<id> only.
        b = (s == "AVAILABLE") ? "feat/" tolower(id) : br[id]; rt = ""; lt = ""; here = 0
        if (b != "") { rt = ref["refs/remotes/" remote "/" b]; lt = ref["refs/heads/" b] }
        # `~/REST` (UAK-458, wt_path_field) is a worktree here when git lists it under this home.
        if (home != "" && substr(wk[id], 1, 2) == "~/" && ((home substr(wk[id], 2)) in wtb)) wk[id] = home substr(wk[id], 2)
        if (s != "AVAILABLE" && lt != "" && wk[id] != "" && wtb[wk[id]] == b) here = 1
        if (rt != "") { tip = rt; need = !((here && lt == rt) || (s == "REVIEW" && tt[id] == rt)); if (here && lt != rt) tip = "" }
        else if (here) tip = lt
        else if (s != "AVAILABLE") tip = tt[id]
        raw[id] = tip
        # The branch as fetched here is no longer at the commit handed in: `uak merge` reads the branch, not Task-Tip.
        if (s == "REVIEW" && rt != "" && rt != tt[id]) mv[id] = rt
        if (tip == "" || !(tip in pos) || tip == tb[id]) tip = ""
        # ON the first-parent line only the tip `done` recorded counts (REVIEW). A CLAIMED or AVAILABLE task is listed only
        # when its branch was MERGED: fast-forwarded, a task with no commit of its own looks the same over the direct
        # commits of another person, and integrate would record those as its own. Nor a tip another record names.
        else if (tip in ml) { if (s != "REVIEW" || tip != tt[id]) tip = "" }
        else if (((tip in sdo) && sdo[tip] != id) || (tb[id] != "" && isanc(tip, tb[id]))) tip = ""
        on[id] = tip; bn[id] = b; nd[id] = need
        if (tip != "" && s != "REVIEW") { at[tip]++; if (b == "feat/" tolower(id)) mine[tip]++ } }
      for (i = 1; i <= nt; i++) { id = order[i]; s = st[id]; tip = on[id]; b = bn[id]; need = nd[id]
        if (s != "CLAIMED" && s != "BLOCKED" && s != "REVIEW" && s != "AVAILABLE") continue
        # Two tasks not under review at one merged tip that no record names: either command would record the same merge.
        # Only the task whose branch is feat/<its id> is listed; none when two are, or none is.
        if (tip != "" && s != "REVIEW" && at[tip] > 1 && !(b == "feat/" tolower(id) && mine[tip] == 1)) tip = ""
        # A review file as `uak review` writes it, by another identity than the owner: what a merge reads before the gate.
        # ok says nothing of the reviewer still being there, so no line says the task is approved.
        ok = (s == "REVIEW" && rs[id] != "" && rv[id] == "approve" && ro[id] == ow[id] && rr[id] != "" && rr[id] != ow[id] && rc[id] == "uak review" && re[id] != "")
        agent = "bash .uak/bin/uak integrate " id; human = "UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate " id " --reason \"TEXT\""
        both = "an agent asks to record it: " agent " \302\267 if it answers that a human records it: " human
        # With any approving review file the integrate of an agent is taken in sprint (the work recorded as not reviewed unless
        # the approval is whole and of the tip) and answered with "a human records it" in marathon: both forms. With none,
        # or a reject, an agent is refused: the form of a human alone.
        forms = (s == "REVIEW" && rv[id] == "approve") ? both : "a human records it and says why: " human
        if (tip != "") { seed[tip] = 1
          v = need ? id " (" s "): " remote "/" uak_show(b, 60) " (as fetched here) is at " substr(tip, 1, 7) ", already on " base "; while " remote " has that branch, " : id " (" s "): its tip " substr(tip, 1, 7) " is already on " base "; "
          o = uak_show(ow[id], 40)
          if (s == "REVIEW" && rv[id] == "approve") v = v both
          else if (s == "REVIEW") v = v "that commit has no approval a merge takes, a human records it and says why: " human
          else if (s == "CLAIMED" && sprint && o != "") v = v "its owner " o " records it: " agent " \302\267 or a human, saying why: " human
          else if (s == "AVAILABLE" && sprint) v = v "any agent records it: " agent
          else v = v "a human records it and says why: " human
          s4[++n4] = v }
        else if (frozen && s != "AVAILABLE" && !(id in fa) && !(id in al))
          s3[++n3] = id " (" s "): the freeze blocks uak merge " id "; a human allows it: UAK_HUMAN=NAME bash .uak/bin/uak allow " id " --reason \"TEXT\""
        else if (qs[id] == "HUMAN") { v = uak_show(qr[id], 200)
          s2[++n2] = id " is in the human queue: " (v == "" ? "no reason recorded" : v) " \302\267 if its pull request is fine, merge it on the forge, then " forms }
        # The first lines: the owner asks to merge. M when nothing can tell a squash (the tip integrate would read is not the
        # approved Task-Tip, or is no full commit name); else A with both wordings, and the shell asks git which is true.
        # A branch that moved after the approval: `uak merge` answers MERGE_WAIT (a stale approval) unless all after it are
        # clean merges of the base, which only the merge itself proves: no command to run blind, and none for `done`
        # either (its --pr and --evidence are for the owner to write): what a merge takes, and who hands it in again.
        else if (ok && ow[id] != "" && rs[id] == tt[id] && (id in mv))
          s1[++n1] = "L\t" id " (REVIEW): a review approves " uak_show(substr(tt[id], 1, 7), 7) " and " remote "/" uak_show(b, 60) " (as fetched here) is now at " substr(mv[id], 1, 7) ": uak merge takes that commit only if all after " uak_show(substr(tt[id], 1, 7), 7) " are clean merges of " base "; if not, it needs a review first: its owner " uak_show(ow[id], 40) " hands it in again (uak done)"
        else if (ok && ow[id] != "" && rs[id] == tt[id]) {
          v = id " (REVIEW): its owner " uak_show(ow[id], 40) " asks to merge it: bash .uak/bin/uak merge " id " \302\267 if it answers MERGE_HUMAN, a human decides: if its pull request is fine, merge it on the forge, then " both
          if (raw[id] != tt[id] || length(tt[id]) != 40 || tt[id] ~ /[^0-9a-f]/) s1[++n1] = "L\t" v
          else s1[++n1] = "A\t" id "\t" tt[id] "\t" v "\t" id " (REVIEW): its tip " substr(tt[id], 1, 7) " is not on " base " (as fetched here), yet every file its own commits changed reads there as the tip has it, as a squash merge leaves it; " both } }
      for (i = 1; i <= n1; i++) print s1[i]
      for (i = 1; i <= n2; i++) print "L\t" s2[i]
      for (i = 1; i <= n3; i++) print "L\t" s3[i]
      for (i = 1; i <= n4; i++) print "L\t" s4[i]
      outside = 0
      for (i = 1; i in w; i++) { c = w[i]; own = (c in seed)
        if (c in ml) { for (j = 2; j <= np[i] && !own; j++) if (wp[i, j] in seed) own = 1 }
        else if (!own) own = (kids[c] > 0 && kids[c] == okids[c])
        for (j = 1; j <= np[i]; j++) { kids[wp[i, j]]++; if (own) okids[wp[i, j]]++ }
        if (!own && np[i] > 0) outside++ }
      if (outside) print "L\t" outside " of the " (nr < 50 ? nr : "last 50") " commits on " base " (as fetched here) belong to no task (no record names them as Merge-Commit and no merge of a task brought them in; some may be the commits of a task that was fast-forwarded). New work starts with: bash .uak/bin/wt new ID"
      if (nw > 1) { pre = wt[1] "-wt/"
        for (i = 2; i <= nw; i++) { if (index(wt[i], pre) != 1) continue
          v = substr(wt[i], length(pre) + 1); id = toupper(v)
          if (tolower(id) != v || id !~ /^[A-Z][A-Z0-9]*-[0-9][0-9][0-9]+$/ || st[id] != "INTEGRATED") continue
          print "W\t" id "\t" wt[i] "\t" ((wb[i] != "" || (wh[i] in pos) || (wh[i] in tips)) ? "ok" : "ask") } } }' "$@" k=ref "$TXROOT/dw-refs" k=wt "$TXROOT/dw-wt" k=rev -) ||
    { say "Waiting on a person or a lead: not read (the pass over the records failed, see the error above; the rest of the digest is whole)"; return 0; }
  while IFS=$'\t' read -r kind a b c; do
    case "$kind" in
      L) lines[$n]=$a; n=$((n + 1));;
      # A task to merge ($a), its approved tip ($b), and its line in two wordings ($c, a tab between them). The second is
      # true when the tip's work is on the base without the tip, read as `uak integrate` proves a squash
      # (integrated_outside_check): each file the branch's own commits changed (no merge commit, nothing the base has)
      # is on the base as the tip has it, mode and content, and there is at least one. Tree against tree: no filter,
      # textconv or diff program of the project runs, no index is read. Only for a line that can show (the first 14).
      A) l=${c%%$'\t'*}; ig=0; dirty=; on="refs/remotes/$REMOTE/$BASE"
         if [ "$n" -lt 14 ] && git --no-optional-locks -C "$ROOT" log --no-merges --no-renames --name-only --format= -z "$b" --not "$on" > "$TXROOT/dw-own" 2>/dev/null; then
           set --
           while IFS= read -r -d '' f; do
             [ -n "$f" ] || continue
             ig=$((ig + 1)); set -- "$@" "$f"
             [ "$#" -lt 100 ] || { git --no-optional-locks --literal-pathspecs -C "$ROOT" diff-tree --quiet -r "$b" "$on" -- "$@" 2>/dev/null || dirty=yes; set --; }
           done < "$TXROOT/dw-own"
           [ "$#" -eq 0 ] || git --no-optional-locks --literal-pathspecs -C "$ROOT" diff-tree --quiet -r "$b" "$on" -- "$@" 2>/dev/null || dirty=yes
           [ "$ig" -eq 0 ] || [ -n "$dirty" ] || l=${c#*$'\t'}
         fi
         lines[$n]=$l; n=$((n + 1));;
      # `wt rm` is offered only where it loses nothing and can succeed: the worktree's own git folder (read from its .git
      # file, no process) holds no lock and no operation in progress, HEAD is on a branch or its commits are on one or on
      # the base (asked of git only for a detached HEAD the lists above do not place), and status shows nothing but ignored
      # files, which are counted and named because git removes them with the worktree (.uak-env is the kit's own).
      W) gd=; [ -f "$b/.git" ] && IFS= read -r gd < "$b/.git" || [ -n "$gd" ] || continue
         gd=${gd%$'\r'}; case "$gd" in "gitdir: "*) gd=${gd#gitdir: };; *) continue;; esac
         case "$gd" in /*|[A-Za-z]:*) ;; *) gd=$b/$gd;; esac
         [ -d "$gd" ] || continue
         for s in locked rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD BISECT_LOG; do [ ! -e "$gd/$s" ] || continue 2; done
         [ "$c" = ok ] || [ -n "$(git -C "$b" for-each-ref --count=1 --contains HEAD refs/heads "refs/remotes/$REMOTE/$BASE" 2>/dev/null)" ] || continue
         st=$(git --no-optional-locks -c core.quotePath=true -C "$b" status --porcelain --ignored 2>/dev/null) || continue
         ig=0 first= dirty=
         while IFS= read -r l; do
           case "$l" in ''|'!! .uak-env') ;; '!! '*) ig=$((ig + 1)); [ -n "$first" ] || first=${l#!! };; *) dirty=yes;; esac
         done <<< "$st"
         [ -z "$dirty" ] || continue
         # git removes no worktree that holds a submodule, by its own two tests: a `modules` folder in the worktree's git
         # folder (it stays after the submodule is removed, and git refuses even when it is EMPTY: it tests that the
         # folder is there), or a gitlink of the index with a repository in its folder (one `git ls-files`, asked only here).
         sm=; [ ! -d "$gd/modules" ] || sm=yes
         if [ -z "$sm" ]; then
           st=$(git --no-optional-locks -c core.quotePath=true -C "$b" ls-files -s 2>/dev/null) || continue
           case $'\n'"$st" in *$'\n''160000 '*)
             while IFS=$'\t' read -r l f; do
               case "$l" in '160000 '*) case "$f" in '"'*) sm=yes;; *) [ ! -e "$b/$f/.git" ] || sm=yes;; esac;; esac
             done <<< "$st";; esac
         fi
         [ -z "$sm" ] || continue
         if [ "$ig" -eq 0 ]; then lines[$n]="$a is integrated and its worktree has no uncommitted change; remove it: bash .uak/bin/wt rm $a"
         else lines[$n]="$a is integrated and its worktree has no uncommitted change, but $ig ignored file(s) or folder(s) such as $first go with it; remove it: bash .uak/bin/wt rm $a"; fi
         n=$((n + 1));;
    esac
  done <<< "$out"
  [ "$n" -gt 0 ] || return 0
  say "Waiting on a person or a lead:"
  show=$n; [ "$n" -le 14 ] || show=13
  while [ "$i" -lt "$show" ]; do say "${lines[$i]}"; i=$((i + 1)); done
  [ "$show" -eq "$n" ] || say "and $((n - show)) more (they show here once these are done: bash .uak/bin/uak digest)"
}
print_digest() {
  say "Human digest | epoch $NOW | remote claims"; found=no
  local dg_buf=
  digest_waiting
  for f in "$TX"/tasks/*.md; do
    [ -f "$f" ] || continue
    fv "$f" State; state=$FV
    case "$state" in REVIEW|BLOCKED)
      found=yes
      dg_buf="$dg_buf$(field "$f" ID) | $state | $(field "$f" Owner) | PR $(field "$f" PR)"$'\n'"  $(field "$f" Next)"$'\n'
      ;;
    esac
  done
  [ "$found" = yes ] || say "No pending reviews or blockers."
  for f in "$TX"/tasks/*.md; do
    [ -f "$f" ] || continue
    fv "$f" State; [ "$FV" = CLAIMED ] || continue
    m=$(task_stalled "$f"); [ -n "$m" ] || continue
    dg_buf="$dg_buf$(field "$f" ID) | STALLED | $(field "$f" Owner) | no work moved in $m min · $(field "$f" Progress | awk -F' · ' '{print $1 " · " $2}')"$'\n'
  done
  # The lines above carry what a record says (ID, Owner, PR, Next, Progress): written by agents, so they reach the terminal
  # through the kit's cleaner, in one pass (UAK-453: an ESC in an Owner was printed raw). Without the cleaner they are not printed.
  if [ -n "$dg_buf" ]; then
    [ -n "${UAK_CLEAN_AWK:-}" ] && printf '%s' "$dg_buf" | LC_ALL=C awk "$UAK_CLEAN_AWK"'{ print uak_show($0, 0) }' ||
      say "Reviews, blockers and stalled tasks: not printed (the kit's cleaner did not run, see the error above: bash .uak/bin/doctor)"
  fi
  # Work merged without a review and not yet reviewed after (UAK-290; stats, metrics and doctor count it the same way).
  local rd_files=() rd_ids= rd_n= rd_list=
  rd_files=("$TX"/tasks/*.md)
  if [ -f "${rd_files[0]}" ]; then
    rd_ids=$(LC_ALL=C awk '
      function trim(s) { sub(/^[ \t]+/, "", s); sub(/[ \t]+$/, "", s); return s }
      function fin(   i) {
        if (cur == "") return
        i = (id != "") ? id : stem
        if (i ~ /^[A-Z][A-Z0-9]*-[0-9]+$/) d[i] = (st == "INTEGRATED" && un == "yes" && ram == "")
      }
      FNR == 1 { fin(); cur = FILENAME; stem = FILENAME; sub(/^.*\//, "", stem); sub(/\.md$/, "", stem); id = st = un = ram = ""; hi = hs = hu = hr = 0 }
      { gsub(/\r/, "")
        if (!hi && index($0, "ID: ") == 1) { hi = 1; id = trim(substr($0, 5)) }
        else if (!hs && index($0, "State: ") == 1) { hs = 1; st = trim(substr($0, 8)) }
        else if (!hu && index($0, "Unreviewed: ") == 1) { hu = 1; un = trim(substr($0, 13)) }
        else if (!hr && index($0, "Reviewed-After-Merge: ") == 1) { hr = 1; ram = trim(substr($0, 23)) } }
      END { fin(); for (i in d) if (d[i]) print i }' "${rd_files[@]}" | LC_ALL=C sort -t- -k1,1 -k2,2n -k2)
    rd_n=$(printf '%s' "$rd_ids" | grep -c .)
    if [ "${rd_n:-0}" -gt 0 ]; then
      rd_list=$(printf '%s\n' "$rd_ids" | awk -v n="$rd_n" 'NR <= 5 { s = s (NR > 1 ? ", " : "") $0 } END { if (n > 5) s = s ", and " (n - 5) " more"; print s }' )
      say "Merged without a review, not yet reviewed after: $rd_n ($rd_list)"
    fi
  fi
  # The last decisions and the messages for humans are text agents wrote (uak decision, uak msg human): cleaned like the
  # lines above, never printed raw (UAK-453, round 2: an ESC, a BEL or a bidi override reached the terminal).
  human_msgs=$([ ! -f "$TX/DECISIONS.md" ] || grep '^-' "$TX/DECISIONS.md" | tail -n 5)
  if [ -n "$human_msgs" ]; then
    [ -n "${UAK_CLEAN_AWK:-}" ] && printf '%s\n' "$human_msgs" | LC_ALL=C awk "$UAK_CLEAN_AWK"'{ sub(/\r$/, ""); print uak_show($0, 0) }' ||
      say "The last decisions: not printed (the kit's cleaner did not run, see the error above: bash .uak/bin/doctor)"
  fi
  freeze_warning
  human_msgs=$(msg_select human | tail -n 10)
  if [ -n "$human_msgs" ]; then
    say "Agent messages for humans (last 5):"
    [ -n "${UAK_CLEAN_AWK:-}" ] && printf '%s\n' "$human_msgs" | LC_ALL=C awk "$UAK_CLEAN_AWK"'{ print uak_show($0, 0) }' ||
      say "not printed (the kit's cleaner did not run, see the error above: bash .uak/bin/doctor)"
  fi
  # Capacity: tasks waiting vs agents online and idle. The commands for it are human ones (`up`, `graph --assign`),
  # so the human's digest is where they come up. Why (MLB hackathon): `up` 0 calls, `graph --assign` 3.
  local avail= idle= online=
  avail=0; while read -r t; do
    fv "$TX/tasks/$t.md" State; [ -n "$FV" ] && [ "$FV" != AVAILABLE ] || avail=$((avail + 1))
  done < <(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$BACKLOG" 2>/dev/null)
  msg_seen_all > "$TXROOT/seen"
  online=$(awk -v now="$NOW" -v p="$(msg_presence)" '$1 == "A" {a[$2] = 1} $1 == "H" {h[$2] = 1} $1 == "S" && now - $3 <= p {s[$2] = 1}
    END {for (n in s) if (!(n in a) && !(n in h) && n != "scheduler" && n != "github") print n}' "$TXROOT/seen")
  local busy=' ' c= n= wait_word=; idle=0
  for c in "$TX"/claims/*.md; do [ -f "$c" ] || continue; case "$(field "$c" State)" in CLAIMED|BLOCKED) busy="$busy$(field "$c" Owner) ";; esac; done
  for n in $online; do case "$busy" in *" $n "*) ;; *) idle=$((idle + 1));; esac; done
  if [ "${avail:-0}" -ge 3 ] && [ "$idle" -eq 0 ]; then
    say "Capacity: $avail tasks wait and no idle agent is online. More hands: bash .uak/bin/uak up N --tool claude (one worktree and agent each), or uak graph --assign for who takes what next."
  elif [ "${avail:-0}" -gt 0 ] && [ "$idle" -gt 0 ]; then
    [ "$avail" -eq 1 ] && wait_word="1 task waits" || wait_word="$avail tasks wait"
    say "Capacity: $wait_word, $idle idle agent(s) online: uak graph --assign suggests who takes which."
  fi
  # The bill, from what every machine published (uak tokens --publish; the Stop, session-start and Codex hooks do it
  # every 30 min), with how many machines that is and what share nobody's task owns.
  # Why (deus-ex-machina, DevDay): tokens from 1 of 3 Macs, 100 % and 78 % in "main"; the line gave no hint of either.
  if ls "$TX"/tokens/*.md >/dev/null 2>&1; then
    local th=' ' npub=0 nall= h= f=
    for f in "$TX"/tokens/*.md; do [ -f "$f" ] || continue; h=${f##*/}; th="$th${h%.md} "; npub=$((npub + 1)); done
    nall=$npub
    for f in "$TX"/blackbox/*.md; do
      [ -f "$f" ] || continue; h=${f##*-}; h=${h%.md}
      case "$th" in *" $h "*) ;; *) th="$th$h "; nall=$((nall + 1));; esac
    done
    sed -n 's/^- //p' "$TX"/tokens/*.md | awk -F' [|] ' -v npub="$npub" -v nall="$nall" '{t = $6 + $7 + $8 + $9; T += t; R += $8; k[$1] += t}
      function M(n) { return n >= 1e6 ? sprintf("%.1fM", n / 1e6) : sprintf("%.0fk", n / 1e3) }
      END { if (!T) exit; b = ""; for (x in k) if (x != "main" && (b == "" || k[x] > k[b])) b = x
            printf "Tokens: %s, cache hit %d%%%s", M(T), 100 * R / T, (b != "" ? sprintf(", top task %s %s", b, M(k[b])) : "")
            if (nall > npub) printf ", from %d of %d machines", npub, nall
            if (k["main"] > 0) { p = int(100 * k["main"] / T + 0.5); printf " · main (coordination and work outside tasks) %d%%", p
              if (p > 50) printf " WARNING: above 50%%, per-task cost is not measurable (start tasks with wt new)" }
            printf " · detail: uak tokens --team\n" }'
  fi
  say "Rule: no answer in 15 min → recorded reversible decision, take another task."
  say "Everything on one page (progress, agents, conversation, reviews, black box): bash .uak/bin/uak dash --watch --open"
}
# `uak --json status`: one row per task (records on claims, then backlog tasks nobody claimed yet) for lib/json.sh.
# PATH#NAME, PATH#OTHER for the regions of a Paths value (UAK-204); its whole paths are not listed.
status_regions() {
  normalize_paths "$1" 2>/dev/null | awk -F'\t' 'NF == 2 { printf "%s%s#%s", (n++ ? ", " : ""), $1, $2 }'
}
status_data() {
  local id= rid= st= lu= exp= rt=
  printf 'data\ttasks\n' >> "$UAK_JSON_META"
  { for id in $UAK_S_tasks; do
      sv tasks "$id" ID; rid=$SV; sv tasks "$id" State; st=$SV
      sv tasks "$id" Lease-Until; lu=$SV; case "$lu" in ''|*[!0-9]*) lu=0;; esac
      exp=no; is_reserved "$st" && [ "$st" != REVIEW ] && [ "$lu" -gt 0 ] && [ "$NOW" -ge "$lu" ] && exp=yes
      sv tasks "$id" Owner
      # A task in REVIEW also carries its sub-state (UAK-134): the same words and epoch as `status`, the verdict count as the round.
      # Free text (a queue reason, a reviewer name) loses its tabs and newlines: the record is tab-separated (UAK-145).
      if [ "$st" = REVIEW ]; then
        review_substate "$id"; rt=${RS_TEXT//$'\t'/ }; rt=${rt//$'\n'/ }; rt=${rt//$'\r'/ }
        printf 'task\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s' "$rid" "$st" "$SV" "$lu" "$exp" "$rt" "$RS_SINCE" "$RS_ROUNDS"
      else printf 'task\t%s\t%s\t%s\t%s\t%s' "$rid" "$st" "$SV" "$lu" "$exp"; fi
      # A 10th field with the regions of a live claim (UAK-204), only when it has some: a row of bare paths is as before.
      sv tasks "$id" Paths
      case "$SV:$st" in *'#'*:CLAIMED|*'#'*:BLOCKED|*'#'*:REVIEW)
        [ "$st" = REVIEW ] || printf '\t\t\t'; printf '\t%s' "$(status_regions "$SV")";; esac
      printf '\n'
    done
    for id in $UAK_S_backlog; do
      [ -f "$TX/tasks/$id.md" ] || printf 'task\t%s\tAVAILABLE\t-\t0\tno\n' "$id"
    done; } >> "$UAK_JSON_DATA"
}
# Repeated reads: the same `status`/`next`/`digest` output in the same agent session prints one line.
# The session is the harness process (grandparent of uak); a new session or --full prints everything.
# Why (Reap buildathon): agents ran status 258 times and inbox 295 times; most outputs were identical and
# every copy stayed in context for the rest of the session ("reading the same thing over and over").
# Session key: the nearest ancestor that is the agent harness (claude, codex, cursor, gemini, aider, node),
# else the grandparent. Every tool call is a new shell, but the harness process lives as long as the session.
session_key() { session_key_var; printf '%s' "$SESSION_KEY"; }
# One ps for the whole process table, walked in awk, once per call (UAK-003): a ps, two awks and a tr per level were
# up to 40 processes. Same answer: the nearest harness ancestor, else the grandparent, else (Git Bash: no ps -o)
# the session id the session-start hook wrote to <git dir>/uak-live.
session_key_var() {
  [ -z "${SESSION_KEY_DONE:-}" ] || return 0
  SESSION_KEY_DONE=1
  SESSION_KEY=$(ps -A -o pid= -o ppid= -o comm= 2>/dev/null | awk -v start="$PPID" '
    # Only "PID PPID COMM" rows: a ps that ignored -o (a header, other columns) is no table; uak-live keys it then.
    $1 !~ /^[0-9]+$/ || $2 !~ /^[0-9]+$/ { bad = 1 }
    { pp[$1] = $2; cm[$1] = tolower($3) }
    END { if (bad) exit
      p = start
      for (i = 0; i < 8; i++) {
        if (p !~ /^[0-9]+$/ || p == 0 || p == 1 || !(p in pp)) break
        if (cm[p] ~ /claude|codex|cursor|gemini|aider/ || cm[p] ~ /^node/ || cm[p] ~ /\/node$/) { printf "%s", p; exit }
        p = pp[p] }
      if ((start in pp) && pp[start] ~ /^[0-9]+$/) printf "%s", pp[start] }')
  case "$SESSION_KEY" in ''|*[!0-9]*)
    SESSION_KEY=
    git_dir_var "$ROOT"
    if [ -n "$GD" ] && [ -f "$GD/uak-live" ]; then
      local first=
      IFS=' 	' read -r first _ < "$GD/uak-live" || :
      [ -z "$first" ] || SESSION_KEY=$(printf '%s' "$first" | cksum | awk '{print $1}')
    fi;;
  esac
}
# The output with what changes on every call taken out (epoch, clock lines), into SEEN_TEXT: builtins only.
seen_normal() {
  local line= pre= rest=
  SEEN_TEXT=
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in Clock*|'Remote clock'*|CLOCK_SKEW*) continue;; esac
    # The time a task has spent in its REVIEW sub-state grows with every call: it is not "something new" (UAK-119).
    case "$line" in "Review: "*|[A-Z]*-[0-9]*" | "*" · "[0-9]*)
      pre=${line%% · [0-9]*}
      if [ "$pre" != "$line" ]; then
        rest=${line#"$pre · "}
        case "$rest" in *" · "*) rest=" · ${rest#* · }";; *) rest=;; esac
        line=$pre$rest
      fi;;
    esac
    case "$line" in *"epoch "[0-9]*)
      pre=${line%%epoch [0-9]*}; rest=${line#"$pre"epoch }
      while :; do case "$rest" in [0-9]*) rest=${rest#?};; *) break;; esac; done
      line=$pre$rest;;
    esac
    SEEN_TEXT="$SEEN_TEXT$line
"
  done <<EOF_SEEN
$1
EOF_SEEN
}
# seen_print KEY TEXT: TEXT, or "= unchanged" when this session, as this identity, already saw the same TEXT in the
# last 30 min. <git dir>/uak-seen.KEY holds "SESSION EPOCH AGENT" and the normalized text it saw (read back with
# builtins, no cksum). Why the identity (QA round C, 2026-11-14): beto-r ran next after ana-r in one session and was
# told "Nothing new" about a review it had never been shown.
seen_print() {
  local key=$1 out=$2 gp= prev= line= t=0
  git_dir_var "$ROOT"
  if [ "$FULL" = yes ] || [ "${UAK_DEDUPE:-on}" = off ] || [ -z "$GD" ]; then
    printf '%s\n' "$out"; [ -z "$GD" ] || [ ! -e "$GD/uak-seen.$key" ] || rm -f "$GD/uak-seen.$key" 2>/dev/null; return 0
  fi
  session_key_var; gp=$SESSION_KEY
  case "$gp" in ''|*[!0-9]*) printf '%s\n' "$out"; [ ! -e "$GD/uak-seen.$key" ] || rm -f "$GD/uak-seen.$key" 2>/dev/null; return 0;; esac
  seen_normal "$out"
  prev=
  if [ -f "$GD/uak-seen.$key" ]; then
    { IFS= read -r line || :; while IFS= read -r t || [ -n "$t" ]; do prev="$prev$t
"; done; } < "$GD/uak-seen.$key"
    set -- $line
  else set --; fi
  if [ "${1:-}" = "$gp" ] && [ "${3:-}" = "${AGENT:--}" ] && [ "$prev" = "$SEEN_TEXT" ] && [ "$((NOW - ${2:-0}))" -lt 1800 ]; then
    say "= unchanged since $(((NOW - $2) / 60)) min ago (uak $key). Nothing new. Waiting for something? bash .uak/bin/uak wait ID --for approve|integrated|message|free (one call). --full reprints."
    return 0
  fi
  printf '%s\n' "$out"
  printf '%s %s %s\n%s' "$gp" "$NOW" "${AGENT:--}" "$SEEN_TEXT" > "$GD/uak-seen.$key" 2>/dev/null || true
}
# Once per 12 h per checkout: say early when PRs cannot be opened by the agent. The file holds the real epoch it ran,
# read with builtins (bash 4.2+ printf %()T); bash 3.2 keeps the find -mmin check.
# Why (Reap buildathon): a new checkout reached claims and reviews before finding out gh was missing.
preflight_note() {
  local at= real=
  git_dir_var "$ROOT"; [ -n "$GD" ] || return 0
  printf -v real '%(%s)T' -1 2>/dev/null || real=
  case "$real" in
    ''|*[!0-9]*) [ ! -f "$GD/uak-preflight" ] || [ -z "$(find "$GD/uak-preflight" -mmin -720 2>/dev/null)" ] || return 0
      touch "$GD/uak-preflight" 2>/dev/null;;
    *) [ ! -f "$GD/uak-preflight" ] || { IFS= read -r at < "$GD/uak-preflight" || :; }
      case "$at" in ''|*[!0-9]*) ;; *) [ $((real - at)) -ge 43200 ] || [ "$at" -gt "$real" ] || return 0;; esac
      printf '%s\n' "$real" > "$GD/uak-preflight" 2>/dev/null;;
  esac
  if ! command -v gh >/dev/null 2>&1; then
    say "PREFLIGHT: gh is not installed; the agent cannot open PRs. bash .uak/bin/wt pr prints the URL for the human."
  elif ! gh auth status >/dev/null 2>&1; then
    say "PREFLIGHT: gh is not logged in (gh auth login); until then bash .uak/bin/wt pr prints the PR URL for the human."
  fi
}
# 30 min before the freeze, every next/digest says it once. Why (Reap buildathon): 6 PRs were still open at
# the extended deadline; nobody had been told that unfinished work would not get in.
freeze_warning() {
  local f=; coord_cfg Freeze-Epoch 0 2>/dev/null; f=$coord_v; case "$f" in ''|*[!0-9]*) return 0;; esac
  [ "$f" -gt 0 ] && [ "$NOW" -lt "$f" ] && [ $((f - NOW)) -le 1800 ] || return 0
  say "FREEZE in $(((f - NOW + 59) / 60)) min: finish the criterion and run uak done, or release; after the freeze a task needs a human uak allow."
}
# What THIS machine lacks, said by `uak next` (UAK-258). Notes, never gates: nothing here hides, reorders or blocks a task
# (coord_next only prefers a task whose tools are here to one that needs a missing one, inside the same priority).
#   machine_notes lacking VERIFY   sets MN_MISSING to the tools of VERIFY this machine does not have (blank-separated)
#   machine_notes tools ID VERIFY  prints the one line naming them (nothing when none), and the --json field
#   machine_notes kit              prints the one line about a newer kit release (nothing when none), and the --json fields
# What counts as a tool: VERIFY is cut at && || ; and newlines outside quotes; in each part the words NAME=value, ! time exec
# command env nohup and a whole `cd DIR` are passed over and the next word is judged, only when it is a plain name of
# lower-case letters, digits and . _ + - (not a path, a variable, a quoted or composed word: a file the task is to create or
# a shell construct is never judged). It is missing when `command -v` does not find it (builtins and keywords are found)
# and no file of that name is in the usual tool folders PATH can lack (an agent's shell often has a shorter PATH). A part
# of four or more plain lower-case words is prose ("check the demo by hand"), not judged. On macOS `xcodebuild` is a stub
# without a full Xcode: it counts only with an Xcode.app developer directory. Why (the iPhone project, v6.9.0): a task that
# needed xcodebuild and xcodegen was offered to a Mac without them and found out after the claim.
#   machine_notes version V        sets MN_VER and MN_NUM (a strict vN.N.N check), quote P sets MN_Q, cache FILE MN_AT/TAG/HOME
# The newer kit: the answer of `git ls-remote --tags` (the command and low-speed limit of `uak start`) is cached with its time
# in the clone's common git directory (uak-kit-latest) and asked again after a day, a failed ask included (an offline laptop
# does not wait on every next); UAK_KIT_PIN set: nothing, no ask. UAK-314: `next` never waits on that ask (a server that
# accepted and stayed silent made the first `next` of the day wait 31 s): one `next` starts it in the background
# (kit_latest_ask, stopped after 20 s) and waits for it under 2 s (about 1 s); the cache is untrusted input, read only
# when it is exactly what the kit writes, and no value of it reaches arithmetic before its digits are checked.
machine_notes() {
  local mode=$1 id= v= part= parts= i= c= q= n= w= d= found= seen= pure= out=
  local mine= newest= tag= at= home= cdir= line= kurl= tdir= tfrom= pull= kmode= qh= x= a= b= e= na=0 ntag=0 nmine=0 kc= kl=
  case "$mode" in
  lacking|tools)
    if [ "$mode" = tools ]; then v=$3 id=$2; else v=$2 id=; fi
    MN_MISSING=
    v=${v#\`}; v=${v%\`}
    # A Verify that says there is no command is no tool (UAK-314): none, manual, n/a or - as the whole of it, any case.
    x=$v
    while :; do case "$x" in [[:space:]]*) x=${x#?};; *[[:space:]]) x=${x%?};; *) break;; esac; done
    case "$x" in [Nn][Oo][Nn][Ee]|[Mm][Aa][Nn][Uu][Aa][Ll]|[Nn]/[Aa]|-) return 0;; esac
    n=${#v}
    for ((i = 0; i < n; i++)); do
      c=${v:i:1}
      if [ -n "$q" ]; then
        [ "$c" != "$q" ] || q=
        [ "$c" != $'\n' ] || c=' '
        part="$part$c"; continue
      fi
      case "$c" in
        "'"|'"') q=$c; part="$part$c";;
        '\') part="$part$c${v:i+1:1}"; i=$((i + 1));;
        ';'|$'\n') parts="$parts$part"$'\n'; part=;;
        '&'|'|') if [ "${v:i+1:1}" = "$c" ]; then i=$((i + 1)); parts="$parts$part"$'\n'; part=; else part="$part$c"; fi;;
        *) part="$part$c";;
      esac
    done
    parts="$parts$part"
    set -f
    while IFS= read -r part || [ -n "$part" ]; do
      set -- $part
      [ $# -gt 0 ] || continue
      [ "$1" != cd ] || continue
      pure=yes; for w in "$@"; do case "$w" in ''|*[!a-z]*) pure=no;; esac; done
      [ "$pure" = no ] || [ $# -lt 4 ] || continue
      while [ $# -gt 0 ]; do
        case "$1" in
          '!'|time|exec|command|env|nohup|[A-Za-z_]*=*) shift; continue;;
        esac
        break
      done
      [ $# -gt 0 ] || continue
      w=$1
      case "$w" in ''|-*|*[!a-z0-9._+-]*) continue;; esac
      case " $seen " in *" $w "*) continue;; esac
      seen="$seen $w"
      found=no
      if command -v "$w" > /dev/null 2>&1; then found=yes; fi
      if [ "$found" = no ]; then
        for d in /opt/homebrew/bin /usr/local/bin /usr/local/sbin /snap/bin "$HOME/.local/bin" "$HOME/.cargo/bin" "$HOME/go/bin" "$HOME/.bun/bin" "$HOME/.deno/bin"; do
          if [ -x "$d/$w" ] || [ -x "$d/$w.exe" ]; then found=yes; break; fi
        done
      fi
      if [ "$found" = yes ] && [ "$w" = xcodebuild ] && [ "$(uname -s 2> /dev/null)" = Darwin ]; then
        d=$(xcode-select -p 2> /dev/null) || d=
        case "$d" in *.app/Contents/Developer*) ;; *) found=no;; esac
      fi
      [ "$found" = yes ] || MN_MISSING="${MN_MISSING:+$MN_MISSING }$w"
    done <<EOF2
$parts
EOF2
    set +f
    [ "$mode" = tools ] && [ -n "$MN_MISSING" ] || return 0
    out=${MN_MISSING// /, }
    say "Missing here: the Verify of $id names $out, which this machine does not have (not on PATH or in the usual tool folders). It is still yours to take: install what it names first, or run another task."
    [ -z "${UAK_JSON_META:-}" ] || printf 'missing_tools\t%s\n' "$MN_MISSING" >> "$UAK_JSON_META" 2> /dev/null || :
    return 0;;
  version)
    # MN_VER: V when it is three numbers of 1 to 6 digits joined by dots (all a cache, a VERSION file or a tag of the
    # server may say), else empty; MN_NUM: its value, for comparing. The digits are checked before any arithmetic.
    v=$2 MN_VER= MN_NUM=0
    case "$v" in ''|*[!0-9.]*|.*|*.|*..*) return 0;; esac
    a=${v%%.*} x=${v#*.}
    case "$x" in *.*) ;; *) return 0;; esac
    b=${x%%.*} e=${x#*.}
    case "$e" in *.*) return 0;; esac
    [ "${#a}" -le 6 ] && [ "${#b}" -le 6 ] && [ "${#e}" -le 6 ] || return 0
    MN_VER=$v MN_NUM=$((10#$a * 1000000000000 + 10#$b * 1000000 + 10#$e))
    return 0;;
  quote)
    # MN_Q: the path P as one word to paste into a shell: as it is when it has only letters, digits and / . _ : + , @ % = -,
    # in double quotes when it adds only spaces, else in single quotes (each ' written '\'').
    v=$2 q="'"
    case "$v" in
      *[!A-Za-z0-9/._:+,@%=-]*)
        case "$v" in
          *[!A-Za-z0-9/._:+,@%=\ -]*)
            x=$v MN_Q=
            while :; do case "$x" in *"$q"*) MN_Q="$MN_Q${x%%"$q"*}$q\\$q$q"; x=${x#*"$q"};; *) break;; esac; done
            MN_Q="$q$MN_Q$x$q";;
          *) MN_Q="\"$v\"";;
        esac;;
      *) MN_Q=$v;;
    esac
    return 0;;
  cache)
    # MN_AT, MN_TAG, MN_HOME: what the cache FILE says, only when it is exactly what the kit writes: "EPOCH VERSION" (the
    # version may be empty: no tag) and a line with the kit's folder (absolute, no control character; empty when unknown
    # or when that folder has no install.sh). Anything else is no cache: nothing of it is used or printed.
    MN_AT= MN_TAG= MN_HOME=
    [ -f "$2" ] || return 0
    { IFS= read -r -n 40 line && IFS= read -r -n 1024 home; } 2> /dev/null < "$2" || :
    [ "${#line}" -lt 40 ] && [ "${#home}" -lt 1024 ] || return 0
    case "$line" in [1-9]*' '*) at=${line%% *} tag=${line#* };; *) return 0;; esac
    case "$at" in *[!0-9]*) return 0;; esac
    [ "${#at}" -le 11 ] || return 0
    if [ -n "$tag" ]; then machine_notes version "$tag"; [ "$MN_VER" = "$tag" ] || return 0; fi
    case "$home" in
      '') ;;
      /*|[A-Za-z]:[\\/]*)
        # C0 and DEL, a C1 control written in UTF-8 (\302 then one of the 32 bytes) and a lone C1 byte after an ASCII
        # one (after a lead byte it is part of a letter: an N with a tilde is \303\221). The bytes are listed, not a range.
        x=$'\200\201\202\203\204\205\206\207\210\211\212\213\214\215\216\217\220\221\222\223\224\225\226\227\230\231\232\233\234\235\236\237'
        case "$home" in *[[:cntrl:]]*|*$'\302'[$x]*|*[[:print:]][$x]*) return 0;; esac
        [ -f "$home/install.sh" ] || home=;;
      *) return 0;;
    esac
    MN_AT=$at MN_TAG=$tag MN_HOME=$home
    return 0;;
  claim)
    # UAK-393: noclobber protects regular files only. Opening a FIFO would wait for a reader.
    # Reserve the warning with a directory so even a pipe at the warning path cannot block next.
    kl=$2
    if [ -L "$kl" ] || { [ -e "$kl" ] && [ ! -f "$kl" ]; }; then
      if { declare -F uak_dir_new >/dev/null || . "$UAK_BIN/lib/lock.sh" 2>/dev/null; } && uak_dir_new "$kl.warned"; then
        say "Kit: the check for a newer kit is off: uak-kit-latest.ask is not a regular file. Move it aside to resume the check."
      fi
      return 1
    fi
    if [ ! -L "$kl.warned" ] && [ -d "$kl.warned" ] && [ -f "$kl.warned/.uak-new" ]; then
      rm -f "$kl.warned/.uak-new" 2>/dev/null && rmdir "$kl.warned" 2>/dev/null || :
    fi
    ( set -C; printf '%s %s\n' "$NOW" "$3" > "$kl" ) 2> /dev/null;;
  kit)
    [ -z "${UAK_KIT_PIN:-}" ] || return 0
    { IFS= read -r -n 40 mine < "$UAK_BIN/../VERSION"; } 2> /dev/null || :
    machine_notes version "${mine%$'\r'}"; mine=$MN_VER nmine=$MN_NUM
    [ -n "$mine" ] || return 0
    git_dir_var "$ROOT"; [ -n "$GD" ] || return 0
    cdir=${GD%/}
    if [ -f "$cdir/commondir" ]; then
      IFS= read -r line < "$cdir/commondir" || :
      line=${line//$'\r'/}
      case "$line" in
        '') ;;
        /*|[A-Za-z]:[\\/]*) cdir=$line;;
        *) # ../.. (what git writes) is taken off the end, so the main checkout below is a plain path
          while :; do case "$line" in ..|../*) cdir=${cdir%/*} line=${line#..}; line=${line#/};; *) break;; esac; done
          [ -z "$line" ] || cdir=$cdir/$line;;
      esac
    fi
    kc=$cdir/uak-kit-latest kl=$cdir/uak-kit-latest.ask
    machine_notes cache "$kc"; at=$MN_AT tag=$MN_TAG home=$MN_HOME
    [ -z "$at" ] || [ "$at" -le "$NOW" ] || at= tag= home=
    kurl=${UAK_KIT_URL:-https://github.com/JoahanMorales/upiixia-agentic-kit}
    if [ -z "$at" ] || [ $((NOW - at)) -ge 86400 ]; then
      # Older than a day (or none): one next asks. The claim KL, made with noclobber (O_EXCL, never a mkdir), says who:
      # "EPOCH ask" for 60 s, or "EPOCH off" for a day when the cache cannot be written (a folder, a read-only file).
      # A claim past its time or not in that form is removed and the claim tried once more (a folder there: no ask).
      d=
      if [ -d "$kc" ] || { [ ! -L "$kc" ] && [ -e "$kc" ] && [ ! -w "$kc" ]; }; then d=$kc; fi
      w=ask; [ -z "$d" ] || w=off
      found=
      if machine_notes claim "$kl" "$w"; then found=yes
      elif [ ! -L "$kl" ] && [ -f "$kl" ]; then
        x=; { IFS= read -r -n 40 x; } 2> /dev/null < "$kl" || :
        c=; case "$x" in [1-9]*' 'ask|[1-9]*' 'off) c=${x%% *};; esac
        case "$c" in *[!0-9]*) c=;; esac
        [ "${#c}" -le 11 ] || c=
        n=60; case "$x" in *' 'off) n=86400; [ -n "$d" ] || n=0;; esac
        if [ -n "$c" ] && [ "$c" -le "$NOW" ] && [ $((NOW - c)) -lt "$n" ]; then :
        # an empty claim is one being written, unless it is a minute old (a process killed between open and write)
        elif [ -n "$x" ] || [ -n "$(find "$kl" -mmin +1 2> /dev/null)" ]; then
          rm -f "$kl" 2> /dev/null
          if machine_notes claim "$kl" "$w"; then found=yes; fi
        fi
      fi
      if [ "$found" = yes ] && [ -z "$d" ]; then
        # Ours. The cache once more (another next may have just finished an ask), then the time first, so no other next
        # asks within the day even if this ask fails or is stopped; then the ask, in the background.
        machine_notes cache "$kc"
        if [ -n "$MN_AT" ] && [ "$MN_AT" -le "$NOW" ] && [ $((NOW - MN_AT)) -lt 86400 ]; then
          at=$MN_AT tag=$MN_TAG home=$MN_HOME
          rm -f "$kl" 2> /dev/null
        else
          home=
          if [ -z "${UAK_KIT_HOME:-}" ]; then
            home=$(git -C "$ROOT" config --get uak.kitHome 2> /dev/null) || home=
            [ -z "$home" ] || [ -f "$home/install.sh" ] || home=
          fi
          if [ -n "${UAK_KIT_HOME:-}" ]; then tdir=$UAK_KIT_HOME; else tdir=$home; fi
          # asked from the git directory, not the worktree: a Windows process holds its folder, and a worktree must be removable
          if [ -n "$tdir" ] && [ -e "$tdir/.git" ]; then tfrom=origin; else tdir=$cdir tfrom=$kurl; fi
          x=$kc.$NOW.$$.tmp
          if { printf '%s %s\n%s\n' "$NOW" "$tag" "$home" > "$x" && mv -f "$x" "$kc"; } 2> /dev/null; then
            # a folder from git config that the cache refuses (a control character) is dropped: the cache must read back
            machine_notes cache "$kc"
            if [ "$MN_AT" != "$NOW" ]; then home=; { printf '%s %s\n\n' "$NOW" "$tag" > "$x" && mv -f "$x" "$kc"; } 2> /dev/null || :; fi
            kit_latest_ask "$kc" "$kl" "$tdir" "$tfrom" "$home" "$NOW" < /dev/null > /dev/null 2>&1 &
            # Wait for it a little (a server that answers does so in well under a second): at most 10 rounds of 0.1 s
            # and under 2 s by the clock; a silent server is left to the ask, its answer shows from the next `next` on.
            c=$! n=0 a=$SECONDS
            while [ "$n" -lt 10 ] && [ $((SECONDS - a)) -lt 2 ] && kill -0 "$c" 2> /dev/null; do
              sleep 0.1 2> /dev/null || :
              n=$((n + 1))
            done
            machine_notes cache "$kc"
            [ "$MN_AT" != "$NOW" ] || tag=$MN_TAG home=$MN_HOME
          else
            rm -f "$x" 2> /dev/null
            d=$kc
            [ ! -L "$kl" ] && [ -f "$kl" ] && { printf '%s off\n' "$NOW" > "$kl"; } 2> /dev/null || :
          fi
        fi
      fi
      if [ "$found" = yes ] && [ -n "$d" ]; then
        x=${d//[[:cntrl:]]/?}   # kit-lint: ok (a path of the git directory: short by construction)
        say "Kit: the check for a newer kit is off: $x cannot be written (a folder or a read-only file is there). It stays off, and this is said once a day, until that path can be written."
      fi
    fi
    [ -z "${UAK_KIT_HOME:-}" ] || home=$UAK_KIT_HOME
    newest= na=0
    if [ -n "$home" ]; then
      x=; { IFS= read -r -n 40 x < "$home/kit/.uak/VERSION"; } 2> /dev/null || :
      machine_notes version "${x%$'\r'}"; newest=$MN_VER na=$MN_NUM
    fi
    machine_notes version "$tag"; tag=$MN_VER ntag=$MN_NUM
    if [ -n "$tag" ] && [ "$ntag" -gt "$na" ]; then
      newest=$tag na=$ntag
      if [ -n "$home" ] && [ -e "$home/.git" ]; then pull=git; elif [ -n "$home" ]; then pull=clone; fi
    fi
    [ -n "$newest" ] && [ "$na" -gt "$nmine" ] || return 0
    uak_cfg_var "$ROOT/.uak/PROJECT.md" Mode sprint; kmode=$CFG
    case "$kmode" in sprint|marathon) ;; *) kmode=sprint;; esac
    # --update names the main checkout (the folder of the common git directory), wherever this next runs: a task
    # worktree is not where the kit is installed. A bare repository's worktree has none: this checkout then.
    x=$ROOT
    case "$cdir" in */.git) [ ! -d "${cdir%/.git}" ] || x=${cdir%/.git};; esac
    machine_notes quote "$x"; x=$MN_Q
    if [ -n "$home" ]; then
      machine_notes quote "$home"; qh=$MN_Q
      case "$pull" in git) line="git -C $qh pull --ff-only, then ";; clone) line="git clone --depth 1 $kurl $qh, then ";; *) line=;; esac
      line="${line}bash $qh/install.sh --mode $kmode --update $x"
    else
      line="git clone --depth 1 $kurl <folder>, then bash <folder>/install.sh --mode $kmode --update $x"
    fi
    say "Kit: this project runs uak $mine and $newest is out. Not blocking; to update: $line   (keeps PROJECT.md, TASKS.md and OWNERS.md; commit and push it)"
    if [ -n "${UAK_JSON_META:-}" ]; then
      printf 'kit_here\t%s\nkit_newest\t%s\nkit_command\t%s\n' "$mine" "$newest" "$line" >> "$UAK_JSON_META" 2> /dev/null || :
    fi
    return 0;;
  esac
}
# The ask of `machine_notes kit`, run in the background (stdin, stdout and stderr on /dev/null) by the one `next` that
# holds the claim KL: `git ls-remote --tags` of the kit (the command and low-speed limit of `uak start`) from TDIR at FROM,
# stopped by its own clock after 20 s (no `timeout` needed): the ask and every process under it (an https helper, a
# stand-in's child) are listed before the first signal and ended one PID at a time, as the hook's start_kill_tree does
# (on Git Bash each is stopped first and the listing repeated, UAK-221; never a process group nor PID 0: KILL_GUARD).
# Its answer is read like the cache (a tag counts only as vN.N.N, machine_notes version) and the newest is written to a
# temp file renamed over KC with the time AT and the kit's folder HOME. A failed or stopped ask writes nothing: the time
# its caller wrote first stays, so it is not repeated within the day. Then the claim goes (when it is still this ask's).
kit_latest_ask() {
  local kc=$1 kl=$2 tdir=$3 from=$4 home=$5 at=$6 out= tmp= g= ok= l= p= v= best= bn=-1 k=0 s=$SECONDS tb=$'\t' x= w=' ' n= u= c=
  out=$kc.$at.$$.out tmp=$kc.$at.$$.tmp
  cd / 2> /dev/null || :
  ! type uak_caller_ssh > /dev/null 2>&1 || uak_caller_ssh
  GIT_TERMINAL_PROMPT=0 git -C "$tdir" -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=5 ls-remote --tags --refs "$from" 'v*' > "$out" 2> /dev/null &
  g=$!
  while kill -0 "$g" 2> /dev/null; do
    if [ $((SECONDS - s)) -ge 20 ]; then
      p=$g k=0
      while [ -n "$p" ] && [ "$k" -lt 10 ]; do
        l="$l $p"
        case "${OSTYPE:-}" in msys*|cygwin*)
          # W: what stands for a native program (git); it gets no signal, its Windows process is ended (UAK-490, the hook)
          for v in $p; do
            x=; { IFS= read -r x < "/proc/$v/exename"; } 2> /dev/null || :
            case "$x" in /usr/bin/*|/bin/*) kill -STOP "$v" 2> /dev/null; c="$c $v";; *) w="$w$v ";; esac
          done;;
        esac
        p=$({ ps -A -o pid= -o ppid= 2> /dev/null || ps -e 2> /dev/null; } |
            awk -v s="$l " '{ a = $1; b = $2; if (a !~ /^[0-9]+$/) { a = $2; b = $3 } }   # Git Bash: a flag (I, S, O) may come first
              a ~ /^[0-9]+$/ && index(s, " " b " ") && !index(s, " " a " ") { printf " %s", a }')
        k=$((k + 1))
      done
      # C: what was stopped. A Bash of it that became a git just before its STOP is native; it still gets the CONT.
      for v in $c; do
        x=; { IFS= read -r x < "/proc/$v/exename"; } 2> /dev/null || :
        case "$x" in /usr/bin/*|/bin/*) ;; *) w="$w$v ";; esac
      done
      if [ "$w" != ' ' ]; then
        # The hook's start_native_tree, which says why: the time (U), then the Windows PIDs, then one PowerShell that opens,
        # compares and ends (the same script); without it the gits alone, those that still are what they were.
        x=${EPOCHREALTIME:-$(date +%s).000000}; u=$((${x//[!0-9]/} - 20000)); p=   # kit-lint: ok (a time: 17 characters)
        for v in $w; do
          x=; { IFS= read -r x < "/proc/$v/exename"; } 2> /dev/null || :
          [ "$x" != '<defunct>' ] || continue
          x=; { IFS= read -r x < "/proc/$v/winpid"; } 2> /dev/null || :
          case "$x" in ''|*[!0-9]*|0*) ;; *) p="$p $v:$x" n="$n $x";; esac
        done
        if [ -n "$p" ] && ! read -r -t 10 x < <(KILL_PIDS=$n KILL_BORN=$u MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' powershell -NoProfile -NonInteractive -Command '$ErrorActionPreference = 0; $t = [Diagnostics.Stopwatch]::StartNew()
          $last = [long]$env:KILL_BORN * 10 + 116444736000000000
          $pin = @{}; $born = @{}; $up = @{}; $roots = @()
          function Pin($i) {
            $born[$i] = 0
            try { $pin[$i] = [Diagnostics.Process]::GetProcessById($i); if ($pin[$i].Handle) { $born[$i] = $pin[$i].StartTime.ToFileTimeUtc() } } catch { }
          }
          function Below($links) {
            $c = $roots
            do {
              $n = $c.Count
              foreach ($i in @($links.Keys)) {
                $u = $links[$i]
                if ($c -contains $i -or $c -notcontains $u) { continue }
                if (-not $born.ContainsKey($i)) { Pin $i }
                if ($born[$i] -ge $born[$u]) { $c += $i }
              }
            } while ($c.Count -gt $n)
            $c
          }
          foreach ($i in -split $env:KILL_PIDS) { $i = [int]$i; Pin $i; if ($born[$i] -and $born[$i] -le $last) { $roots += $i } }
          while ($roots.Count -and $t.ElapsedMilliseconds -lt 5000) {
            $held = $born.Clone(); $may = $up.Clone()
            foreach ($r in Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId -OperationTimeoutSec 4) {
              $i = [int]$r.ProcessId; $may[$i] = [int]$r.ParentProcessId
              if ($held.ContainsKey($i)) { $up[$i] = $may[$i] }
            }
            $null = Below $may
            if ($born.Count -eq $held.Count) { break }
          }
          if ($t) { $c = @(Below $up); foreach ($i in $c) { try { $pin[$i].Kill() } catch { } }; [string]$c }' < /dev/null 2> /dev/null); then
          set --
          for v in $p; do
            x=; { IFS= read -r x < "/proc/${v%:*}/exename"; } 2> /dev/null || :
            [ "$x" != '<defunct>' ] || continue
            x=; { IFS= read -r x < "/proc/${v%:*}/winpid"; } 2> /dev/null || :
            [ "$x" != "${v#*:}" ] || set -- "$@" /PID "$x"
          done
          [ "$#" -eq 0 ] || read -r -t 2 x < <(MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' taskkill /F "$@" < /dev/null > /dev/null 2>&1; echo) || :
        fi
      fi
      for v in $l; do case "$w" in *" $v "*) ;; *) kill -TERM "$v" 2> /dev/null;; esac; done
      for v in $c; do kill -CONT "$v" 2> /dev/null; done
      sleep 1 2> /dev/null || :
      for v in $l; do
        case "$w" in *" $v "*) continue;; esac
        kill -0 "$v" 2> /dev/null || continue
        # One that took the TERM without ending and became a git since: no KILL to it either.
        case "${OSTYPE:-}" in msys*|cygwin*)
          x=; { IFS= read -r x < "/proc/$v/exename"; } 2> /dev/null || :
          case "$x" in /usr/bin/*|/bin/*) ;; *) w="$w$v "; continue;; esac;;
        esac
        kill -KILL "$v" 2> /dev/null
      done
      # A native git nobody could end: the `wait` below must not wait for it.
      case "$w" in *" $g "*) ! kill -0 "$g" 2> /dev/null || disown "$g" 2> /dev/null || :;; esac
      break
    fi
    # 0.1 s for the first second (the caller waits about that long for the answer), then 0.5 s
    if [ "$k" -lt 10 ]; then sleep 0.1 2> /dev/null || sleep 1; else sleep 0.5 2> /dev/null || sleep 1; fi
    k=$((k + 1))
  done
  wait "$g" 2> /dev/null && ok=yes
  k=0
  if [ "$ok" = yes ]; then
    while [ "$k" -lt 10000 ] && IFS= read -r -n 300 l; do
      k=$((k + 1))
      case "$l" in *"$tb"refs/tags/v*) v=${l##*"$tb"refs/tags/v};; *) continue;; esac
      machine_notes version "$v"
      [ -n "$MN_VER" ] && [ "$MN_NUM" -gt "$bn" ] || continue
      best=$MN_VER bn=$MN_NUM
    done < "$out"
    { printf '%s %s\n%s\n' "$at" "$best" "$home" > "$tmp" && mv -f "$tmp" "$kc"; } 2> /dev/null || :
  fi
  rm -f "$out" "$tmp" 2> /dev/null
  l=; { IFS= read -r -n 40 l < "$kl"; } 2> /dev/null || :
  [ "$l" != "$at ask" ] || rm -f "$kl" 2> /dev/null
}
# A registered reviewer (not retired) is never offered implementation work by `next`: the candidate loop runs on a
# missing backlog, and the "no candidate" lines it then prints are replaced by what a reviewer can do. An identity that
# is not a reviewer runs coord_next untouched. Why (test round 2026-11-13, r3 P3-6): `UAK_AGENT=luis-r uak next`
# offered HACK-001 to claim to the registered reviewer identity. Tasks it holds and reviews waiting stay offered.
next_for_role() {
  local saved_backlog=$BACKLOG line= out= rc=0 text= f= way=
  local -a recs=()
  if [ -z "$AGENT" ] || [ ! -f "$TX/roles/reviewers/$AGENT.md" ] || [ -f "$TX/meta/retired/$AGENT.md" ]; then
    coord_next || rc=$?
    next_ahead; return "$rc"
  fi
  BACKLOG=$TXROOT/no-backlog-for-reviewers
  text=$(coord_next) || rc=$?
  BACKLOG=$saved_backlog
  # UAK-354: with a task of the backlog AVAILABLE (no record, or a record that says so) the way back is named.
  if [ -f "$BACKLOG" ]; then case "$text" in *"No eligible candidate"*)
    for f in "$TX"/tasks/*.md; do [ ! -f "$f" ] || recs[${#recs[@]}]=$f; done
    way=$(awk -v bl="$BACKLOG" '
      { sub(/\r$/, "") }
      FILENAME == bl { if (/^## [A-Z][A-Z0-9]*-[0-9]/ && !($2 in st)) { print $2; exit }; next }
      FNR == 1 { id = FILENAME; sub(/.*\//, "", id); sub(/\.md$/, "", id); done = 0 }
      !done && index($0, "State: ") == 1 { done = 1; if (substr($0, 8) != "AVAILABLE") st[id] = 1 }
    ' ${recs[@]+"${recs[@]}"} "$BACKLOG");; esac; fi
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      "No eligible candidate"*) line="Nothing to review right now. $AGENT is a registered reviewer: it is offered reviews, never implementation work. Wait for one: bash .uak/bin/uak wait --for message"
        case "$AGENT" in -*) way=;; esac   # unregister-reviewer takes no such name
        [ -z "$way" ] || line="$line"$'\n'"Tasks are AVAILABLE. For $AGENT to be offered them, a human takes the role back from the main checkout: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak unregister-reviewer $AGENT";;
      "Why: the backlog has no tasks"*) continue;;
    esac
    out="$out$line"$'\n'
  done <<EOF2
$text
EOF2
  printf '%s' "$out"
  return "$rc"
}
# status and next: the deadline reconcile (a tick transaction) first, then the read on its fresh clone.
# The reconcile is housekeeping: if it fails, status/next still answer from a plain read. Why (MLB hackathon): a failed
# tick made `uak status` and `uak next` exit with GIT_ERROR on Cursor/Windows.
status_run() {
  local saved_cmd=$CMD saved_id=$ID out= rc=0 line= rc_gen0=
  RC_AGE=
  # A read younger than Read-Cache seconds is served from the clone the last read or write kept (lib/cache.sh,
  # rc_get): no fetch and no tick (the deadline reconcile ran with that fetch; leases and "min ago" are computed from
  # NOW by the readers). --fresh and UAK_CACHE=off always fetch.
  ATTEMPT=read; TX="$TXROOT/try-read"
  rc_gen; rc_gen0=$RC_GEN   # before any fetch: a write that begins after this keeps a stale read out of the cache
  if rc_get; then
    COORD_INITIALIZED_TX=
  else
  CMD=tick; ID=; QUIET=yes
  # The tick's subshell also hands back what its coord_init read (lease, backlog, owners): the read below runs on the
  # same clone, so a second coord_init (6 git calls and 4 awks) read the same files again.
  if ( transaction; printf '%s\n' "$TX" "${COORD_INITIALIZED_TX:-}" "${LEASE:-}" "${REVIEW_LEASE:-}" "${BACKLOG:-}" "${OWNERS:-}" > "$TXROOT/tick-tx" ) 2> "$TXROOT/tick-error"; then
    { IFS= read -r TX; IFS= read -r line; IFS= read -r LEASE; IFS= read -r REVIEW_LEASE; IFS= read -r BACKLOG; IFS= read -r OWNERS; } < "$TXROOT/tick-tx"
    COORD_INITIALIZED_TX=; [ "$line" != "$TX" ] || [ ! -f "$BACKLOG" ] || COORD_INITIALIZED_TX=$TX
    # Keep what was just fetched (or pushed by the tick) for the next read.
    rc_put "$TX" read "$rc_gen0" || :
  else
    # No remote at all: an explicit read-only mode (the fetch already proved it, no extra ls-remote).
    if grep -q 'Remote unreachable' "$TXROOT/tick-error"; then CMD=$saved_cmd; coord_degraded_status; exit 0; fi
    CMD=$saved_cmd; ATTEMPT=read; fresh_state; COORD_INITIALIZED_TX=
    say "NOTE: deadline reconcile skipped ($(grep -m 1 -E 'ERROR|CONFLICT' "$TXROOT/tick-error" | cut -c 1-160)); showing the remote state." >&2
  fi
  fi
  CMD=$saved_cmd; ID=$saved_id; QUIET=no; coord_init
  coord_clock
  # The output is taken whole, then deduplicated in this shell: a pipe into seen_print was two more subshells.
  case "$CMD" in
    status) out=$(print_status) || rc=$?; seen_print "status${ID:+-$ID}" "$out"; budget_note; rc_age_line; return "$rc";;
    next) out=$(next_for_role) || rc=$?; seen_print next "$out"; budget_note; preflight_note; rc_age_line;;
  esac
}
# The TOKENS_BUDGET line of `tokens --budget-check` (UAK-133) for the task asked (status --task ID) or the agent's live task
# (the one `next` shows), when Token-Budget is set in PROJECT.md. This machine's transcripts only, no fetch; tokens keeps the
# total 5 min and refreshes it in the background: a call prints the last finished scan and never waits for one. Nothing without a budget (no process started) or without --json's text.
# Why (v6.7.0, left open): the warning existed only as a command nobody calls.
budget_note() {
  local id=${ID:-} owner= state= who=${AGENT:-} line=
  [ -z "${UAK_JSON_META:-}" ] || return 0
  uak_cfg_var "$ROOT/.uak/PROJECT.md" Token-Budget; [ -n "$CFG" ] || return 0
  case "$CFG" in -*|*[!0-9.,_kKmMbB' ']*) return 0;; esac   # not a positive number: nothing to warn (UAK-143)
  if [ -z "$id" ]; then
    [ -n "$who" ] || who=$(git config --get uak.agent 2>/dev/null) || :
    [ -n "$who" ] || return 0
    [ "${UAK_S_TX:-}" = "$TX" ] || state_load
    for state in CLAIMED BLOCKED REVIEW; do
      for owner in ${UAK_S_claims:-}; do
        sv claims "$owner" Owner; [ "$SV" = "$who" ] || continue
        sv claims "$owner" State; [ "$SV" = "$state" ] || continue
        id=$owner; break
      done
      [ -z "$id" ] || break
    done
  fi
  [ -n "$id" ] || return 0
  line=$(bash "$UAK_BIN/tokens" --budget-check "$id" --local 2>/dev/null) || return 0
  [ -z "$line" ] || say "$line"
}
# The last line of a read served from the cache (the first line of next and status is parsed: bin/up reads it). --json gets it as the claims_age key (json.sh), never as text.
rc_age_line() {
  [ -n "${RC_AGE:-}" ] || return 0
  if [ -n "${UAK_JSON_META:-}" ]; then printf 'claims_age\t%s\n' "$RC_AGE" >> "$UAK_JSON_META" 2>/dev/null || :
  else say "claims as of $RC_AGE s ago"; fi
}
digest_run() {
  local out= rc=0 bx_sha= bx_note= bx_view= bx_w= bx_n= bx_ix= bx_um=
  ATTEMPT=1; fresh_state
  # UAK-444: the token rows and the black box live on the branch claims-box (UAK-443); the older ones stay on claims.
  # One more fetch (depth 1), for the token line only. NOTHING of claims-box is laid inside $TX, the checkout of
  # claims: that checkout holds whatever claims holds, links too, and a write there went through them (review of
  # 2026-12-22: a link on claims named as a token file of claims-box had the file it points at overwritten).
  # The digest is printed from a folder of its own, made here under the transaction's temp root (mode 700):
  #   digest-view/  every file of claims written again by git from its index with core.symlinks=false (a link of
  #                 claims is there a plain file that holds the link's text: nothing outside is read or written),
  #                 and the files of claims-box added to that index before: plain names of at most 200 characters,
  #                 mode 100644 or 100755, right under tokens/ or blackbox/
  #   digest-box/   this function's lists and that index
  # A token file on both branches: the newer one by the `updated` stamp of its first line; stamps that are equal or
  # missing: the one committed last, looked for in at most 50 commits (one bounded fetch), claims-box past them.
  # A black box file leaves its name (the line counts machines by it). A name of claims-box that claims holds as a
  # folder, or under a file of claims, is skipped and said in one line. A remote with no claims-box is no error.
  # The number of processes does not grow with the files: git writes them all at once.
  bx_view="$TXROOT/digest-view"; bx_w="$TXROOT/digest-box"; bx_ix="../digest-box/index"
  # Made new by this process and by no other (uak_dir_new, lib/lock.sh), open to this user only.
  bx_um=$(umask); umask 077
  { declare -F uak_dir_new >/dev/null || . "${UAK_BIN:-}/lib/lock.sh" 2>/dev/null; } && uak_dir_new "$bx_view" && uak_dir_new "$bx_w" || { umask "$bx_um"; gitfail "Cannot create the digest's folders in $TXROOT."; }
  umask "$bx_um"
  : > "$bx_w/add"; : > "$bx_w/both"; : > "$bx_w/undecided"; : > "$bx_w/box-list"; : > "$bx_w/stamps"; : > "$bx_w/shallow"
  git -C "$TX" ls-files -s -- tokens blackbox > "$bx_w/claims-list" 2>/dev/null || : > "$bx_w/claims-list"
  if LC_ALL=C git -C "$TX" fetch -q --depth 1 origin "+refs/heads/claims-box:refs/uak/claims-box" 2> "$TXROOT/box-error"; then
    bx_sha=$(git -C "$TX" rev-parse -q --verify "refs/uak/claims-box^{commit}" 2>/dev/null) || bx_sha=
    [ -z "$bx_sha" ] || git -C "$TX" ls-tree -r "$bx_sha" -- tokens blackbox > "$bx_w/box-list" 2>/dev/null || bx_sha=
    [ -n "$bx_sha" ] || bx_note="the branch claims-box could not be read (the branch holds no readable commit): the token rows and black box files it holds are not counted above."
  elif ! grep -qi "couldn't find remote ref" "$TXROOT/box-error"; then
    bx_note=$(head -n 1 "$TXROOT/box-error" | LC_ALL=C tr -d '\000-\037\177' | LC_ALL=C cut -c1-200)
    bx_note="the branch claims-box could not be read (${bx_note:-git fetch failed}): the token rows and black box files it holds are not counted above."
  fi
  # What claims holds under the two folders (mode sha stage TAB path), then what claims-box holds (mode type sha TAB path).
  # A folder of claims inside tokens/ or blackbox/ is not written to the view (a line "0 000… TAB path" takes an entry
  # out of the index): the token line reads tokens/*.md as files, and sed stops at a folder with such a name.
  LC_ALL=C awk -v d="$bx_w" '
      { t = index($0, "\t"); if (!t) next
        n = split(substr($0, 1, t - 1), m, " "); raw = substr($0, t + 1); p = raw; sub(/^"/, "", p) }
      n == 3 && m[3] ~ /^[0-9]$/ {
        cm[p] = m[1]; k = split(p, seg, "/"); pre = seg[1]
        for (i = 2; i <= k; i++) { isdir[pre] = 1; pre = pre "/" seg[i] }
        if (k > 2) { z = m[2]; gsub(/./, "0", z); print "0 " z "\t" raw > (d "/add") }
        next }
      n == 3 && m[2] == "blob" && (m[1] == "100644" || m[1] == "100755") {
        s = index(p, "/"); top = substr(p, 1, s - 1); name = substr(p, s + 1)
        if ((top != "tokens" && top != "blackbox") || name !~ /^[A-Za-z0-9._-]+\.md$/ || index(name, "..") || length(name) > 200) next
        if ((top in cm) || (p in isdir)) { clash++; next }
        if (p in cm) {
          if (top == "blackbox") next
          if (cm[p] == "100644" || cm[p] == "100755") { print m[1] " " m[3] "\t" p > (d "/both"); next } }
        print m[1] " " m[3] "\t" p > (d "/add") }
      END { if (clash) print clash > (d "/clash") }' "$bx_w/claims-list" "$bx_w/box-list"
  if [ -n "$bx_sha" ]; then
    if [ -s "$bx_w/both" ]; then
      # The first line of every token file of both branches, in one process: `# Tokens · machine M · updated STAMP · …`.
      LC_ALL=C git -C "$TX" grep --no-color --no-column -a -n -G -e '^# Tokens .* updated ' refs/uak/claims refs/uak/claims-box -- tokens > "$bx_w/stamps" 2>/dev/null || :
      LC_ALL=C awk -v d="$bx_w" '
        NR == FNR { p = substr($0, index($0, "\t") + 1); line[p] = $0; order[++n] = p; next }
        { if (index($0, "refs/uak/claims-box:") == 1) { side = "b"; r = substr($0, 21) }
          else if (index($0, "refs/uak/claims:") == 1) { side = "c"; r = substr($0, 17) }
          else next
          c = index(r, ":"); p = substr(r, 1, c - 1); r = substr(r, c)
          if (!(p in line) || index(r, ":1:# Tokens ") != 1 || ((side, p) in st)) next
          u = index(r, " updated "); s = substr(r, u + 9, 17)
          if (u && s ~ /^[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]Z$/) st[side, p] = s }
        END { for (i = 1; i <= n; i++) { p = order[i]; a = st["c", p]; b = st["b", p]
            if (a != "" && b != "" && a != b) { if (b > a) print line[p] >> (d "/add") }
            else print line[p] > (d "/undecided") } }' "$bx_w/both" "$bx_w/stamps"
    fi
    if [ -s "$bx_w/undecided" ]; then
      # The stamps do not tell: the commits do, in a history of at most 50 commits a branch. A commit at the edge of
      # that history ($TX/.git/shallow) shows every file as its own: it dates nothing.
      LC_ALL=C git -C "$TX" fetch -q --depth 50 origin "+refs/heads/claims:refs/uak/claims-deep" "+refs/heads/claims-box:refs/uak/claims-box-deep" 2>/dev/null || :
      [ ! -f "$TX/.git/shallow" ] || cat "$TX/.git/shallow" > "$bx_w/shallow"
      git -C "$TX" log --format='C %H %ct' --name-only refs/uak/claims-deep -- tokens > "$bx_w/log-c" 2>/dev/null || : > "$bx_w/log-c"
      git -C "$TX" log --format='B %H %ct' --name-only refs/uak/claims-box-deep -- tokens > "$bx_w/log-b" 2>/dev/null || : > "$bx_w/log-b"
      LC_ALL=C awk -v d="$bx_w" '
        index($0, "\t") { p = substr($0, index($0, "\t") + 1); line[p] = $0; order[++n] = p; next }
        /^[0-9a-f]+$/ { sh[$0] = 1; next }
        $1 == "C" || $1 == "B" { side = $1; known = !($2 in sh); when = $3; next }
        known && ($0 in line) && !((side, $0) in at) { at[side, $0] = when }
        END { for (i = 1; i <= n; i++) { p = order[i]; a = at["C", p]; b = at["B", p]
            if (!(a != "" && b != "" && a + 0 > b + 0)) print line[p] >> (d "/add") } }' "$bx_w/undecided" "$bx_w/shallow" "$bx_w/log-c" "$bx_w/log-b"
    fi
    bx_n=; [ ! -s "$bx_w/clash" ] || IFS= read -r bx_n < "$bx_w/clash" || :
    case "$bx_n" in ''|*[!0-9]*) ;; *)
      bx_note="$bx_n file(s) of the branch claims-box were skipped (claims holds a folder with the file's name, or a file or a link where its folder is): what they hold is not counted above.";; esac
  fi
  # The index of claims, the chosen files of claims-box added to it, and one checkout of it all into the view.
  [ ! -f "$TX/.git/index" ] || cp "$TX/.git/index" "$bx_w/index" || gitfail "Cannot copy the index of claims for the digest."
  if [ -s "$bx_w/add" ] && ! GIT_INDEX_FILE=$bx_ix git -C "$TX" update-index --add --index-info < "$bx_w/add" 2> "$TXROOT/box-error"; then
    rm -f "$bx_w/index"; [ ! -f "$TX/.git/index" ] || cp "$TX/.git/index" "$bx_w/index" || gitfail "Cannot copy the index of claims for the digest."
    bx_note="the files of the branch claims-box could not be added for reading ($(head -n 1 "$TXROOT/box-error" | LC_ALL=C tr -d '\000-\037\177' | LC_ALL=C cut -c1-200)): the token rows and black box files it holds are not counted above."
  fi
  if [ -f "$bx_w/index" ] && ! GIT_INDEX_FILE=$bx_ix git -C "$TX" -c core.symlinks=false checkout-index -a -f --prefix=../digest-view/ 2> "$TXROOT/box-error"; then
    bx_note="some files could not be written for reading ($(head -n 1 "$TXROOT/box-error" | LC_ALL=C tr -d '\000-\037\177' | LC_ALL=C cut -c1-200)): what they hold is not counted above."
  fi
  out=$(dg_clone=$TX; TX=$bx_view; print_digest) || rc=$?
  # What other machines wrote is shown without its control characters (a task name of a token row reaches this text).
  out=$(printf '%s\n' "$out" | LC_ALL=C tr -d '\000-\010\013-\037\177')
  [ -z "$bx_note" ] || out="$out"$'\n'"Tokens: $bx_note"
  seen_print digest "$out"; return "$rc"
}
