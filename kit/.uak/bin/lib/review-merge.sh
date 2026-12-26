#!/usr/bin/env bash
# Bash 3.2 library: per-SHA review and an atomic merge queue.
# Why: a declared name never proves an independent approval.
RM_REASON= APPROVED_BY= RM_TIP= RM_ELIGIBLE_VIA= RM_PROOF=
RM_COUNTER=0 RM_HELD=no RM_FINISHED=no RM_TOKEN= RM_BUILD= RM_CANDIDATE= RM_BASE_TIP= RM_REVIEWED_TIP=
RM_ACTION= RM_QUEUE_REASON= RM_TREE= RM_REVIEW_MODE= RM_GH_MERGED= RM_GH_MERGE= RM_ADOPTED=no RM_MAIN= RM_GATE_PATH= RM_GATE_PORT= RM_RENEWER=

rm_config() {
  if typeset -f coord_config >/dev/null 2>&1; then coord_config "$1" "$2";
  elif [ -f "$TX/meta/config.md" ]; then
    v=$(field "$TX/meta/config.md" "$1"); printf '%s\n' "${v:-$2}"
  else printf '%s\n' "$2"; fi
}
registered_reviewer() {
  case "$1" in ''|*[!A-Za-z0-9_.-]*) return 1;; esac
  [ ! -f "$TX/meta/retired/$1.md" ] && [ -f "$TX/roles/reviewers/$1.md" ] &&
    [ "$(field "$TX/roles/reviewers/$1.md" Reviewer)" = "$1" ] &&
    [ -n "$(field "$TX/roles/reviewers/$1.md" Registered-By)" ]
}
# The human behind an identity: its Human: field on claims, else the name before the last dash (ana-2 → ana).
rm_human_of() {
  local h=
  [ ! -f "$TX/meta/agents/$1.md" ] || h=$(field "$TX/meta/agents/$1.md" Human)
  [ -n "$h" ] || h=${1%-*}
  printf '%s\n' "$h" | tr '[:upper:]' '[:lower:]'
}
# Verify and Paths as the backlog says (main's TASKS.md, plus what a human published with uak plan), not as the
# task's own record says: an agent writes its record on every claim. Why (audit, Oct 2026): a record rewritten
# with "Verify: <any command>" ran on the merger's machine. The record is the fallback for a task the backlog lacks.
rm_task_value() {
  local v=
  if [ -f "${BACKLOG:-}" ] && typeset -f task_field >/dev/null 2>&1; then v=$(task_field "$1"); fi
  [ -n "$v" ] || v=$(field "$RECORD" "$1")
  printf '%s\n' "$v"
}
# An approval counts only if its reviewer is an identity uak has seen on claims and not retired (the merge gate's rule).
# Why (private sprint v6.4.0): an approval by an unseen name made review SKIP while merge rejected it: a human-only dead end.
rm_approval_seen() {
  [ -f "$TX/meta/agents/$1.md" ] && [ ! -f "$TX/meta/retired/$1.md" ]
}
review_identity_eligible() {
  local who=${1:-$AGENT} c= until= state=
  RM_ELIGIBLE_VIA=
  if registered_reviewer "$who"; then RM_ELIGIBLE_VIA="role:$who"; return 0; fi
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] || continue
    [ "$(field "$c" Owner)" = "$who" ] || continue
    until=$(field "$c" Lease-Until); state=$(field "$c" State)
    case "$until" in ''|*[!0-9]*) continue;; esac
    case "$state" in CLAIMED|BLOCKED|REVIEW) ;; *) continue;; esac
    if [ "$NOW" -lt "$until" ]; then RM_ELIGIBLE_VIA="claim:$(field "$c" ID):$until"; return 0; fi
  done
  # An agent whose last task was integrated recently is still a real, working agent.
  # Why (UpiixSol): reviewers lost eligibility the moment their own task merged, and only a human could
  # re-register them, so reviews stalled overnight. Window: 24 h or Review-Lease-Seconds if longer.
  local window= updated= r=
  window=${REVIEW_LEASE:-86400}; case "$window" in ''|*[!0-9]*) window=86400;; esac; [ "$window" -ge 86400 ] || window=86400
  for r in "$TX"/tasks/*.md; do
    [ -f "$r" ] || continue
    [ "$(field "$r" Owner)" = "$who" ] || continue
    [ "$(field "$r" State)" = INTEGRATED ] || continue
    updated=$(field "$r" Updated); case "$updated" in ''|*[!0-9]*) continue;; esac
    if [ $((NOW - updated)) -le "$window" ]; then RM_ELIGIBLE_VIA="recent:$(field "$r" ID):$updated"; return 0; fi
  done
  return 1
}
register_reviewer_mutate() {
  local who=
  # bin/uak checked every name before this: the lines below print them inside a command that a person pastes.
  [ -n "$HUMAN" ] || UAK_CODE=human-only conflict "register-reviewer needs UAK_HUMAN (a human registers agents). From the main checkout: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak register-reviewer ${REGISTER_REVIEWER:-$ID}"
  mkdir -p "$TX/roles/reviewers"
  for who in ${REGISTER_REVIEWER:-$ID}; do
    case "$who" in ''|*[!A-Za-z0-9_.-]*) die "Invalid reviewer identity.";; esac
    # Why (Reap): 5 refusals came from agents registering themselves from their own worktree (.uak-env).
    [ "$who" != "$AGENT" ] && [ "$who" != "$HUMAN" ] ||
      conflict "The registrar cannot grant a role to themselves (you are $AGENT). The human runs it from the main checkout: cd \"\$(git rev-parse --git-common-dir)/..\" && UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak register-reviewer NAME..."
    RECORD="$TX/roles/reviewers/$who.md"
    [ ! -f "$RECORD" ] || [ "$(field "$RECORD" Reviewer)" != "$who" ] || continue
    printf '%s\n' "Reviewer: $who" 'State: REGISTERED' "Registered-By: $HUMAN" "Registered: $NOW" > "$RECORD"
  done
  # UAK-354: with every identity seen on claims in the role, `next` offers the backlog to nobody. Why (v6.13): setup
  # registered every agent and 14 AVAILABLE tasks had nobody to claim them. A human's own name and a retired one do not count.
  local f= seen=0
  REVIEW_HINT=   # a retry of the push reads the roles again
  for f in "$TX"/meta/agents/*.md; do
    [ -f "$f" ] || continue
    who=${f##*/}; who=${who%.md}
    case "$who" in scheduler|github) continue;; esac
    [ ! -f "$TX/meta/retired/$who.md" ] && [ "$(field "$f" Role)" != human ] || continue
    registered_reviewer "$who" || return 0
    seen=$((seen + 1))
  done
  [ "$seen" -gt 0 ] || return 0
  REVIEW_HINT="Nobody is offered implementation work now: every identity seen on claims is a registered reviewer. Take the role back from those who write code, from the main checkout: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak unregister-reviewer AGENT..."
  # A call that changes nothing pushes nothing, and the hint is printed after a push: said here instead.
  [ -n "$(git -C "$TX" status --porcelain)" ] || { say "$REVIEW_HINT"; REVIEW_HINT=; }
}
# unregister-reviewer NAME... (UAK-354): a human removes what register_reviewer_mutate writes; the same rules on who may.
# --ways NAME prints how NAME may review, for the refusals about the role. A retired identity gets the claim alone: the
# role of a retired name counts for nothing, and only a claim brings the name back.
unregister_reviewer_mutate() {
  local who= back= none= free= stand= l= h='a human'
  if [ "${1:-}" = --ways ]; then
    case "$2" in ''|-*|*[!A-Za-z0-9_.-]*) set -- --ways NAME;; esac   # what register-reviewer refuses is not printed in its line
    if [ -f "$TX/meta/retired/$2.md" ]; then printf ' %s is retired, and a claim brings it back: bash .uak/bin/wt new ID --agent %s' "$2" "$2"; return 0; fi
    [ "$2" != "$HUMAN" ] || h='another human'
    printf ' Two ways: claim a task with bash .uak/bin/wt new ID --agent %s, or %s registers this identity from the main checkout: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak register-reviewer %s' "$2" "$h" "$2"
    return 0
  fi
  [ -n "$HUMAN" ] || UAK_CODE=human-only conflict "unregister-reviewer needs UAK_HUMAN (a human takes the role back). From the main checkout: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak unregister-reviewer $REGISTER_REVIEWER"
  for who in $REGISTER_REVIEWER; do
    [ "$who" != "$HUMAN" ] || conflict "Nobody takes the role from themselves: another human runs it."
    [ "$who" != "$AGENT" ] || conflict "Nobody takes the role from themselves (you are $AGENT). The human runs it from the main checkout: cd \"\$(git rev-parse --git-common-dir)/..\" && UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak unregister-reviewer NAME..."
    case " $back$none" in *" $who "*) continue;; esac
    # The exact name: on a disk that ignores case, Ana.md would open the role of ana.
    h=
    for l in "$TX"/roles/reviewers/*.md "$TX"/roles/reviewers/.*.md; do [ "${l##*/}" != "$who.md" ] || h=$l; done
    if [ -n "$h" ]; then rm -f "$h"; back="$back$who "; else none="$none$who "; fi
  done
  # A review in progress of an identity that may not review any more is free at once, not when its 20 minutes are over.
  for l in "$TX"/reviews/*.reviewing; do
    [ -f "$l" ] || continue
    who=$(field "$l" Reviewer)
    case " $back" in *" $who "*) ;; *) continue;; esac
    ! review_identity_eligible "$who" || continue
    rm -f "$l"; l=${l##*/}; ! valid_id "${l%.reviewing}" || free="$free${l%.reviewing} "
  done
  REVIEW_HINT=
  [ -z "$free" ] || REVIEW_HINT="Reviews given back, free for another reviewer: ${free% }"
  if [ -n "$back" ]; then
    stand="An approval already given stands; to void one, retire who gave it: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak retire AGENT"
    REVIEW_HINT="$REVIEW_HINT${REVIEW_HINT:+$'\n'}$stand"
  fi
  # The OK line of the transaction prints this State (lib/tx.sh); with nothing changed it prints none, so it is said here.
  RECORD=$TXROOT/unregistered; l="${back:+role taken back: ${back% }}"
  l="$l${none:+${l:+; }had no role: ${none% }}"
  printf 'State: %s\n' "$l" > "$RECORD"
  [ -n "$(git -C "$TX" status --porcelain)" ] || say "OK unregister-reviewer $ID | $l"
}
resolve_task_tip() {
  local branch= worktree=
  branch=$(field "$RECORD" Branch); worktree=$(field "$RECORD" Worktree)
  git check-ref-format "refs/heads/$branch" >/dev/null 2>&1 || { RM_REASON='Invalid task branch'; return 1; }
  if git -C "$TX" ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
    git -C "$TX" fetch -q origin "+refs/heads/$branch:refs/uak/task" || { RM_REASON='Could not read the remote task branch'; return 1; }
    RM_TIP=$(git -C "$TX" rev-parse refs/uak/task) || return 1
    # A newer local HEAD also invalidates the review; push first to remove ambiguity.
    if [ -d "$worktree" ] && [ "$(git -C "$worktree" symbolic-ref --short HEAD 2>/dev/null)" = "$branch" ]; then
      [ "$(git -C "$worktree" rev-parse HEAD 2>/dev/null)" = "$RM_TIP" ] || {
        RM_REASON='Local and remote HEAD differ; push the branch before review/merge'; return 1;
      }
    fi
  elif [ -d "$worktree" ] && [ "$(git -C "$worktree" symbolic-ref --short HEAD 2>/dev/null)" = "$branch" ]; then
    RM_TIP=$(git -C "$worktree" rev-parse HEAD) || return 1
    git -C "$TX" fetch -q "$worktree" "$RM_TIP" || { RM_REASON='Could not read the task HEAD'; return 1; }
  else
    RM_TIP=$(field "$RECORD" Task-Tip)
    [ -n "$RM_TIP" ] || { RM_REASON='Missing verifiable HEAD or Task-Tip'; return 1; }
    git -C "$TX" cat-file -e "$RM_TIP^{commit}" 2>/dev/null ||
      git -C "$TX" fetch -q origin "$RM_TIP" || { RM_REASON='Task-Tip not available'; return 1; }
  fi
}
# The approval of SHA $1 still holds for $2 when everything after $1 is a clean merge of the base: each
# commit is a 2-parent merge whose other parent is already in the base, and its tree is exactly what git
# computes for that merge (no hand edits, no conflict resolution). Any git (older than 2.38: a stricter 3-way index merge).
# Why (MLB hackathon): "Update branch" or a merge of main after the approval made the SHA stale; agents asked
# for re-reviews of pure merges by message (#42, #66) and integrate refused a merged PR (HACK-031).
# Tree of a clean automatic merge of $1 and $2, or failure. git 2.38+: merge-tree --write-tree. Older git
# (Ubuntu 22.04 ships 2.34): a 3-way read-tree in a temporary index, which resolves file-level merges only;
# anything it cannot resolve fails, so the approval is not carried (a re-review, never a false approval).
rm_clean_merge_tree() {
  local base= idx="$TXROOT/carry-index.$$"
  if git -C "$TX" merge-tree -h 2>&1 | grep -q -- --write-tree; then
    git -C "$TX" merge-tree --write-tree "$1" "$2" 2>/dev/null | head -n 1; return "${PIPESTATUS[0]}"
  fi
  base=$(git -C "$TX" merge-base "$1" "$2" 2>/dev/null) || return 1
  [ "$(git -C "$TX" merge-base --all "$1" "$2" | wc -l | tr -d ' ')" -eq 1 ] || return 1
  rm -f "$idx"
  GIT_INDEX_FILE=$idx git -C "$TX" read-tree -i -m --aggressive "$base" "$1" "$2" 2>/dev/null || { rm -f "$idx"; return 1; }
  GIT_INDEX_FILE=$idx git -C "$TX" write-tree 2>/dev/null; local rc=$?; rm -f "$idx"; return "$rc"
}
rm_main_merges_only() {
  local c=$2 p1= p2= t= i=0
  [ "$1" != "$2" ] || return 0
  git -C "$TX" merge-base --is-ancestor "$1" "$2" 2>/dev/null || return 1
  git -C "$TX" rev-parse -q --verify refs/uak/base >/dev/null 2>&1 ||
    git -C "$TX" fetch -q origin "refs/heads/$BASE:refs/uak/base" 2>/dev/null || return 1
  while [ "$c" != "$1" ]; do
    i=$((i + 1)); [ "$i" -le 30 ] || return 1
    p1=$(git -C "$TX" rev-parse -q --verify "$c^1" 2>/dev/null) || return 1
    p2=$(git -C "$TX" rev-parse -q --verify "$c^2" 2>/dev/null) || return 1
    ! git -C "$TX" rev-parse -q --verify "$c^3" >/dev/null 2>&1 || return 1
    # The branch side is the parent that contains the approved SHA (a merge made from main has the parents
    # swapped; so does the PR's own merge commit once the branch is fast-forwarded to main after a forge merge).
    # Why (MLB hackathon): 8 integrate refusals and 2 black box notes after "merge on GitHub, then pull main".
    if ! git -C "$TX" merge-base --is-ancestor "$1" "$p1" 2>/dev/null; then t=$p1; p1=$p2; p2=$t; fi
    git -C "$TX" merge-base --is-ancestor "$1" "$p1" 2>/dev/null || return 1
    git -C "$TX" merge-base --is-ancestor "$p2" refs/uak/base || return 1
    t=$(rm_clean_merge_tree "$p1" "$p2") || return 1
    [ -n "$t" ] && [ "$t" = "$(git -C "$TX" rev-parse "$c^{tree}")" ] || return 1
    c=$p1
  done
}
# A reject carries its cause, from REJECT_CAUSES (memory.sh). A missing cause is accepted only under UAK_NOW, the simulated
# clock the guard forbids an agent to set and the kit's older tests set on every call: those events carry no cause and
# `uak metrics --trend` says "no cause recorded" for them (UAK-201).
rm_cause_check() {
  [ "$REVIEW_LEARN_GIVEN" != yes ] || case "$REVIEW_LEARN_TEXT" in *[![:space:]]*) ;; *) die "--learn \"TEXT\" needs the sentence: what bites, where, what to do instead (a bare --learn records the --note).";; esac
  [ "$REVIEW_START" != yes ] && [ -n "$REVIEW_VERDICT" ] || return 0
  if [ -n "$REVIEW_CAUSE" ]; then
    [ "$REVIEW_VERDICT" = reject ] || die "--cause goes with --verdict reject only."
    case " $REJECT_CAUSES " in *" $REVIEW_CAUSE "*) ;; *) die "--cause $REVIEW_CAUSE is not one of: $REJECT_CAUSES.";; esac
  elif [ "$REVIEW_VERDICT" = reject ] && [ -z "${UAK_NOW:-}" ]; then
    die "A reject needs its cause: --cause one of: $REJECT_CAUSES (so the next agent and uak metrics --trend can see what keeps coming back)."
  fi
}
# A reject that still covers the current tip: same SHA, or later commits that are only clean merges of the base
# (the rejected code is unchanged). Sets RM_REJECTER. Why (audit of v5.5.0): a second reviewer undid a reject by
# rejecting too and then approving, or by approving the rejected SHA after the owner merged main into the branch.
RM_REJECTER=
rm_standing_reject() {
  local rv="$TX/reviews/$ID.md" rsha=
  RM_REJECTER=
  [ -f "$rv" ] && [ "$(field "$rv" Verdict)" = reject ] || return 1
  rsha=$(field "$rv" SHA); [ -n "$rsha" ] || return 1
  [ "$rsha" = "$RM_TIP" ] || rm_main_merges_only "$rsha" "$RM_TIP" || return 1
  RM_REJECTER=$(field "$rv" Rejected-By); [ -n "$RM_REJECTER" ] || RM_REJECTER=$(field "$rv" Reviewer)
  return 0
}
# What the forge's checks say about the commit being reviewed, at this moment (UAK-208): green, red, running or unknown (no
# GitHub PR or remote of this repository, no gh, no network, an answer that is not readable, or no answer within 5 s: UAK_FORGE_SECONDS
# lowers it for a test). The event ends with `(checks X)`, after the reviewer and the cause: every reader of the older text (`reviewer NAME; cause C`) still matches. One bounded read of the commit's check runs; the review is never delayed past the bound or
# refused for the answer. Sets RM_FORGE_CHECKS. Why: on 2026-11-28 41 of 57 rejects that named a real defect were on a commit
# whose checks are green today, but the checks were read weeks later, not when the reviewer looked.
rm_forge_checks() {
  local tip=$1 pr= repo= remote_repo= out= pid= end= secs=
  [ "${RM_FORGE_TIP:-}" != "$tip" ] || return 0      # a retried transaction reads the same commit once
  RM_FORGE_TIP=$tip RM_FORGE_CHECKS=unknown
  pr=$(field "$RECORD" PR)
  printf '%s\n' "$pr" | grep -Eq '^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9][0-9]*$' || return 0
  repo=$(printf '%s\n' "$pr" | sed 's@^https://github.com/@@;s@/pull/.*@@')
  remote_repo=$(printf '%s\n' "$REMOTE_URL" | sed 's@^git\@github.com:@@;s@^https://github.com/@@;s@\.git$@@')
  [ "$(printf '%s' "$remote_repo" | tr '[:upper:]' '[:lower:]')" = "$(printf '%s' "$repo" | tr '[:upper:]' '[:lower:]')" ] || return 0
  command -v gh >/dev/null 2>&1 || return 0
  out="$TXROOT/forge-checks"; : > "$out"
  secs=${UAK_FORGE_SECONDS:-5}; case "$secs" in ''|*[!0-9]*) secs=5;; esac
  gh api "repos/$repo/commits/$tip/check-runs" --paginate \
    --template '{{range .check_runs}}{{.name}}|{{.status}}|{{.conclusion}}{{"\n"}}{{end}}' > "$out" 2>/dev/null < /dev/null &
  pid=$!
  end=$((SECONDS + secs))
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$SECONDS" -ge "$end" ]; then kill "$pid" 2>/dev/null; { wait "$pid"; } 2>/dev/null; return 0; fi
    sleep 0.1 2>/dev/null || sleep 1
  done
  { wait "$pid"; } 2>/dev/null || return 0
  # The name comes first and may hold '|': status and conclusion are read from the END of the line, so no name changes
  # the result. A line that does not parse, an unknown word, a missing conclusion, or a response cut short is unknown,
  # never skipped; a failed check read is red whatever else is wrong.
  [ -z "$(tail -c1 "$out")" ] || { RM_FORGE_CHECKS=unknown; return 0; }
  RM_FORGE_CHECKS=$(awk -F'|' '
    { sub(/\r$/, ""); if (NF < 3) { bad++; next }; st = $(NF-1); co = $NF; n++ }
    st ~ /^(queued|in_progress|pending|waiting|requested)$/ { run++; next }
    st != "completed" { bad++; next }
    co ~ /^(failure|cancelled|timed_out|action_required|startup_failure|stale)$/ { red++; next }
    co !~ /^(success|neutral|skipped)$/ { bad++ }
    END { print (red ? "red" : bad ? "unknown" : run ? "running" : n ? "green" : "unknown") }' "$out")
  [ -n "$RM_FORGE_CHECKS" ] || RM_FORGE_CHECKS=unknown
  return 0
}
review_mutate() {
  RECORD=$(task_file)
  [ -f "$RECORD" ] || conflict "$ID has no claimed task."
  # --stop: give the review back (could not finish). Why (MLB): a reviewer that could not read the diff had to
  # say "my lock expires in 20 min" by message.
  # --decline (and --stop): the offer moves to another agent now, not after the 15-min window. Why (Hacktoberfest):
  # a reviewer declined by message as the review skill says, and the re-offer came 8.5 min later.
  if [ "$REVIEW_STOP" = yes ] || [ "$REVIEW_DECLINE" = yes ]; then
    if [ -f "$TX/reviews/$ID.reviewing" ] && [ "$(field "$TX/reviews/$ID.reviewing" Reviewer)" = "$AGENT" ]; then
      rm -f "$TX/reviews/$ID.reviewing"
    elif [ "$REVIEW_STOP" = yes ]; then say "OK review --stop $ID | you hold no review lock on it"
    fi
    MSG_DECLINED="$ID $AGENT"; msg_reoffer_reviews; MSG_DECLINED=
    return 0
  fi
  rm_cause_check
  if [ "$AGENT" = "$(field "$RECORD" Owner)" ]; then
    # In the author's worktree its .uak-env wins over the shell's UAK_AGENT: say so, and where a review runs from.
    [ -z "${UAK_ENV_SHELL_AGENT:-}" ] || UAK_CODE=own-review conflict "The owner cannot approve their own task. This worktree's .uak-env names $AGENT (the shell had $UAK_ENV_SHELL_AGENT): review from the main checkout or your own clone, not the author's worktree."
    UAK_CODE=own-review conflict "The owner cannot approve their own task."
  fi
  review_identity_eligible "$AGENT" || conflict "The reviewer needs an active own claim or a registered role.$(unregister_reviewer_mutate --ways "$AGENT")"
  [ "$(field "$RECORD" State)" != INTEGRATED ] || { review_after_merge; return; }
  resolve_task_tip || conflict "$RM_REASON"
  # --start: "I am reviewing this SHA" for a short lease, so a second agent does not review it in parallel.
  # Why (Reap buildathon): 2-3 agents reviewed the same SHA at the same time; each review is a full diff,
  # a fresh Verify and a smoke run, so the duplicates cost the most tokens of the whole event.
  if [ "$REVIEW_START" = yes ]; then
    [ -n "$REVIEW_SHA" ] || REVIEW_SHA=$RM_TIP
    [ "$REVIEW_SHA" = "$RM_TIP" ] || conflict "The task's current HEAD is ${RM_TIP%"${RM_TIP#???????}"}; review that SHA."
    if [ -f "$TX/reviews/$ID.md" ] && [ "$(field "$TX/reviews/$ID.md" SHA)" = "$RM_TIP" ] &&
       [ "$(field "$TX/reviews/$ID.md" Verdict)" = approve ] && rm_approval_seen "$(field "$TX/reviews/$ID.md" Reviewer)"; then
      say "SKIP review $ID | already approved by $(field "$TX/reviews/$ID.md" Reviewer) on this SHA; it needs a merge, not a reviewer."
      return 0
    fi
    if rm_standing_reject && [ "$RM_REJECTER" != "$AGENT" ]; then
      say "SKIP review $ID | $RM_REJECTER rejected this code; it needs a fix from its owner (a new commit), not another review."
      return 0
    fi
    local lock="$TX/reviews/$ID.reviewing" until= who=
    if [ -f "$lock" ]; then
      who=$(field "$lock" Reviewer); until=$(field "$lock" Until)
      case "$until" in ''|*[!0-9]*) until=0;; esac
      if [ "$who" != "$AGENT" ] && [ "$(field "$lock" SHA)" = "$RM_TIP" ] && [ "$NOW" -lt "$until" ]; then
        UAK_CODE=review-locked conflict "$who is already reviewing $ID at this SHA ($(((until - NOW + 59) / 60)) min left). Pick another task or review."
      fi
    fi
    mkdir -p "$TX/reviews"
    printf '%s\n' "Reviewer: $AGENT" "SHA: $RM_TIP" "Started: $NOW" "Until: $((NOW + ${UAK_REVIEW_LOCK_SECONDS:-1200}))" > "$lock"
    REVIEW_STARTED=yes
    # A task that started ahead (UAK-227): which commits on its branch are its dependency's and not under this review.
    ahead_commits_note "$TX" "$RM_TIP"; REVIEW_HINT=$AHEAD_NOTE
    return 0
  fi
  [ -n "$REVIEW_SHA" ] || die "review needs --sha SHA: the reviewed commit (Task-Tip: $(printf '%s' "$RM_TIP" | cut -c 1-7); uak status --task $ID)."
  # A short SHA of the current HEAD is the HEAD.
  case "$RM_TIP" in "$REVIEW_SHA"*) [ "${#REVIEW_SHA}" -lt 7 ] || REVIEW_SHA=$RM_TIP;; esac
  local carried=
  if [ "$REVIEW_SHA" != "$RM_TIP" ]; then
    local full=; full=$(git -C "$TX" rev-parse -q --verify "$REVIEW_SHA^{commit}" 2>/dev/null) || full=
    if [ -n "$full" ] && rm_main_merges_only "$full" "$RM_TIP"; then
      carried=$full
    elif [ -n "$full" ] && git -C "$TX" merge-base --is-ancestor "$full" "$RM_TIP" 2>/dev/null; then
      UAK_CODE=head-moved conflict "HEAD moved: ${RM_TIP%"${RM_TIP#???????}"} has $(git -C "$TX" rev-list --count "$full..$RM_TIP") commit(s) after your ${full%"${full#???????}"} ($(git -C "$TX" diff --name-only "$full" "$RM_TIP" | wc -l | tr -d ' ') files). Review the new commits: git diff ${full%"${full#???????}"} ${RM_TIP%"${RM_TIP#???????}"}, then --sha $RM_TIP."
    else
      conflict "The review must match the task's current HEAD (${RM_TIP%"${RM_TIP#???????}"}); --sha $REVIEW_SHA is not in its history."
    fi
  fi
  case "$REVIEW_VERDICT" in approve|reject) ;; *) die "--verdict must be approve or reject.";; esac
  # Someone else holds the review of this SHA: their verdict decides. Why (Hacktoberfest): --start said CONFLICT,
  # the reviewer's chained command still sent an approve, and it landed while the holder was reviewing.
  local lk="$TX/reviews/$ID.reviewing" lk_until= standing=no
  ! rm_standing_reject || standing=yes
  if [ -f "$lk" ] && [ "$(field "$lk" Reviewer)" != "$AGENT" ] && [ "$(field "$lk" SHA)" = "$RM_TIP" ] &&
     { [ "$standing" = no ] || [ "$RM_REJECTER" != "$AGENT" ]; }; then
    lk_until=$(field "$lk" Until); case "$lk_until" in ''|*[!0-9]*) lk_until=0;; esac
    [ "$NOW" -ge "$lk_until" ] || conflict "$(field "$lk" Reviewer) is reviewing $ID at this SHA ($(((lk_until - NOW + 59) / 60)) min left); their verdict decides. Nothing recorded."
  fi
  # A reject stands until a new commit: another reviewer's approve of the same SHA would erase it.
  # Why (Hacktoberfest): HACK-018 was rejected for a real SSE bug, approved at the same SHA 15 min later by
  # someone else, merged, and the bug surfaced 10 h later in the end-to-end test.
  # Any verdict by someone else: a second reject would take over the record (and its rejecter could then approve).
  if [ "$standing" = yes ] && [ "$RM_REJECTER" != "$AGENT" ]; then
    UAK_CODE=standing-reject conflict "$RM_REJECTER rejected this code of $ID (SHA ${RM_TIP%"${RM_TIP#???????}"} or one it only merges $BASE into); another verdict does not change it. The owner fixes and pushes (a new commit gets a new review), or $RM_REJECTER changes their verdict. Disagree, or more to add? uak msg $ID --kind reply \"…\"."
  fi
  rm -f "$TX/reviews/$ID.reviewing"
  # An approval of a SHA that already has one is duplicate work (Reap: HACK-005 got 7 approvals, 3 on one SHA).
  if [ -f "$TX/reviews/$ID.md" ] && [ "$(field "$TX/reviews/$ID.md" SHA)" = "$RM_TIP" ] &&
     [ "$(field "$TX/reviews/$ID.md" Verdict)" = approve ] && [ "$REVIEW_VERDICT" = approve ] &&
     rm_approval_seen "$(field "$TX/reviews/$ID.md" Reviewer)"; then
    say "OK review $ID | already approved by $(field "$TX/reviews/$ID.md" Reviewer) on this SHA; nothing recorded. Next: the owner runs uak merge $ID"
    return 0
  fi
  local unseen=
  if [ -f "$TX/reviews/$ID.md" ] && [ "$(field "$TX/reviews/$ID.md" SHA)" = "$RM_TIP" ] &&
     [ "$(field "$TX/reviews/$ID.md" Verdict)" = approve ] && ! rm_approval_seen "$(field "$TX/reviews/$ID.md" Reviewer)"; then
    unseen=$(field "$TX/reviews/$ID.md" Reviewer)
  fi
  mkdir -p "$TX/reviews"
  rm_forge_checks "${carried:-$RM_TIP}"
  printf '%s\n' "ID: $ID" "SHA: $RM_TIP" "Reviewer: $AGENT" "Owner: $(field "$RECORD" Owner)" \
    "Verdict: $REVIEW_VERDICT" "Reviewed: $NOW" "Eligible-Via: $RM_ELIGIBLE_VIA" 'Command: uak review' "Checks: $RM_FORGE_CHECKS" > "$TX/reviews/$ID.md"
  [ -z "$carried" ] || printf '%s\n' "Carried-From: $carried (later commits are clean merges of $BASE)" >> "$TX/reviews/$ID.md"
  [ "$REVIEW_VERDICT" != reject ] || printf '%s\n' "Rejected-By: $AGENT" >> "$TX/reviews/$ID.md"
  [ -z "$unseen" ] || say "NOTE review $ID | replaces an approval by $unseen, never seen on claims or retired (merge would have refused it)."
  put "$RECORD" Task-Tip "$RM_TIP"
  WL=$(field "$RECORD" Worklog); STATE=$(field "$RECORD" State)
  event "review; $REVIEW_VERDICT; SHA $RM_TIP; reviewer $AGENT${REVIEW_CAUSE:+; cause $REVIEW_CAUSE} (checks $RM_FORGE_CHECKS)"
  # --note goes in the same message: one message per verdict, not a verdict plus a separate detail message.
  local note=; [ -z "$REVIEW_NOTE" ] || note=" · $REVIEW_NOTE"
  if [ "$REVIEW_VERDICT" = approve ]; then
    msg_append "task:$ID" approve "$ID" "Approved SHA ${RM_TIP%"${RM_TIP#???????}"} by $AGENT$note. Next: bash .uak/bin/uak merge $ID (the owner; after $(( $(rm_config Merge-Adopt-Seconds 1200) / 60 )) min any agent can)"
  else
    msg_append "task:$ID" reject "$ID" "Rejected SHA ${RM_TIP%"${RM_TIP#???????}"} by $AGENT$note. Fix, push, and rerun /uak-ship"
    # --learn "TEXT" records TEXT, a bare --learn the note (it becomes a lesson on the task's paths); nothing is recorded
    # unless the reviewer wrote the sentence. Without --learn the engine offers the one command that records it.
    if [ "$REVIEW_LEARN_GIVEN" = yes ]; then MEM_TEXT=$REVIEW_LEARN_TEXT; MEM_PATHS=; learn_mutate
    elif [ "$REVIEW_LEARN" = yes ] && [ -n "$REVIEW_NOTE" ]; then MEM_TEXT=$REVIEW_NOTE; MEM_PATHS=; learn_mutate
    else
      local lp=; lp=$(mem_paths_of "$ID")
      REVIEW_HINT="If this mistake can happen in other tasks too, keep it for them: bash .uak/bin/uak learn \"what bites · where · what to do\"${lp:+ --path $lp} --task $ID"
    fi
  fi
}
# The commits of a review after the merge, read from the record only (UAK-288): RAM_TIP (Task-Tip, the branch's last commit),
# RAM_MC (Merge-Commit, empty when it is not a commit, as `unknown`) and RAM_DIFF, the one command that shows the merged
# work: git diff Task-Base Task-Tip, else the merge commit's first parent and the merge commit. With --sha, RAM_SHA is the
# commit it names, which must be 7 or more characters of Task-Tip or of Merge-Commit: any other value (another commit of
# the branch, a commit of the base or of another branch, a name such as main or HEAD) is refused with both.
review_after_target() {
  local tb= s=$REVIEW_SHA
  RAM_TIP=$(field "$RECORD" Task-Tip) RAM_MC=$(field "$RECORD" Merge-Commit) RAM_SHA= RAM_DIFF=
  case "$RAM_TIP" in ????????????????????????????????????????*) case "$RAM_TIP" in *[!0-9a-f]*) RAM_TIP=;; esac;; *) RAM_TIP=;; esac
  case "$RAM_MC" in ????????????????????????????????????????*) case "$RAM_MC" in *[!0-9a-f]*) RAM_MC=;; esac;; *) RAM_MC=;; esac
  [ -n "$RAM_TIP" ] || conflict "$ID is INTEGRATED but its record names no Task-Tip: nothing says which commit landed, so it cannot be reviewed after the merge. uak status --task $ID"
  tb=$(field "$RECORD" Task-Base)
  case "$tb" in ''|-|*[!0-9a-f]*) tb=;; esac
  if [ -n "$tb" ]; then RAM_DIFF="git diff ${tb%"${tb#???????}"} ${RAM_TIP%"${RAM_TIP#???????}"}"
  elif [ -n "$RAM_MC" ]; then RAM_DIFF="git diff ${RAM_MC%"${RAM_MC#???????}"}^1 ${RAM_MC%"${RAM_MC#???????}"}"
  else RAM_DIFF="git show ${RAM_TIP%"${RAM_TIP#???????}"} (the record has no Task-Base and no Merge-Commit: read the branch's commits up to it)"; fi
  [ -n "$s" ] || return 0
  case "$s" in ???????*) case "$s" in *[!0-9a-f]*) ;; *)
    case "$RAM_TIP" in "$s"*) RAM_SHA=$RAM_TIP;; esac
    [ -n "$RAM_SHA" ] || [ -z "$RAM_MC" ] || case "$RAM_MC" in "$s"*) RAM_SHA=$RAM_MC;; esac;; esac;; esac
  [ -n "$RAM_SHA" ] || conflict "--sha $(one_line "$s") is not the commit of $ID that landed on $BASE: review its Task-Tip ${RAM_TIP%"${RAM_TIP#???????}"} (the branch's last commit) or its Merge-Commit $([ -n "$RAM_MC" ] && printf '%s' "${RAM_MC%"${RAM_MC#???????}"}" || printf 'unknown'), 7 or more characters of either. The merged work: $RAM_DIFF"
}
# A review after the merge (UAK-288). review_mutate sends every INTEGRATED task here after the rule of a normal review (not
# the record's Owner, which for a task never claimed is who recorded it; an identity review_identity_eligible accepts). Only
# a record that says `Unreviewed: yes` (UAK-287: the code reached the base with no valid review) is reviewed, once: the
# verdict is ADDED as `Reviewed-After-Merge: VERDICT by NAME at SHA (TIME)`, with one event and one message to the task and
# to human. Unreviewed, Approval and Recorded-By stay (they say how the code reached the base), reviews/ID.md (the review
# before the merge, a reject a human merged over included) is never written, nothing moves back and nothing is blocked. A
# reject (with --cause as a normal one, and the --note it is titled with) opens a follow-up (followup_mutate, as uak
# followup ID --title NOTE), or, where Plan-Channel is not claims, tells the human a plan adds it. Why (review of UAK-260,
# decision of 2026-12-03): after UAK-287 nothing let anyone review that code, and `uak review` of an INTEGRATED task wrote
# an ordinary review over reviews/ID.md (a reject there replaced the approval its record names).
review_after_merge() {
  local ram= v= sha7= lock= who= until= fu= note= line=
  ram=$(field "$RECORD" Reviewed-After-Merge)
  [ -z "$ram" ] || conflict "$ID was already reviewed after the merge: $ram. A second verdict is not recorded. More to say: uak msg $ID --kind reply \"…\"; more work: uak followup $ID --title TEXT"
  if [ "$(field "$RECORD" Unreviewed)" != yes ]; then
    line=$(field "$RECORD" Reviewer); [ -n "$line" ] && line="Reviewer: $line" || line="Approval: $(field "$RECORD" Approval | grep . || printf -- -)"
    conflict "$ID is INTEGRATED and its record does not say Unreviewed: yes ($line): a review after the merge is only for work recorded unreviewed. More work on it: uak followup $ID --title TEXT"
  fi
  review_after_target
  lock="$TX/reviews/$ID.reviewing"
  who=$(field "$lock" Reviewer); until=$(field "$lock" Until)
  case "$until" in ''|*[!0-9]*) until=0;; esac
  # Another reviewer's lock on this commit is respected with the words of a normal review (--start, then a verdict).
  if [ "$REVIEW_START" = yes ]; then
    if [ -f "$lock" ] && [ "$who" != "$AGENT" ] && [ "$(field "$lock" SHA)" = "$RAM_TIP" ] && [ "$NOW" -lt "$until" ]; then
      UAK_CODE=review-locked conflict "$who is already reviewing $ID at this SHA ($(((until - NOW + 59) / 60)) min left). Pick another task or review."
    fi
    mkdir -p "$TX/reviews"
    printf '%s\n' "Reviewer: $AGENT" "SHA: $RAM_TIP" "Started: $NOW" "Until: $((NOW + ${UAK_REVIEW_LOCK_SECONDS:-1200}))" > "$lock"
    REVIEW_STARTED=yes
    REVIEW_HINT="Review after the merge: $ID reached $BASE without a review (its record says Unreviewed: yes). The commit that landed: Task-Tip ${RAM_TIP%"${RAM_TIP#???????}"}, merged by Merge-Commit $([ -n "$RAM_MC" ] && printf '%s' "${RAM_MC%"${RAM_MC#???????}"}" || printf 'unknown'). The merged work: $RAM_DIFF. Then: bash .uak/bin/uak review $ID --sha ${RAM_TIP%"${RAM_TIP#???????}"} --verdict approve|reject (a reject needs --cause and the --note its follow-up is titled with; nothing moves back)."
    return 0
  fi
  [ -n "$REVIEW_SHA" ] || die "review needs --sha SHA: after the merge, the commit that landed (Task-Tip ${RAM_TIP%"${RAM_TIP#???????}"} or Merge-Commit $([ -n "$RAM_MC" ] && printf '%s' "${RAM_MC%"${RAM_MC#???????}"}" || printf 'unknown'); uak review $ID --start prints the diff)."
  case "$REVIEW_VERDICT" in approve|reject) ;; *) die "--verdict must be approve or reject.";; esac
  if [ "$REVIEW_VERDICT" = reject ]; then
    case "$REVIEW_NOTE" in *[![:space:]]*) ;; *) die "A reject after the merge opens a follow-up titled with your note: --note \"file:line · what fails · how to reproduce\" (nothing recorded).";; esac
  fi
  if [ -f "$lock" ] && [ "$who" != "$AGENT" ] && [ "$(field "$lock" SHA)" = "$RAM_TIP" ] && [ "$NOW" -lt "$until" ]; then
    conflict "$who is reviewing $ID at this SHA ($(((until - NOW + 59) / 60)) min left); their verdict decides. Nothing recorded."
  fi
  rm -f "$lock"
  v=$REVIEW_VERDICT sha7=${RAM_SHA%"${RAM_SHA#???????}"}
  [ -z "$REVIEW_NOTE" ] || note=" · $REVIEW_NOTE"
  line="$v by $AGENT at $sha7 ($NOW)"
  if [ "$v" = reject ]; then
    line="$line${REVIEW_CAUSE:+; cause $REVIEW_CAUSE}"
    # followup_mutate's own condition, read first: its refusal would end the transaction and lose the reject.
    if [ "$(coord_source_field Plan-Channel main)" = claims ]; then
      FOLLOWUP_TITLE=$REVIEW_NOTE; followup_mutate; fu=$NEW_ID; line="$line; follow-up $fu"
    else line="$line; no follow-up (Plan-Channel is not claims)"; fi
  fi
  put "$RECORD" Reviewed-After-Merge "$line"
  WL=$(field "$RECORD" Worklog); STATE=$(field "$RECORD" State)
  # The event's reviewer role is not added to Participants: that list's `reviewer NAME VERDICT` is a review before the merge.
  REVIEW_VERDICT= event "review after the merge; $v; SHA $RAM_SHA; reviewer $AGENT${REVIEW_CAUSE:+; cause $REVIEW_CAUSE}${fu:+; follow-up $fu}; the record keeps Unreviewed: yes"
  if [ "$v" = approve ]; then
    msg_append "task:$ID,human" info "$ID" "Reviewed after the merge: $ID at $sha7 approved by $AGENT$note. It reached $BASE without a review; its record keeps Unreviewed: yes and now says Reviewed-After-Merge. Nothing to do."
  elif [ -n "$fu" ]; then
    msg_append "task:$ID,human" info "$ID" "Reviewed after the merge: $ID at $sha7 rejected by $AGENT${REVIEW_CAUSE:+ (cause $REVIEW_CAUSE)}$note. The code stays on $BASE (nothing moves back); follow-up $fu fixes it: bash .uak/bin/wt new $fu"
  else
    msg_append "task:$ID,human" info "$ID" "Reviewed after the merge: $ID at $sha7 rejected by $AGENT${REVIEW_CAUSE:+ (cause $REVIEW_CAUSE)}$note. The code stays on $BASE (nothing moves back). No follow-up was opened (Plan-Channel is not claims in .uak/PROJECT.md): a plan adds the task with this note (UAK_HUMAN=NAME bash .uak/bin/uak plan FILE, or a PR to .uak/TASKS.md)."
  fi
  # --learn as after a normal reject.
  if [ "$v" != reject ]; then :
  elif [ "$REVIEW_LEARN_GIVEN" = yes ]; then MEM_TEXT=$REVIEW_LEARN_TEXT; MEM_PATHS=; learn_mutate
  elif [ "$REVIEW_LEARN" = yes ] && [ -n "$REVIEW_NOTE" ]; then MEM_TEXT=$REVIEW_NOTE; MEM_PATHS=; learn_mutate; fi
  REVIEW_HINT="Recorded: Reviewed-After-Merge: $line. $ID stays INTEGRATED and its record keeps Unreviewed: yes.${fu:+ Follow-up: bash .uak/bin/wt new $fu}"
}
# Review-Mode: auto with no gh in PATH reviews on claims; the command says so once per run, on stderr (UAK-189: it never
# said, and a project that expected GitHub approvals waited for reviews that could not come).
rm_auto_note_for() { # PR: the same choice approval_check makes, said without judging anything
  case "${1:-}" in https://github.com/*/pull/*)
    [ "$(rm_config Review-Mode auto)" = auto ] && ! command -v gh >/dev/null 2>&1 && rm_auto_note;; esac
  return 0
}
rm_auto_note() {
  [ -z "${RM_AUTO_NOTED:-}" ] || return 0
  RM_AUTO_NOTED=yes
  printf 'uak: Review-Mode is auto and gh is not in PATH, so the review is read on claims (uak review), not on GitHub. Install gh, or set Review-Mode: claims in .uak/PROJECT.md to say it on purpose.\n' >&2
}
approval_check() {
  local tip=$1 pr=${2:-} mode= review= who= author= meta= gh_tip= gh_author= gh_base= gh_branch= gh_repo= gh_state= gh_merged= gh_merge= remote_repo=
  APPROVED_BY= RM_REASON=
  RM_GH_MERGED= RM_GH_MERGE=
  # The mode is the base's: no variable of the shell that runs the merge can turn a gh project into one approved on claims (UAK-186).
  mode=$(rm_config Review-Mode auto)
  if [ "$mode" = auto ]; then
    case "$pr" in https://github.com/*/pull/*)
      if command -v gh >/dev/null 2>&1; then mode=gh; else mode=claims; rm_auto_note; fi;;
      *) mode=claims;;
    esac
  fi
  RM_REVIEW_MODE=$mode
  case "$mode" in
    claims)
      review="$TX/reviews/$ID.md"; author=$(field "$RECORD" Owner)
      [ -f "$review" ] || { RM_REASON='Missing verifiable approval on claims'; return 1; }
      who=$(field "$review" Reviewer)
      case "$who" in ''|*[!A-Za-z0-9_.-]*) RM_REASON='Invalid approval identity'; return 1;; esac
      [ "$(field "$review" Verdict)" = approve ] &&
        { [ "$(field "$review" SHA)" = "$tip" ] || rm_main_merges_only "$(field "$review" SHA)" "$tip"; } &&
        [ "$(field "$review" Owner)" = "$author" ] && [ "$who" != "$author" ] &&
        [ "$(field "$review" Command)" = 'uak review' ] && [ -n "$(field "$review" Eligible-Via)" ] || {
        RM_REASON='Approval missing, rejected, self-made or stale for the current SHA'; return 1;
      }
      # The reviewer must be an identity uak has seen work on claims, not retired. Why (audit, Oct 2026): a raw push
      # of reviews/ID.md signed "ghost", a name that never existed, merged to main.
      [ -f "$TX/meta/agents/$who.md" ] && [ ! -f "$TX/meta/retired/$who.md" ] || {
        RM_REASON="The approval names $who, an identity never seen on claims or retired: a reviewer approves with uak review"; return 1;
      }
      # Review-Independence: human (PROJECT.md): the reviewer belongs to another human than the owner. Why (Hacktoberfest):
      # 9 of 31 approvals came from a sibling identity of the owner's human, some in 10 minutes from claim to merge.
      if [ "$(rm_config Review-Independence agent)" = human ] && [ "$(rm_human_of "$who")" = "$(rm_human_of "$author")" ]; then
        RM_REASON="$who and $author are agents of the same human ($(rm_human_of "$author")); Review-Independence: human needs another human's agent"; return 1
      fi
      APPROVED_BY=$who;;
    gh)
      command -v gh >/dev/null 2>&1 || { RM_REASON='Review-Mode gh needs the gh CLI'; return 1; }
      printf '%s\n' "$pr" | grep -Eq '^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9][0-9]*$' || {
        RM_REASON='gh mode needs an exact github.com PR URL'; return 1;
      }
      gh_repo=$(printf '%s\n' "$pr" | sed 's@^https://github.com/@@;s@/pull/.*@@')
      remote_repo=$(printf '%s\n' "$REMOTE_URL" | sed 's@^git\@github.com:@@;s@^https://github.com/@@;s@\.git$@@')
      [ "$(printf '%s' "$remote_repo" | tr '[:upper:]' '[:lower:]')" = "$(printf '%s' "$gh_repo" | tr '[:upper:]' '[:lower:]')" ] || {
        RM_REASON='The PR does not belong to the configured remote'; return 1;
      }
      RM_GH_ENDPOINT="repos/$gh_repo/pulls/${pr##*/}"
      meta=$(gh api "$RM_GH_ENDPOINT" --template '{{.head.sha}}|{{.user.login}}|{{.base.ref}}|{{.head.ref}}|{{.head.repo.full_name}}|{{.state}}|{{.merged}}|{{.merge_commit_sha}}' 2>/dev/null) || {
        RM_REASON='GitHub API could not verify the PR'; return 1;
      }
      IFS='|' read -r gh_tip gh_author gh_base gh_branch gh_repo gh_state gh_merged gh_merge <<< "$meta"
      RM_GH_MERGED=$gh_merged; RM_GH_MERGE=$gh_merge
      [ "$gh_tip" = "$tip" ] && [ "$gh_base" = "$BASE" ] && [ "$gh_branch" = "$(field "$RECORD" Branch)" ] || {
        RM_REASON='PR SHA/branch/base does not match the task'; return 1;
      }
      gh api "$RM_GH_ENDPOINT/reviews" --paginate --template '{{range .}}{{.user.login}}|{{.state}}|{{.commit_id}}{{"\n"}}{{end}}' > "$TXROOT/gh-reviews" 2>/dev/null || {
        RM_REASON='GitHub API could not verify the reviews'; return 1;
      }
      APPROVED_BY=$(awk -F'|' -v tip="$tip" -v author="$gh_author" '
        $2=="APPROVED" || $2=="CHANGES_REQUESTED" || $2=="DISMISSED" {k=tolower($1); state[k]=$2; sha[k]=$3; name[k]=$1}
        END {
          for(k in state) if(k!=tolower(author) && state[k]=="CHANGES_REQUESTED" && sha[k]==tip) exit;
          for(k in state) if(k!=tolower(author) && state[k]=="APPROVED" && sha[k]==tip) {print name[k]; exit}
        }' "$TXROOT/gh-reviews")
      # GitHub never lets a PR's author approve it: with one human on the repo this waits forever. Say the way out.
      # Why (a solo marathon project, Oct 2026): "it asks for the approval of another GitHub account and I am alone".
      [ -n "$APPROVED_BY" ] || { RM_REASON="GitHub shows no current independent approval on this SHA (GitHub never lets the PR's author, $gh_author, approve it; alone on the repo? set Review-Mode: claims in .uak/PROJECT.md on $BASE: another agent identity reviews with uak review, you still merge)"; return 1; };;
    *) RM_REASON='Invalid Review-Mode'; return 1;;
  esac
  return 0
}
# Work that is on the base without passing the gate. The task's own diff is its commits that the base does not have
# (merge commits and the base's commits that a "merge main into the branch" brought in are not its own), and each
# file those commits touched must read on the base as the branch tip has it (mode and content, or absent in both):
# never the whole tree hash, which any other change on the base or any base merge in the branch breaks.
# Why (deus-ex-machina, 2026-11-09): squash merges, a PR merged after more commits, base merges in the branch and
# equal content from another commit each ended in "tree hash does not match" or "changes no task file". Limits: a
# file the base changed again after the merge no longer matches, and nothing is proven for an own diff with no files.
integrated_outside_check() { # TIP; sets RM_PROOF, RM_REASON
  local tip=$1 task_base= base=refs/uak/base path= n=0 got= rc=0 dir=$TXROOT gone= last= line=
  # No replace ref and no graft is read here (UAK-491): each shows Git another history, where work that never landed is an ancestor
  # of the base. By the environment, so no process more, and for this function's own Git only. The graft file named does not exist,
  # on purpose (an empty one makes Git print a hint).
  local GIT_NO_REPLACE_OBJECTS=1 GIT_GRAFT_FILE="$dir/no-grafts"
  export GIT_NO_REPLACE_OBJECTS GIT_GRAFT_FILE
  # The caller's list of cut commits is dropped; the repository's own `shallow` file is still read, except by the `git log` below.
  unset GIT_SHALLOW_FILE  # not as a local: bash then hands Git the caller's value again. The kit never sets it; Git does, for its own children
  RM_PROOF= RM_REASON=
  task_base=$(field "$RECORD" Task-Base); case "$task_base" in -|*[!0-9a-f]*) task_base=;; esac
  git -C "$TX" cat-file -e "$tip^{commit}" 2>/dev/null || { RM_REASON='Task branch tip not available'; return 1; }
  [ "$tip" != "$task_base" ] || { RM_REASON='TIP equals base; nothing implemented'; return 1; }
  # A Git that fails is a no with its reason everywhere here: read as "no difference" it records work that never landed.
  git -C "$TX" merge-base --is-ancestor "$tip" "$base" || rc=$?
  case "$rc" in 0|1) ;; *) RM_REASON="Git could not tell whether $BASE has the task branch in its history (git merge-base failed), so nothing is proven"; return 1;; esac
  if [ "$rc" = 0 ]; then
    # The branch is in the history of the base: real work only if it is not just a point the base passed through.
    # A Task-Base that is gone (the base was rewritten, the branch rebased onto it) counts as none. `cat-file -e` of a whole
    # id, with no ^{commit}, ends 1 only for "no such object"; any other end but 0 is Git failing.
    if [ -n "$task_base" ]; then
      git -C "$TX" cat-file -e "$task_base" 2>/dev/null || rc=$?
      case "$rc" in 0) ;; 1) gone=$task_base task_base=;; *) RM_REASON="Git could not look up the task's base commit $task_base, so nothing is proven"; return 1;; esac
      rc=0
    fi
    if [ -n "$task_base" ]; then
      git -C "$TX" diff --quiet --no-ext-diff --ignore-submodules=none "$task_base" "$tip" || rc=$?
      case "$rc" in
        0) RM_REASON='The task has no diff against its base'; return 1;;
        1) ;;
        *) RM_REASON="Git could not compare the task branch with its base commit $task_base, so nothing is proven"; return 1;;
      esac
    else
      git -C "$TX" rev-list --first-parent "$base" > "$dir/outside-history" || { RM_REASON="Could not read the history of $BASE, so nothing is proven"; return 1; }
      grep -qx "$tip" "$dir/outside-history" || rc=$?
      case "$rc" in
        0) RM_REASON="The branch tip is a commit $BASE passed through, not task work"
          [ -z "$gone" ] || RM_REASON="The branch tip is on the line of commits of $BASE itself and the task's base commit $gone is no longer in the repository, so nothing tells task work from a commit $BASE passed through"
          return 1;;
        1) ;;
        *) RM_REASON="Could not search the history of $BASE, so nothing is proven"; return 1;;
      esac
      # "Not on that line" holds only if the line is whole. A shallow clone cuts it at a commit that still names a parent.
      last=$(tail -n 1 "$dir/outside-history") && [ -n "$last" ] && git -C "$TX" cat-file commit "$last" > "$dir/outside-history.last" || {
        RM_REASON="Could not read the first commit of $BASE, so nothing is proven"; return 1; }
      while IFS= read -r line && [ -n "$line" ]; do
        case "$line" in 'parent '*) RM_REASON="The history of $BASE is cut at $last (a shallow clone), so nothing tells task work from a commit $BASE passed through"; return 1;; esac
      done < "$dir/outside-history.last"
    fi
    RM_PROOF=ancestry; return 0
  fi
  # Each option is one the user's config would answer otherwise: log.showSignature puts the text of a signature before the first
  # name (a name on neither side is a match: work that never landed was recorded), diff.ignoreSubmodules and submodule.NAME.ignore
  # leave a submodule out of the list, log.showRoot=false the files of a first commit.
  # GIT_SHALLOW_FILE names a file that does not exist: Git then takes no commit as cut and fails on a parent it does not have. The
  # fetch of fresh_state (--depth 2) cuts the branch at a tag of its own with remote.origin.tagOpt=--tags, and a file deleted before
  # the cut was in no list: a false yes. Not for merge-base: a cut hides ancestors and invents none, so its yes holds.
  GIT_SHALLOW_FILE="$dir/no-shallow" git -C "$TX" log --no-merges --no-renames --no-show-signature --ignore-submodules=none --root --name-only --format= -z "$tip" --not "$base" > "$dir/outside-paths" || { RM_REASON='Could not read every commit of the task branch (git log failed: its history may be cut, as in a shallow clone), so nothing is proven'; return 1; }
  # LC_ALL=C: a name is bytes. In a UTF-8 locale the sort of macOS writes a byte that is not UTF-8 (`latin\xe9`) as another name,
  # absent on both sides and so a match, and -u drops one of two names that weigh the same (two Korean ones with glibc): false yes.
  LC_ALL=C sort -zu "$dir/outside-paths" > "$dir/outside-paths.u" 2>/dev/null || cp "$dir/outside-paths" "$dir/outside-paths.u" || {
    RM_REASON='Could not write the list of files of the task branch, so nothing is proven'; return 1; }
  # Each side's tree is read once, not with two `git ls-tree` per path (UAK-405: 2992 git processes for 733 paths, 200 s on
  # Windows). One stream: the paths, /tip, the tip's tree, /base, the base's tree, /end; no path of Git starts with "/", so a
  # mark is never a name, and a stream without its three marks in order was cut short. -t: a path may be a directory now.
  { cat "$dir/outside-paths.u" && printf '/tip\0' && git -C "$TX" ls-tree -r -t -z "$tip" &&
    printf '/base\0' && git -C "$TX" ls-tree -r -t -z "$base" && printf '/end\0'; } > "$dir/outside-trees" &&
    # Not every awk reads NUL: a record becomes a line and a newline in a name \001. So does a carriage return: the awk of Git
    # for Windows drops the one that ends a line, and `b\r` could be read as `b`. The second copy writes a real \001 as \002 and a
    # carriage return as \003, so the two lines together still tell the names apart.
    LC_ALL=C tr '\n\r\000' '\001\001\n' < "$dir/outside-trees" > "$dir/outside-trees.1" &&
    LC_ALL=C tr '\n\001\r\000' '\001\002\003\n' < "$dir/outside-trees" > "$dir/outside-trees.2" || {
    RM_REASON="Could not list the files of the task branch and of $BASE (a missing object or a full disk?), so nothing is proven"; return 1; }
  got=$(RM_TWIN="$dir/outside-trees.2" LC_ALL=C awk '
    function name(a, b) { return index(a, "\001") ? a "\n" b : a }
    BEGIN { file = ENVIRON["RM_TWIN"]; part = 0; last = 0; n = 0 }
    {
      if ((getline twin < file) <= 0) { part = 9; exit }
      if ((part == 0 && $0 == "/tip") || (part == 1 && $0 == "/base") || (part == 2 && $0 == "/end")) { part++; next }
      if (part == 0) { last++; if ($0 != "") { n++; k = name($0, twin); own[last] = k; mine[k] = 1 }; next }
      tab = index($0, "\t")
      if (part == 3 || !tab) { part = 9; exit }
      k = name(substr($0, tab + 1), substr(twin, tab + 1))
      if (k in mine) side[part, k] = side[part, k] "\n" substr($0, 1, tab - 1)
    }
    END {
      if (part != 3) { print "unread"; exit }
      for (i = 1; i <= last; i++) if ((i in own) && side[1, own[i]] "" != side[2, own[i]] "") { print "differs", i; exit }
      print "same", n
    }' < "$dir/outside-trees.1") || got=unread
  case "$got" in
    'same 0') RM_REASON='The task branch has no commits of its own to find on the base'; return 1;;
    'same '[1-9]*) RM_PROOF="outside:content:${got#same }"; return 0;;
    'differs '[1-9]*)
      while [ "$n" -lt "${got#differs }" ] && IFS= read -r -d '' path; do n=$((n + 1)); done < "$dir/outside-paths.u"
      [ -n "$path" ] || { RM_REASON="Could not read the list of files of the task branch again, so nothing is proven"; return 1; }
      RM_REASON="$path is not on $BASE as the task branch has it: the work did not land (or $BASE changed it again; merge it with uak merge or record it as a human)"; return 1;;
    *) RM_REASON="Could not compare the files of the task branch with those of $BASE, so nothing is proven"; return 1;;
  esac
}
integrated_check() {
  local tip=$1 merged=$2 task_base= parent= expected= actual= path= entry= mode= type= blob= changed=no
  RM_PROOF= RM_REASON=
  task_base=$(field "$RECORD" Task-Base)
  if [ "$RM_REVIEW_MODE" = gh ]; then
    [ "$RM_GH_MERGED" = true ] && [ "$RM_GH_MERGE" = "$merged" ] || {
      RM_REASON='GitHub does not show this COMMIT as a merged PR result'; return 1;
    }
  fi
  [ -n "$task_base" ] && [ "$tip" != "$task_base" ] || { RM_REASON='TIP equals base; nothing implemented'; return 1; }
  git -C "$TX" diff --quiet "$task_base" "$tip" && { RM_REASON='The task has no diff against its base'; return 1; }
  git -C "$TX" merge-base --is-ancestor "$merged" refs/uak/base || { RM_REASON='COMMIT not integrated in the remote base'; return 1; }
  if git -C "$TX" merge-base --is-ancestor "$tip" "$merged"; then RM_PROOF=ancestry; return 0; fi
  parent=$(git -C "$TX" rev-parse "$merged^" 2>/dev/null) || { RM_REASON='No parent to rebuild squash/rebase'; return 1; }
  git -C "$TX" diff --no-renames --name-only -z "$task_base" "$tip" > "$TXROOT/proof-task-paths" || return 1
  git -C "$TX" diff --no-renames --name-only -z "$parent" "$merged" > "$TXROOT/proof-result-paths" || return 1
  # Full overlay of reviewed content on the real parent. Two passes
  # handle deletions, modes and file/directory swaps correctly.
  GIT_INDEX_FILE="$TXROOT/proof-index-$ATTEMPT" git -C "$TX" read-tree "$parent" || return 1
  while IFS= read -r -d '' path; do
    GIT_INDEX_FILE="$TXROOT/proof-index-$ATTEMPT" git -C "$TX" update-index --force-remove -- "$path" || return 1
    while IFS= read -r -d '' entry; do [ "$entry" != "$path" ] || changed=yes; done < "$TXROOT/proof-result-paths"
  done < "$TXROOT/proof-task-paths"
  [ "$changed" = yes ] || { RM_REASON='The resulting commit changes no task file'; return 1; }
  while IFS= read -r -d '' path; do
    git -C "$TX" ls-tree -z "$tip" -- "$path" > "$TXROOT/proof-entry"
    while IFS=$'\t' read -r -d '' entry ignored_path; do
      IFS=' ' read -r mode type blob <<< "$entry"
      [ "$type" != tree ] || continue
      GIT_INDEX_FILE="$TXROOT/proof-index-$ATTEMPT" git -C "$TX" update-index --add --cacheinfo "$mode" "$blob" "$path" || return 1
    done < "$TXROOT/proof-entry"
  done < "$TXROOT/proof-task-paths"
  expected=$(GIT_INDEX_FILE="$TXROOT/proof-index-$ATTEMPT" git -C "$TX" write-tree) || return 1
  actual=$(git -C "$TX" rev-parse "$merged^{tree}") || return 1
  [ "$expected" = "$actual" ] || { RM_REASON='The resulting tree hash does not match the reviewed content'; return 1; }
  # A merge that dropped changes already in the parent does not credit this task.
  git -C "$TX" diff --quiet "$parent" "$merged" && { RM_REASON='The integration result contains no changes'; return 1; }
  RM_PROOF="tree:$actual"
}
merge_tick_lock() {
  local lock="$TX/queue/merge-lock.md" until= token= task=
  [ -f "$lock" ] || return 0
  until=$(field "$lock" Lease-Until); token=$(field "$lock" Token); task=$(field "$lock" Task)
  case "$until" in ''|*[!0-9]*) return 0;; esac
  [ "$NOW" -ge "$until" ] || return 0
  if typeset -f coord_receipt >/dev/null 2>&1; then
    coord_receipt queue-lock "$token" "$until" HUMAN 'Lock lease expired; revalidate before merging' || true
  fi
  if [ -f "$TX/queue/$task.md" ]; then
    put "$TX/queue/$task.md" State HUMAN; put "$TX/queue/$task.md" Reason 'Lock lease expired; revalidate before merging'
  fi
  rm -f "$lock"
}
rm_lock_owned() {
  [ -f "$TX/queue/merge-lock.md" ] && [ "$(field "$TX/queue/merge-lock.md" Token)" = "$RM_TOKEN" ]
}
rm_authority_check() {
  local freeze=
  [ "$(rm_config Autonomy no)" = yes ] || { RM_REASON='Autonomy revoked or not explicitly authorized'; return 1; }
  [ "$(rm_config Auto-Merge no)" = yes ] || { RM_REASON='Auto-merge not explicitly authorized'; return 1; }
  freeze=$(rm_config Freeze-Epoch 0)
  if [ "$freeze" -gt 0 ] && [ "$NOW" -ge "$freeze" ]; then
    typeset -f coord_freeze_allowed >/dev/null 2>&1 && coord_freeze_allowed || {
      RM_REASON="FREEZE: $ID is not allowed after the freeze (human: uak allow $ID --reason TEXT)"; return 1;
    }
  fi
  return 0
}
# The human queue entry of $ID (RECORD, CLAIM, RM_QUEUE_REASON): the queue, Next, the worklog, one message to the human
# (not a second one for the same reason) and the other task of a conflict named to the owner.
rm_human_entry() {
  local again=no
  # The same reason already waits for the human: no second message. Why (Hacktoberfest): the human queue got the
  # same reason twice for two tasks.
  [ "$(field "$TX/queue/$ID.md" State)" = HUMAN ] && [ "$(field "$TX/queue/$ID.md" Reason)" = "$(one_line "$RM_QUEUE_REASON")" ] && again=yes
  printf '%s\n' "ID: $ID" 'State: HUMAN' "Owner: $AGENT" "Updated: $NOW" "Reason: $(one_line "$RM_QUEUE_REASON")" > "$TX/queue/$ID.md"
  if [ -f "$RECORD" ]; then
    put "$RECORD" Next "Humano: $(one_line "$RM_QUEUE_REASON")"
    [ ! -f "$CLAIM" ] || put "$CLAIM" Next "Humano: $(one_line "$RM_QUEUE_REASON")"
    WL=$(field "$RECORD" Worklog); STATE=$(field "$RECORD" State)
    [ ! -f "$TX/$WL" ] || { update_summary_field Next "Humano: $RM_QUEUE_REASON"; event "merge rechazado; $RM_QUEUE_REASON"; }
  fi
  [ "$again" = yes ] || msg_append human human "$ID" "Merge of $ID in human queue: $RM_QUEUE_REASON"
  # The other task of a conflict is named to the task's owner too (UAK-228).
  [ -z "${RM_CONFLICT_WITH:-}" ] || [ "$again" = yes ] || msg_append "task:$ID" request "$ID" "$RM_CONFLICT_WITH"
}
rm_coord_mutate() {
  local lock="$TX/queue/merge-lock.md" until= current_base= CFG= names= one=
  RECORD=$(task_file); CLAIM=$(claim_file); mkdir -p "$TX/queue"
  # Mergers: NAME, NAME (PROJECT.md on the remote base, a human's file; UAK-446): who merges an approved task for its owner at
  # once, with no owner window and no claim. Read as coord_init read that file (coord-source), never from claims, a checkout or
  # the task's branch, so no agent names a merger. Each item is one whole name; anything else (a sentence, `-`) names nobody.
  # RM_MERGER: yes, no, or retired (listed, and closed with uak retire: the window holds for it as for any agent).
  # Why (2026-12-16): an orchestrator ran 61 merges under their owners' names to skip the window, and 58 records named no merger.
  RM_MERGER=no
  case "$RM_ACTION:$AGENT" in
    *:|*:-) ;;
    enqueue:*|enqueue_lock:*|lock:*|finalize:*|check:*|train_finalize:*)
      uak_cfg_var "$TXROOT/coord-source" Mergers -; names="${CFG%%#*},"
      while [ -n "$names" ]; do
        one=${names%%,*}; names=${names#*,}
        one=${one#"${one%%[![:space:]]*}"}; one=${one%"${one##*[![:space:]]}"}
        [ "$one" != "$AGENT" ] || RM_MERGER=yes
      done
      [ "$RM_MERGER" = no ] || [ ! -f "$TX/meta/retired/$AGENT.md" ] || RM_MERGER=retired;;
  esac
  case "$RM_ACTION" in
    enqueue|enqueue_lock|lock|finalize|check)
      # Merged by another agent while this one waited for the queue: done, not a human problem.
      # Why (Chilangatón): the owner's merge waited on "Queue busy" while an adopter merged PB-024; it then went
      # to the human queue as "Task without claim" and wrote "Humano: …" on the INTEGRATED record.
      [ "$(field "$RECORD" State)" != INTEGRATED ] || return 5
      [ -f "$RECORD" ] && [ -f "$CLAIM" ] || { RM_REASON='Task without claim; cannot merge'; return 3; }
      [ "$(field "$RECORD" State)" = REVIEW ] || { RM_REASON='Run done first to enter REVIEW'; return 3; }
      # Nothing is merged before its dependencies (UAK-227), whatever the order of approval: Depends on as the backlog has
      # it now (one added to a task already in REVIEW too) and the handed-in commit it stood on.
      ! deps_open "$RECORD" || { RM_REASON="$ID depends on $DO_DEP, which is $DO_ST, not INTEGRATED: the gate merges nothing before its dependencies. Wait once: uak wait $DO_DEP --for integrated, then uak merge $ID again"; return 3; }
      # An approved task waits for nobody: after Merge-Adopt-Seconds (20 min) any eligible agent may merge it.
      # The lease does not matter in REVIEW: the approval of the exact SHA is what is verified.
      # Why (MLB hackathon): approved tasks waited 7-13 h for their owner's `uak merge` (HACK-016 blocked 4
      # tasks for 10 h) and two agents sent the human "stop and merge" messages.
      if [ "$(field "$RECORD" Owner)" != "$AGENT" ]; then
        local rv="$TX/reviews/$ID.md" adopt= reviewed=
        adopt=$(rm_config Merge-Adopt-Seconds 1200); case "$adopt" in ''|*[!0-9]*) adopt=1200;; esac
        reviewed=$(field "$rv" Reviewed); case "$reviewed" in ''|*[!0-9]*) reviewed=$NOW;; esac
        # gh mode: the approval is on GitHub (the precheck verified it); the adopt clock starts at done.
        if [ "$RM_REVIEW_MODE" = gh ] && [ -n "$APPROVED_BY" ]; then
          reviewed=$(field "$RECORD" Updated); case "$reviewed" in ''|*[!0-9]*) reviewed=$NOW;; esac
        else
          [ "$(field "$rv" Verdict)" = approve ] || { RM_REASON="Only the owner ($(field "$RECORD" Owner)) merges a task without an approval"; return 3; }
        fi
        [ "$RM_MERGER" = yes ] || [ $((NOW - reviewed)) -ge "$adopt" ] || {
          RM_REASON="The owner $(field "$RECORD" Owner) has $(( (adopt - NOW + reviewed + 59) / 60 )) min left to merge its approved task; after that any agent can"
          case "$RM_ACTION:$RM_MERGER" in
            check:*) ;;  # why a task stays out of another's candidate: its owner reads it, who needs no way out
            *:retired) RM_REASON="$RM_REASON. $AGENT is in Mergers: and is retired: a claim by it brings it back";;
            *) RM_REASON="$RM_REASON. A lead that merges for others: the human adds it to Mergers: in the project file";;
          esac
          return 3; }
        [ "$RM_MERGER" = yes ] || review_identity_eligible "$AGENT" || {
          RM_REASON='Merging another agent'"'"'s task needs an active claim or a registered role'
          case "$RM_ACTION" in check) ;; *) RM_REASON="$RM_REASON.$(unregister_reviewer_mutate --ways "$AGENT")";; esac
          return 3; }
        RM_ADOPTED=yes
      fi;;
  esac
  case "$RM_ACTION" in
    enqueue|enqueue_lock|lock)
      if [ "$RM_ACTION" != lock ]; then
        printf '%s\n' "ID: $ID" 'State: WAITING' "Owner: $AGENT" "Queued: $NOW" 'Reason: Waiting for queue' > "$TX/queue/$ID.md"
      fi
      # A free queue: the entry and the lock in one commit (UAK-445: 270 claims commits for 83 merges). Not free (another
      # task waits, or a lock that is not this identity's on this task, its lease over or not), or a lease or wait the gate
      # refuses: the entry alone, and the gate takes the lock in a second step. RM_ACTION tells the gate which it was.
      if [ "$RM_ACTION" = enqueue_lock ]; then
        RM_LOCK_LEASE=$(rm_config Merge-Lease-Seconds 1800)
        case "$RM_LOCK_LEASE:$(rm_config Merge-Wait-Seconds 180)" in *[!0-9:]*|0:*|*:0) RM_ACTION=enqueue;; esac
        [ ! -f "$lock" ] || { [ "$(field "$lock" Owner)" = "$AGENT" ] && [ "$(field "$lock" Task)" = "$ID" ]; } || RM_ACTION=enqueue
        [ -z "$(grep -l '^State: WAITING' "$TX"/queue/*.md 2>/dev/null | grep -vF "/queue/$ID.md")" ] || RM_ACTION=enqueue
        # The lease counts from now, not from the start of the merge; Queued keeps the start, also when the push is retried.
        local NOW=${UAK_NOW:-$(date +%s)}
      fi
      [ "$RM_ACTION" != enqueue ] || return 0
      merge_tick_lock
      # Its own earlier lock on the same task (a merge that was interrupted, or retried from a new process) is taken
      # back. Why (Hacktoberfest): an agent held the lock for the full 30 min and its own retries could not reclaim
      # it, because the token is the temp dir name; 16 enqueues by 5 identities waited.
      if [ -f "$lock" ] && ! rm_lock_owned && ! { [ "$(field "$lock" Owner)" = "$AGENT" ] && [ "$(field "$lock" Task)" = "$ID" ]; }; then
        RM_REASON='Queue busy'; return 4; fi
      # A lock of this identity on this task left by a merge that was stopped (the train says it starts again).
      RM_TAKEN_BACK=
      [ ! -f "$lock" ] || rm_lock_owned || RM_TAKEN_BACK=$(field "$lock" Token)
      printf '%s\n' "Owner: $AGENT" "Task: $ID" "Token: $RM_TOKEN" "Lease-Until: $((NOW + RM_LOCK_LEASE))" "Updated: $NOW" > "$lock"
      put "$TX/queue/$ID.md" State MERGING;;
    human)
      # Merged meanwhile (another agent's merge, or `integrate` after a forge merge): release the lock, nothing else.
      if [ "$(field "$RECORD" State)" = INTEGRATED ]; then rm_lock_owned && rm -f "$lock"; return 0; fi
      rm_human_entry
      # A task that leaves a train goes to the human; the lock stays with the train (UAK-228).
      [ "${RM_KEEP_LOCK:-no}" = yes ] || { rm_lock_owned && rm -f "$lock"; };;
    unlock)
      if rm_lock_owned; then rm -f "$lock"; else return 6; fi
      # A task the gate just sent back stays RETURNED (UAK-228): its owner merges it again after the fix.
      [ ! -f "$TX/queue/$ID.md" ] || [ "$(field "$TX/queue/$ID.md" State)" = RETURNED ] || put "$TX/queue/$ID.md" State WAITING;;
    renew)
      # A long gate keeps its lock: renewed every third of the lease while smoke and Verify run.
      rm_lock_owned || { RM_REASON='Lock no longer ours'; return 3; }
      put "$lock" Lease-Until "$((NOW + RM_LOCK_LEASE))"; put "$lock" Updated "$NOW";;
    finalize)
      rm_authority_check || return 3
      rm_lock_owned || { RM_REASON='Lock perdido; candidato cancelado'; return 3; }
      until=$(field "$lock" Lease-Until)
      [ "$NOW" -lt "$until" ] || { RM_REASON='Lock expired; candidate cancelled'; return 3; }
      git -C "$TX" fetch -q origin "refs/heads/$BASE:refs/uak/base" || { RM_REASON='Could not revalidate the base'; return 3; }
      current_base=$(git -C "$TX" rev-parse refs/uak/base)
      [ "$current_base" = "$RM_BASE_TIP" ] || { RM_REASON='Base moved; revalidate the candidate'; return 3; }
      resolve_task_tip || return 3
      [ "$RM_TIP" = "$RM_REVIEWED_TIP" ] || { RM_REASON='Task SHA changed during validation'; return 3; }
      approval_check "$RM_TIP" "$(field "$RECORD" PR)" || return 3
      # The smoke took minutes: read the forge again, so a check that went red or was re-run meanwhile stops the merge.
      [ "$RM_CI_RELEASED" != yes ] || rm_ci_checks "$(field "$RECORD" PR)" "$RM_TIP" || return 3
      git -C "$TX" fetch -q "$RM_BUILD" "$RM_CANDIDATE:refs/uak/candidate" || { RM_REASON='Candidate not available'; return 3; }
      rm_record_integrated
      rm -f "$CLAIM" "$lock"; put "$TX/queue/$ID.md" State INTEGRATED; put "$TX/queue/$ID.md" Commit "$RM_CANDIDATE";;
    check) ;;
    train_finalize|train_return|train_save|train_drop|train_human) rm_train_mutate || return $?;;
  esac
  return 0
}
# The record of a task the gate lands (one merge, or each task of a train): every line the single merge wrote, from the
# globals of that task (RECORD, CLAIM, RM_CANDIDATE: the merge commit of THIS task, APPROVED_BY, RM_REVIEWED_TIP, ...).
rm_record_integrated() {
      STATE=INTEGRATED; WL=$(field "$RECORD" Worklog)
      put "$RECORD" State INTEGRATED; put "$RECORD" Merge-Commit "$RM_CANDIDATE"; put "$RECORD" Reviewer "$APPROVED_BY"
      put "$RECORD" Task-Tip "$RM_REVIEWED_TIP"; put "$RECORD" Integration-Proof ancestry
      put "$RECORD" Smoke "${RM_SMOKE_NOTE:-full}"
      [ -z "${RM_REGENERATED:-}" ] || put "$RECORD" Regenerated "$RM_REGENERATED"
      [ -z "${RM_ROWS_JOINED:-}" ] || put "$RECORD" Rows-Joined "$RM_ROWS_JOINED"
      [ -z "${RM_GEN_ACCEPTED:-}" ] || put "$RECORD" Generated-Accepted "$RM_GEN_ACCEPTED"
      if [ -n "${RM_READS_LIST:-}" ]; then
        put "$RECORD" Reads-Changed "$RM_READS_LIST"
        local rd_msg= rd_cmd=
        rd_cmd=$(printf '%s\n' "$RM_READS_LINES" | sed -n 's/^READ-CHANGED .* · \(git diff .*\)/\1/p' | head -n 1)
        rd_msg="$ID merged in $BASE ($RM_CANDIDATE) after what it reads changed since the approved SHA: READ-CHANGED $RM_READS_LIST. Smoke and Verify passed on the merged result; check it still holds${rd_cmd:+: $rd_cmd}"
        msg_append "agent:$APPROVED_BY" info "$ID" "$rd_msg"
        [ "$(field "$RECORD" Owner)" = "$APPROVED_BY" ] || msg_append "agent:$(field "$RECORD" Owner)" info "$ID" "$rd_msg"
      fi
      if [ "$RM_CI_RELEASED" = yes ]; then put "$RECORD" Merge-Policy ci; put "$RECORD" Merge-Checks "$RM_CI_COUNT: $RM_CI_CHECKS"; fi
      [ "${RM_ADOPTED:-no}" != yes ] || put "$RECORD" Merged-By "$AGENT$([ "${RM_MERGER:-no}" != yes ] || printf ' (for %s)' "$(field "$RECORD" Owner)")"
      put "$RECORD" Lease-Until 0; put "$RECORD" Updated "$NOW"; put "$RECORD" Next "Integrated in $BASE: $RM_CANDIDATE"
      update_summary_field Next "Integrated in $BASE: $RM_CANDIDATE"; event "merge; smoke and Verify PASS (smoke: ${RM_SMOKE_NOTE:-full}); commit $RM_CANDIDATE; reviewer $APPROVED_BY${RM_REGENERATED:+; regenerated $RM_REGENERATED}${RM_ROWS_JOINED:+; rows joined $RM_ROWS_JOINED}${RM_GEN_ACCEPTED:+; generated accepted $RM_GEN_ACCEPTED}$([ "$RM_CI_RELEASED" != yes ] || printf '; policy ci (%s checks)' "$RM_CI_COUNT")"
      msg_notify_related "$ID" integrated "$ID integrated in $BASE ($RM_CANDIDATE). If you depend on it: git fetch origin && git merge --no-edit origin/$BASE"
}
rm_coord_update() {
  local rc= attempts=0 out= kind= line= full= bare= flat= who= way=
  RM_ACTION=$1
  while [ "$attempts" -lt 80 ]; do
    attempts=$((attempts + 1)); RM_COUNTER=$((RM_COUNTER + 1)); ATTEMPT="${RM_ATTEMPT_PREFIX:-merge}-$RM_COUNTER"
    fresh_state
    if typeset -f coord_init >/dev/null 2>&1; then coord_init; fi
    rm_coord_mutate; rc=$?
    [ "$rc" -ne 6 ] || return 0
    [ "$rc" -eq 0 ] || return "$rc"
    snapshot
    git -C "$TX" add -A || { RM_REASON='Could not prepare the queue transaction'; return 3; }
    git -C "$TX" diff --cached --quiet && return 0
    # The lines of tasks left out of a train ride in a transaction the merge makes anyway: never a push of their own.
    if [ -s "$TXROOT/train-tell" ]; then rm_train_tell; git -C "$TX" add -A || { RM_REASON='Could not prepare the queue transaction'; return 3; }; fi
    git -C "$TX" commit -q -m "uak: merge $ID $RM_ACTION ($AGENT)" || { RM_REASON='Queue commit failed'; return 3; }
    if [ "$RM_ACTION" = finalize ]; then
      git -C "$TX" push --atomic --porcelain origin HEAD:refs/heads/claims refs/uak/candidate:refs/heads/"$BASE" > "$TXROOT/merge-push" 2>&1 && return 0
    elif [ "$RM_ACTION" = train_finalize ]; then
      # One push: the claims of every task of the train, the base moved to the tested commit, the train's branches gone.
      # shellcheck disable=SC2086
      git -C "$TX" push --atomic --porcelain origin HEAD:refs/heads/claims refs/uak/candidate:refs/heads/"$BASE" $RM_TRAIN_DELREFS > "$TXROOT/merge-push" 2>&1 && return 0
    elif [ "$RM_ACTION" = train_save ] && [ -n "${RM_TRAIN_PUSHREF:-}" ]; then
      git -C "$TX" push --atomic --porcelain origin HEAD:refs/heads/claims "$RM_TRAIN_PUSHREF" > "$TXROOT/merge-push" 2>&1 && return 0
    elif { [ "$RM_ACTION" = train_drop ] || [ "$RM_ACTION" = train_human ]; } && [ -n "${RM_TRAIN_DELREFS:-}" ]; then
      # shellcheck disable=SC2086
      git -C "$TX" push --atomic --porcelain origin HEAD:refs/heads/claims $RM_TRAIN_DELREFS > "$TXROOT/merge-push" 2>&1 && return 0
    else
      git -C "$TX" push --porcelain origin HEAD:refs/heads/claims > "$TXROOT/merge-push" 2>&1 && return 0
    fi
    # What the push said (UAK-459), read by one awk with the kit's cleaner (lib/untrusted.sh): six lines, the kind of the
    # refusal, who said the line, the line to show (its first `remote:` line, else git's `!` line, else git's first
    # line; under GH006 and GH013, which are headings, the first rule they list joins it), and three times the same line
    # uncut, as it is, without its hidden characters and without the control characters a newer Git writes as `^G` (seen
    # with 2.56.1) or a terminal's sequences, for the scan for secrets. The line is untrusted and claims is public, so
    # after the cleaner it is read word by word, by what a word holds and never by the name of a credential: a word with
    # `=`, `?`, `@`, %3D or %40, or with 20 or more letters and digits in a row, a digit among them, is shown as `<…>`; a
    # line with authorization, bearer, basic or password in a word and something after it is not shown (the copies are
    # empty). A hidden character does not count as part of a word; `^G` and a sequence are judged both with and without.
    # Then it is cut at 140 characters. The text is data: it only picks one of the fixed sentences below. Why
    # (2026-12-16): 9 merges of a project were refused with one fixed text while the forge said which status check it wanted.
    out=$( { . "${UAK_BIN:-${BASH_SOURCE[0]%/lib/*}}/lib/untrusted.sh" &&
      LC_ALL=C tr '\000\r' '\001\n' < "$TXROOT/merge-push" | LC_ALL=C awk -v base="$BASE" -v act="$RM_ACTION" "$UAK_CLEAN_AWK"'
      function names(s,   p, c) {
        p = index(s, "refs/heads/" base); if (!p) return 0
        c = substr(s, p + 11 + length(base), 2); return c == "" || c == "." || c ~ /^[^A-Za-z0-9_.\/-]/ || c ~ /^[.] /
      }
      function visible(s) { gsub(/(\^\[|[?])\[[0-9;:<=>?]*[@-~]/, "", s); gsub(/\^[?@-_=]/, "", s); gsub(/[?]/, "", s); return s }
      /^To / || /^error: failed to push some refs/ || /^hint: / || /^Done$/ || /^[-=+* ]\t/ || /^[Ww]arning: / { next }
      { low = tolower($0) }
      /^remote:/ {
        t = $0; sub(/^remote: */, "", t); sub(/[ \t]+$/, "", t); d = t; gsub(/[-=*#_. \t]|\342\200\224/, "", d)
        if (d == "" || t ~ /^(Resolving|Counting|Compressing|Enumerating|Unpacking) (deltas|objects)/) next
        if (low ~ /refs\/heads\//) { rnamed = 1; if (names($0)) rbase = 1 }
        if (said == "") { said = "remote: " t; heading = (t ~ /GH0(06|13)/) }
        else if (heading && rule == "" && low !~ /^remote: *(review all|- github push protection|resolve the following)/) { rule = t; sub(/^(error: *|- *)/, "", rule) }
      }
      /^!/ {
        n = split($0, part, "\t"); st = tolower(part[n]); dest = part[2]; sub(/^.*:/, "", dest)
        if (st ~ /remote rejected/) answered = 1
        if (st ~ /hook declined|protected branch|rule violations/) no = 1
        if (st ~ /atomic/) { if (bang2 == "") bang2 = $0 }
        else { if (bang == "") bang = $0; if (dest == "refs/heads/" base) bbase = 1 }
      }
      low ~ /gh006|gh013|protected branch|required status check|repository rule violations/ { prot = 1 }
      low ~ /permission denied|permission to .* denied|denied to |returned error: 40[13]|authentication failed|could not read (username|password)|invalid username/ { perm = 1 }
      low ~ /could not resolve|connection (refused|reset|closed|timed out)|timed out|unexpected disconnect|hung up|rpc failed|early eof|failed to connect|returned error: 5|unreachable|broken pipe/ { net = 1 }
      low ~ /stale info/ { stale = 1 }
      other == "" && !/^remote:/ && !/^!/ && /[^ \t]/ { other = $0 }
      END {
        if (UAK_BAD) exit UAK_BAD
        who = (said != "") ? "The forge" : "Git"
        if (said == "") said = (bang != "") ? bang : (bang2 != "") ? bang2 : other
        if (rule != "") said = said " " rule
        kind = "-"
        if (prot) {
          onbase = rnamed ? rbase : (bang != "") ? bbase : (act ~ /finalize$/)
          kind = onbase ? "base" : "branch"
        } else if (perm && !answered) kind = "account"
        else if (net && !answered) kind = "network"
        else if (stale) kind = "stale"
        if (length(said) > 4000) { said = substr(said, 1, 4000); sub(/[^ \t]*$/, "<\342\200\246>", said) }
        # A `?` of the text becomes `=` in the copy that is judged, so there every `?` is a hidden character.
        probe = said; gsub(/[?]/, "=", probe); full = uak_clean(said, 0); bare = full; gsub(/[?]/, "", bare); flat = visible(full)
        n = split(full, word, " "); split(uak_clean(probe, 0), part, " "); line = low = also = ""
        for (i = 1; i <= n; i++) {
          t = part[i]; also = also " " tolower(visible(t)); gsub(/[?]/, "", t); low = low " " tolower(t); hide = (t ~ /[=@]|%3[Dd]|%40/)
          t = t " " visible(part[i])
          while (match(t, /[A-Za-z0-9]+/)) {
            if (RLENGTH >= 20 && substr(t, RSTART, RLENGTH) ~ /[0-9]/) hide = 1
            t = substr(t, RSTART + RLENGTH)
          }
          line = line (i > 1 ? " " : "") (hide ? "<\342\200\246>" : word[i])
        }
        if ((low "\n" also) ~ /(authorization|bearer|basic|password)[^\n]*[^ .,:;!)"\n]/) full = bare = flat = ""
        line = uak_clean(line, 140); if (UAK_NCH > UAK_KEPT) line = line "\342\200\246"
        printf "%s\n%s\n%s\n%s\n%s\n%s\n", kind (no ? " no" : ""), who, line, full, bare, flat
      }'; } 2>/dev/null) || out=
    { IFS= read -r kind; IFS= read -r who; IFS= read -r line; IFS= read -r full; IFS= read -r bare; IFS= read -r flat; } <<< "$out" || :
    # A race is pushed again; a refusal of a rule or a hook is not, whatever words of a race its text holds.
    if [ "${kind% no}" != "$kind" ] ||
       ! grep -Eqi 'fetch first|non-fast-forward|cannot lock ref|already exists|failed to update ref|incorrect old value provided' "$TXROOT/merge-push"; then
      kind=${kind% no}
      way='rejected; check remote, atomic push and permissions'
      case "$kind" in
        # One way out, whatever rule refused: the one that works under all of them, as rm_human_hint says it after.
        base) way="rejected: the base is protected: a person merges its pull request on the forge's page, then bash .uak/bin/uak integrate $ID records it (an agent when the merged commit has an approval, else a human with --reason TEXT)";;
        branch) way='rejected: the forge protects a branch the kit writes itself: a person lets this account push to claims (and to uak-train/* under Merge-Engine: ci) in its rules';;
        account)
          way="rejected: the forge refused this machine's Git account: check that it may write to the repository, and its key or password"
          case "${REMOTE_URL:-}" in https://github.com/*|https://*@github.com/*) way="$way (gh auth login && gh auth setup-git)";; esac;;
        network) way="failed: the connection to the forge failed, so the push may or may not have arrived: run uak merge $ID again when it answers";;
        stale) way="rejected: the remote moved since it was read: run uak merge $ID again";;
      esac
      RM_REASON="Queue/base push $way"
      if [ -n "$line" ]; then
        if [ -z "$full" ] || printf '%s\n%s\n%s\n' "$full" "$bare" "$flat" | secret_like > /dev/null; then
          RM_REASON="$RM_REASON. $who's line is not shown: it may hold a credential"
        else RM_REASON="$RM_REASON. $who said: $(rm_reason_text "$line" | tr '|' '/')"; fi
      fi
      return 3
    fi
  done
  RM_REASON='Contention exceeded retries; try again'; return 3
}
# Is this shell the process that installed the merge's traps ($$ is the main shell's pid in every subshell)? The lease
# renewer is forked while those traps are set, and a subshell that is killed before its own first `trap` line runs the
# INHERITED handlers: `exit 143`, then rm_exit_cleanup, which released the lock, queued the task for a human and removed
# the PARENT's temp dir. The merge then failed "Cannot create transaction" (exit 1, not 3). The check is made where the
# trap runs, by the process that runs it, so no timing can open the window again. bash 4+: BASHPID; bash 3.2 has none, so
# an `sh` started from this very shell (a pipeline element is a direct child) reports it as its $PPID: one process,
# only on the exit path, only on 3.2. Why (UAK-138): gate_and_lease failed 1 in ~10 runs under load.
rm_is_owner() {
  # Explicit statuses: a bare `return` inside a function that a trap handler runs reports the status from BEFORE the trap.
  if [ -n "${BASHPID:-}" ]; then [ "$BASHPID" = "$$" ] && return 0; return 1; fi
  if sh -c 'echo $PPID' | { IFS= read -r rm_me && [ "$rm_me" = "$$" ]; }; then return 0; fi
  return 1
}
rm_exit_cleanup() {
  local rc=$1
  rm_is_owner || exit "$rc"  # a subshell that inherited this trap leaves quietly: the cleanup is the owner's
  trap - EXIT INT TERM
  [ -z "${RM_RENEWER:-}" ] || kill "$RM_RENEWER" 2>/dev/null || true
  if [ "$RM_HELD" = yes ]; then
    if [ "$RM_FINISHED" != yes ]; then
      RM_QUEUE_REASON=${RM_QUEUE_REASON:-'Process interrupted; needs revalidation'}
      # A remote error exit is contained and does not prevent temp cleanup.
      (rm_coord_update human) >/dev/null 2>&1 || {
        RM_COUNTER=$((RM_COUNTER + 1000))
        (rm_coord_update unlock) >/dev/null 2>&1 || true
      }
    else (rm_coord_update unlock) >/dev/null 2>&1 || true; fi
  fi
  cleanup
  exit "$rc"
}
# " (Paths of HACK-029)" when another task reserves that file; empty otherwise.
rm_path_owner() {
  local t=
  printf '%s\n' "$1" > "$TXROOT/owner-path"
  for t in "$TX"/tasks/*.md; do
    [ -f "$t" ] && [ "$(field "$t" ID)" != "$ID" ] || continue
    normalize_paths "$(field "$t" Paths)" > "$TXROOT/owner-paths" 2>/dev/null || continue
    if overlaps "$TXROOT/owner-path" "$TXROOT/owner-paths"; then printf ' (Paths of %s)' "$(field "$t" ID)"; return 0; fi
  done
}
# Merge-Engine (UAK-131): `human` (default) or `ci`, read from PROJECT.md on the BASE tip the candidate is built on
# (the merged-to side), never from the task's branch or from claims: a task cannot turn the policy on for itself, and a
# diff that touches PROJECT.md goes to the human anyway. Anything but exactly `ci` (a typo included) is `human`.
# The checks a `ci` merge needs are named on the base side too (Merge-Engine-Checks, or the forge's required checks).
RM_ENGINE=human RM_CI_RELEASED=no RM_CI_WAIT=no RM_CI_UNREAD=no RM_CI_WF_READ=no RM_CI_WF_FAILED= RM_CI_CHECKS= RM_CI_COUNT=0 RM_PROJECT_MODE= RM_INDEPENDENCE= RM_ENGINE_CHECKS=
RM_GEN_ACCEPTED=
RM_CI_REQ= RM_CI_REQ_SRC=
rm_merge_engine() {
  local f="$TXROOT/merge-engine-project"
  RM_ENGINE=human RM_PROJECT_MODE= RM_INDEPENDENCE=agent RM_ENGINE_CHECKS=; : > "$TXROOT/merge-generated-list"
  [ -n "${RM_BUILD:-}" ] && [ -n "${RM_BASE_TIP:-}" ] || return 0
  # A task of a train reads the policy of the base the train is built on, never of the commit before it (UAK-228).
  git -C "$RM_BUILD" show "${RM_TRAIN_BASE:-$RM_BASE_TIP}:.uak/PROJECT.md" > "$f" 2>/dev/null || return 0
  uak_cfg_var "$f" Merge-Engine human; [ "$CFG" != ci ] || RM_ENGINE=ci
  uak_cfg_var "$f" Mode ''; RM_PROJECT_MODE=$(printf '%s' "$CFG" | tr '[:upper:]' '[:lower:]')
  uak_cfg_var "$f" Review-Independence agent; RM_INDEPENDENCE=$CFG
  uak_cfg_var "$f" Merge-Engine-Checks ''; RM_ENGINE_CHECKS=$CFG
  # Generated: lines of the same base PROJECT.md (UAK-148), never of the candidate's.
  uak_generated_list < "$f" > "$TXROOT/merge-generated-list" 2>/dev/null || : > "$TXROOT/merge-generated-list"
}
# What `ci` may release (UAK-131, decided by the human 2026-11-21): the files of .uak/bin/lib/ that are not loaded into the
# gate's process. bin/uak sources its libs into ONE bash process and a later definition wins, so any file the gate loads
# can redefine approval_check, rm_ci_checks or merge_run: a deny list by name cannot be a boundary. The rule implemented:
# every .sh, .awk and .tsv under lib/ (and bin/uak, bin/uak-coordination) counts as LOADED, whether or not a chain of
# `. lib/X` lines reaches it, so there is nothing to parse wrongly (a dynamic path, a glob loop); a NEW .sh/.awk/.tsv is
# loaded for the same reason. Of the rest, a .py or .html of lib/ is released only when no loaded file names it
# (basename, comments included: a helper the gate may call is never released). Read from the git ref given, never the
# task's branch. Prints the basenames, lower case, one per line.
rm_released_lib() {
  local d=$1 ref=$2 tmp= p= b=
  tmp=$(mktemp "${TMPDIR:-/tmp}/uak-loaded.XXXXXX") || return 1
  git -C "$d" ls-tree -r --name-only "$ref" 2>/dev/null |
    grep -E '(^|/)\.uak/bin/(uak|uak-coordination)$|(^|/)\.uak/bin/lib/[^/]+\.(sh|awk|tsv)$' |
    while IFS= read -r p; do git -C "$d" show "$ref:$p" 2>/dev/null; done > "$tmp"
  git -C "$d" ls-tree -r --name-only "$ref" 2>/dev/null | grep -E '(^|/)\.uak/bin/lib/[^/]+\.(py|html)$' | sed 's@.*/@@' | sort -u |
    while IFS= read -r b; do grep -qF -- "$b" "$tmp" || printf '%s\n' "$b" | tr '[:upper:]' '[:lower:]'; done
  rm -f "$tmp"
}
rm_libok_file() {
  : > "$TXROOT/merge-libok"
  [ "$RM_ENGINE" = ci ] && [ -n "${RM_BUILD:-}" ] && [ -n "${RM_BASE_TIP:-}" ] || return 0
  rm_released_lib "$RM_BUILD" "${RM_TRAIN_BASE:-$RM_BASE_TIP}" > "$TXROOT/merge-libok" || : > "$TXROOT/merge-libok"
}
# The checks a `ci` merge requires, from the BASE side only: (a) the forge's required status checks of the base branch,
# exact names, when readable and non-empty; else (b) `Merge-Engine-Checks:` in the base tip's PROJECT.md, comma-separated
# check-run names, a trailing `*` a prefix (shards: `suite (*`, `windows (*`). Neither: no policy, the human, and the
# reason says how to set it. Names are trimmed; an empty one, or a bare `*`, is never a requirement.
# Why (UAK-131 review): counting whatever checks exist proved nothing: one status posted by a collaborator, or a single
# `x` check, made an engine change "green".
rm_ci_required() {
  # The forge is read through gh_read and gh_whole (lib/github.sh, UAK-228); a harness that sources this file alone loads it.
  command -v gh_whole > /dev/null 2>&1 || . "$UAK_BIN/lib/github.sh"
  local repo=$1 out= rc=0 f="$TXROOT/ci-req-read"
  RM_CI_REQ= RM_CI_REQ_SRC=
  if command -v gh >/dev/null 2>&1; then
    gh_read "$f" api "repos/$repo/branches/$BASE/protection/required_status_checks" \
      --jq "$GH_Q_REQUIRED" || rc=$?
    if [ "$rc" -eq 0 ]; then
      # Exit 0 is an answer only when it is whole and each line is a check name (UAK-228, third review: an HTML page or
      # a JSON error with exit 0 was taken for the list of names, and a green candidate went to the human).
      if ! gh_complete "$f" || ! out=$(rm_ci_names "$f.rows"); then
        [ -n "${out:-}" ] && gh_unread "$out"
        RM_CI_UNREAD=yes; RM_REASON="Merge-Engine ci: GitHub could not be read for the required status checks of $BASE ($(rm_reason_text "$GH_UNREAD"))"; return 1
      fi
      [ -z "$out" ] || { RM_CI_REQ=$out; RM_CI_REQ_SRC="the required status checks of $BASE on GitHub"; return 0; }
    # Not protected, or not readable with this token (404, 403): the list of PROJECT.md. The forge down, rate-limited or
    # silent past the bound is not an answer: no list replaces the one it could not give (UAK-228).
    elif [ "$rc" -eq 124 ] || grep -Eqi 'HTTP (5[0-9][0-9]|429)|rate limit|error connecting|timed? ?out|connection (refused|reset)|could not resolve' "$f.err" 2>/dev/null; then
      RM_CI_UNREAD=yes
      RM_REASON="Merge-Engine ci: GitHub could not be read for the required status checks of $BASE ($(rm_reason_text "$(one_line "$(cat "$f.err")" | cut -c 1-160)"))"
      return 1
    fi
  fi
  out=$(printf '%s\n' "$RM_ENGINE_CHECKS" | tr ',' '\n' | awk '{ sub(/^[ \t]+/, ""); sub(/[ \t]+$/, ""); if ($0 != "" && $0 != "*") print }' | sort -u)
  [ -z "$out" ] || { RM_CI_REQ=$out; RM_CI_REQ_SRC="Merge-Engine-Checks in PROJECT.md on $BASE"; return 0; }
  RM_REASON="Merge-Engine ci needs the checks to require: protect $BASE on GitHub with required status checks, or set Merge-Engine-Checks: in .uak/PROJECT.md on $BASE (check-run names, comma-separated, a trailing * is a prefix: suite (*, windows (*)"
  return 1
}
# The check names of FILE, one a line, trimmed, an empty one or a bare `*` left out (never a requirement), sorted once.
# A name may hold `|` or a tab (a check run's name is read from the end of its row: rm_ci_commit). A line `<no value>`
# is what a Go template prints for a JSON null, not a name: it prints why and returns 1 (UAK-228, fourth review).
rm_ci_names() {
  local names=
  names=$(awk '
    { sub(/\r$/, "") }
    $0 == "<no value>" { print "a line that is not a check name: " $0; bad = 1; exit 1 }
    { sub(/^[ \t]+/, ""); sub(/[ \t]+$/, ""); if ($0 != "" && $0 != "*") print }' "$1") || { printf '%s' "$names" | tail -n 1; return 1; }
  printf '%s\n' "$names" | sort -u | sed '/^$/d'
}
# Every required check of the approved tip, on the forge. Each required name or pattern must match at least one check RUN
# of the tip, and every run it matches must be completed/success (skipped is not success here). A run outside the list
# must not be red, and none may still be running. Commit statuses never count towards green (anyone with a write token
# can post one on their own tip); a failed one blocks and a pending one waits. Runs without a name never count.
# A pattern that matches nothing waits while any check run or workflow run of the tip is still going (not created yet),
# and is refused once everything else is complete. Sets RM_CI_CHECKS (the runs counted by THIS read) and RM_CI_COUNT.
# A wait sets RM_CI_WAIT=yes and the reason starts with "Merge-Engine ci: waiting"; the rest are refusals.
rm_ci_checks() {
  local pr=$1 tip=$2 repo= remote_repo= st= total= okn= bad= red= pend= missing= wf=
  RM_CI_WAIT=no RM_CI_CHECKS= RM_CI_COUNT=0
  printf '%s\n' "$pr" | grep -Eq '^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9][0-9]*$' || {
    RM_REASON='Merge-Engine ci reads the checks of a github.com PR: this task has none'; return 1; }
  repo=$(printf '%s\n' "$pr" | sed 's@^https://github.com/@@;s@/pull/.*@@')
  remote_repo=$(printf '%s\n' "$REMOTE_URL" | sed 's@^git\@github.com:@@;s@^https://github.com/@@;s@\.git$@@')
  [ "$(printf '%s' "$remote_repo" | tr '[:upper:]' '[:lower:]')" = "$(printf '%s' "$repo" | tr '[:upper:]' '[:lower:]')" ] || {
    RM_REASON='Merge-Engine ci: the PR does not belong to the configured github.com remote'; return 1; }
  rm_ci_commit "$repo" "$tip"
}
# The same verdict for any commit of the repository (the tip of a PR, or a train's candidate pushed to its own branch).
rm_ci_commit() {
  # The forge is read through gh_read and gh_whole (lib/github.sh, UAK-228); a harness that sources this file alone loads it.
  command -v gh_whole > /dev/null 2>&1 || . "$UAK_BIN/lib/github.sh"
  local repo=$1 tip=$2 st= total= okn= bad= red= pend= missing= wf=
  RM_CI_WAIT=no RM_CI_CHECKS= RM_CI_COUNT=0 RM_CI_RED= RM_CI_RUNNING=no RM_CI_UNREAD=no RM_CI_WF_READ=no RM_CI_WF_FAILED=
  command -v gh >/dev/null 2>&1 || { RM_REASON='Merge-Engine ci: gh is not available, so the checks of the tip cannot be read'; return 1; }
  rm_ci_required "$repo" || return 1
  printf '%s\n' "$RM_CI_REQ" > "$TXROOT/ci-req"
  # Each read whole (gh_whole: the end line its query prints) and each field in the forge's closed set, or unread:
  # a verdict (green, red, a final answer) rests on nothing else (UAK-228, third review).
  gh_whole "$TXROOT/ci-read" api "repos/$repo/commits/$tip/check-runs" --paginate --jq "$GH_Q_CHECKS" || {
    RM_CI_UNREAD=yes; RM_REASON="Merge-Engine ci: GitHub could not be read for the checks of the tip ($(rm_reason_text "$GH_UNREAD"))"; return 1; }
  # A row is NAME|status|conclusion (GH_Q_CHECKS), the status and the conclusion read from the END: a check's name may
  # hold `|` and is the rest of the line, whatever it holds. A name `<no value>` is what a Go template prints for a JSON
  # null: a query gone wrong, unread (UAK-228, fourth review).
  bad=$(awk -F'|' -v st="^($GH_RUN_STATUS)\$" -v cc="^($GH_CONCLUSION)\$" '
    NF < 3 { print "a check run that is not name|status|conclusion: " $0; exit }
    { s = $(NF - 1); c = $NF; n = substr($0, 1, length($0) - length(s) - length(c) - 2) }
    n == "<no value>" { print "a check run with no name (<no value>): " $0; exit }
    s !~ st { print "an unknown status of check " n ": " s; exit }
    c == "" && s != "completed" { next }
    c !~ cc { print "an unknown conclusion of check " n ": " (c == "" ? "none, while completed" : c); exit }' "$TXROOT/ci-read.rows")
  [ -z "$bad" ] || { RM_CI_UNREAD=yes; RM_REASON="Merge-Engine ci: GitHub could not be read for the checks of the tip ($(rm_reason_text "$(one_line "$bad" | cut -c 1-160)"))"; return 1; }
  cp "$TXROOT/ci-read.rows" "$TXROOT/ci-checks"
  gh_whole "$TXROOT/ci-st" api "repos/$repo/commits/$tip/status" --jq "$GH_Q_STATUS" || {
    RM_CI_UNREAD=yes; RM_REASON="Merge-Engine ci: GitHub could not be read for the commit statuses of the tip ($(rm_reason_text "$GH_UNREAD"))"; return 1; }
  st=$(cat "$TXROOT/ci-st.rows")
  total=${st#*|}; st=${st%%|*}
  case "$total" in ''|*[!0-9]*) RM_CI_UNREAD=yes; RM_REASON="Merge-Engine ci: GitHub could not be read for the commit statuses of the tip (a count that is not a number: $(rm_reason_text "$(one_line "$total" | cut -c 1-60)"))"; return 1;; esac
  case "$st" in success|pending|failure|error) ;; *) RM_CI_UNREAD=yes; RM_REASON="Merge-Engine ci: GitHub could not be read for the commit statuses of the tip (an unknown state: $(rm_reason_text "$(one_line "$st" | cut -c 1-60)"))"; return 1;; esac
  gh_whole "$TXROOT/ci-wf" api "repos/$repo/actions/runs?head_sha=$tip&per_page=100" --paginate --jq "$GH_Q_RUNS" || {
    RM_CI_UNREAD=yes; RM_REASON="Merge-Engine ci: GitHub could not be read for the workflow runs of the tip ($(rm_reason_text "$GH_UNREAD"))"; return 1; }
  bad=$(awk -F'|' -v st="^($GH_RUN_STATUS)\$" -v cc="^($GH_CONCLUSION)\$" '
    NF != 2 { print "a workflow run that is not status|conclusion: " $0; exit }
    $1 !~ st { print "an unknown status of a workflow run: " $1; exit }
    $2 == "" && $1 != "completed" { next }
    $2 !~ cc { print "an unknown conclusion of a workflow run: " ($2 == "" ? "none, while completed" : $2); exit }' "$TXROOT/ci-wf.rows")
  [ -z "$bad" ] || { RM_CI_UNREAD=yes; RM_REASON="Merge-Engine ci: GitHub could not be read for the workflow runs of the tip ($(rm_reason_text "$(one_line "$bad" | cut -c 1-160)"))"; return 1; }
  wf=$(cut -d'|' -f1 "$TXROOT/ci-wf.rows")
  # The workflow runs of this commit that failed, by this read: what the listing of the failed runs must agree with
  # before a red is taken for "no workflow run to run again" (rm_train_ci).
  RM_CI_WF_FAILED=$(awk -F'|' '$2 == "failure" || $2 == "timed_out" || $2 == "cancelled"' "$TXROOT/ci-wf.rows" | wc -l | tr -d ' ')
  RM_CI_WF_READ=yes
  : > "$TXROOT/ci-names"
  awk -F'|' -v req="$TXROOT/ci-req" -v names="$TXROOT/ci-names" '
    function trim(x) { sub(/^[ \t]+/, "", x); sub(/[ \t]+$/, "", x); return x }
    function add(list, x) { return list (list == "" ? "" : ", ") x }
    BEGIN {
      while ((getline l < req) > 0) { l = trim(l); if (l == "") continue; n++; pat[n] = l
        if (substr(l, length(l)) == "*") { star[n] = 1; pre[n] = substr(l, 1, length(l) - 1) } else pre[n] = l }
    }
    $0 == "" { next }
    NF < 3 { bad = add(bad, $0); next }
    {
      st = $(NF - 1); cc = $NF; name = trim(substr($0, 1, length($0) - length(st) - length(cc) - 2)); hit = 0
      if (name != "") for (i = 1; i <= n; i++) if (star[i] ? index(name, pre[i]) == 1 : name == pat[i]) { hit = 1; seen[i] = 1 }
      if (st != "completed") { pend = add(pend, name == "" ? "(unnamed)" : name); next }
      if (cc == "success") { if (hit && !(name in counted)) { counted[name] = 1; print name > names } next }
      if (hit) { red = add(red, name " (" cc ")"); next }
      if (cc == "skipped" || cc == "neutral") next
      red = add(red, (name == "" ? "(unnamed)" : name) " (" cc ")")
    }
    END {
      for (i = 1; i <= n; i++) if (!seen[i]) missing = add(missing, pat[i])
      print "bad=" bad; print "red=" red; print "pend=" pend; print "missing=" missing; print "runs=" NR
    }' "$TXROOT/ci-checks" > "$TXROOT/ci-verdict"
  bad=$(sed -n 's/^bad=//p' "$TXROOT/ci-verdict"); red=$(sed -n 's/^red=//p' "$TXROOT/ci-verdict")
  pend=$(sed -n 's/^pend=//p' "$TXROOT/ci-verdict"); missing=$(sed -n 's/^missing=//p' "$TXROOT/ci-verdict")
  [ -z "$bad" ] || { RM_CI_UNREAD=yes; RM_REASON="Merge-Engine ci: a check of the tip could not be read ($(rm_reason_text "$bad"))"; return 1; }
  # Still running (a check or a workflow run not complete), said even when a check is already red: the forge runs no
  # failed job again while its run is in progress (UAK-228 review: a re-run asked then was refused and nobody saw it).
  RM_CI_RUNNING=no
  if [ -n "$pend" ] || printf '%s\n' "$wf" | grep -Eqv '^(completed)?$'; then RM_CI_RUNNING=yes; fi
  [ -z "$red" ] || { RM_CI_RED=$red; RM_REASON="Merge-Engine ci: a check of the tip is red or not a success: $(rm_reason_text "$red")"; return 1; }
  case "$st" in failure|error) RM_REASON="Merge-Engine ci: a commit status of the tip is $st"; return 1;; esac
  if [ -n "$pend" ]; then RM_CI_WAIT=yes; RM_REASON="Merge-Engine ci: waiting for $(rm_reason_text "$pend") to finish on the tip"; return 1; fi
  if [ "$st" = pending ] && [ "$total" -gt 0 ]; then RM_CI_WAIT=yes; RM_REASON='Merge-Engine ci: waiting for a commit status of the tip to finish'; return 1; fi
  if printf '%s\n' "$wf" | grep -Eqv '^(completed)?$'; then
    RM_CI_WAIT=yes; RM_REASON='Merge-Engine ci: waiting for a workflow run of the tip to finish (its checks may not exist yet)'; return 1; fi
  if [ -n "$missing" ]; then
    if [ ! -s "$TXROOT/ci-checks" ]; then RM_CI_WAIT=yes; RM_REASON="Merge-Engine ci: waiting, no check found on the tip yet (required: $(rm_reason_text "$missing"))"; return 1; fi
    RM_REASON="Merge-Engine ci: no check run of the tip matches the required $(rm_reason_text "$missing"), and everything else is complete (required by $RM_CI_REQ_SRC)"; return 1
  fi
  RM_CI_COUNT=$(wc -l < "$TXROOT/ci-names" | tr -d ' ')
  [ "$RM_CI_COUNT" -gt 0 ] || { RM_REASON='Merge-Engine ci: no required check run succeeded on the tip'; return 1; }
  RM_CI_CHECKS=$(sort -u "$TXROOT/ci-names" | tr -d '\r|' | awk 'NR > 1 { printf "; " } { printf "%s", $0 }' | cut -c 1-300)
  return 0
}
# The engine files of a diff may land through the gate (Merge-Engine: ci) when another identity approved the exact tip
# (approval_check, UAK-114), the forge shows every REQUIRED check of that tip green, and, outside sprint mode,
# Review-Independence is `human`. Sprint mode needs no more than the approval.
rm_ci_release() {
  RM_CI_WAIT=no
  [ "$RM_ENGINE" = ci ] || { RM_REASON='Shared resource/CI needs a human'; return 1; }
  [ -n "$APPROVED_BY" ] && [ "$APPROVED_BY" != "$(field "$RECORD" Owner)" ] || {
    RM_REASON='Merge-Engine ci needs the approval of an identity other than the author'; return 1; }
  if [ "$RM_PROJECT_MODE" != sprint ] && [ "$RM_INDEPENDENCE" != human ]; then
    RM_REASON="Merge-Engine ci outside sprint mode needs Review-Independence: human in PROJECT.md (Mode: ${RM_PROJECT_MODE:-unset})"; return 1; fi
  rm_ci_checks "$(field "$RECORD" PR)" "$RM_REVIEWED_TIP" || return 1
  RM_CI_RELEASED=yes
}
# The lines this merge changes in a file the task holds by regions (UAK-204) lie in the task's regions, as lib/regions.py
# finds them in the base tip and in the staged candidate (never what the branch declares), and no region another live
# claim holds is deleted or renamed. Out of scope otherwise, like a file outside Paths: the reason names the hunk.
rm_region_check() {
  local c= out=
  # What other live tasks hold comes from held_norm (lib/done.sh, UAK-226); a harness that sources this file alone loads it.
  command -v held_norm > /dev/null 2>&1 || . "$UAK_BIN/lib/done.sh"
  awk -F'\t' '{ print "self\t" $1 "\t" $2 }' "$TXROOT/merge-regions" > "$TXROOT/merge-region-specs"
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] && [ "$(field "$c" ID)" != "$ID" ] || continue
    held_norm "$c" 2>/dev/null | awk -F'\t' -v l="$(field "$c" ID) ($(field "$c" Owner))" 'NF == 2 { print l "\t" $1 "\t" $2 }' >> "$TXROOT/merge-region-specs"
  done
  out=$(regions_py check --repo "$RM_BUILD" --old "$RM_BASE_TIP" --new :0 --files "$TXROOT/merge-region-files" --specs "$TXROOT/merge-region-specs" --task "$ID") && return 0
  RM_REASON="Change outside the regions of $ID: $(rm_reason_text "$(printf '%s\n' "$out" | head -n 4 | tr '\n' ' ' | sed 's/ $//')")"
  return 1
}
# The read footprint at the merge (UAK-207): the task's Reads compared between the base the reviewed code was built on (the
# merge base of the approved SHA with the base it lands on: what the reviewer saw) and the base it lands on. Run once per
# gate, after the candidate passed every check and before the atomic publish; it reads the gate's clone and changes nothing
# in it, so what lands is exactly what it was without it. A region changed after the approval goes in the record of the
# merge (Reads-Changed:) and in one message to the reviewer and one to the author; the merge is never refused for it.
rm_reads_check() {
  local reads= seen=
  RM_READS_LIST= RM_READS_LINES=
  reads=$(rm_task_value Reads); [ -n "$reads" ] || return 0
  if normalize_paths "$reads" > "$TXROOT/merge-reads" 2>/dev/null; then
    seen=$(git -C "$RM_BUILD" merge-base "$RM_REVIEWED_TIP" "$RM_BASE_TIP" 2>/dev/null) || seen=
    RM_READS_LINES=$(reads_compare "$RM_BUILD" "$seen" "$RM_BASE_TIP" "$TXROOT/merge-reads")
  else
    RM_READS_LINES="READ-UNKNOWN Reads: it does not parse; nothing it names was compared"
  fi
  [ -z "$RM_READS_LINES" ] || RM_READS_LIST=$(printf '%s\n' "$RM_READS_LINES" | reads_summary)
  return 0
}
# A generated file under .uak/bin/lib/ (UAK-213): the scope pass lets in, under ci, a lib file `ci` may release that the
# BASE tip's PROJECT.md declares `Generated:` (exact path, listed once, a plain file added or edited in place). It lands
# without a human only when, besides the check of its content on the merge commit (UAK-148), nothing else could make that
# proof say yes for the wrong reason: every other file the task changes is inside its Paths (nothing let in by
# Additive-Paths or as an empty new file), the task changes neither its generator nor anything beside it, and no other
# live claim holds it. Any doubt is the human's. Why (2026-11-29/30): UAK-166, UAK-163, UAK-211 and UAK-212 were each
# approved and each sent to the human for the dashboard page alone; the person merged four pull requests adding no check.
rm_genlib_scope() {
  local line= gp= cmd= p=
  p=$(head -n 1 "$TXROOT/merge-exempt")
  [ -z "$p" ] || {
    gp=$(head -n 1 "$TXROOT/merge-genlib" | cut -f 1)
    gp=$(rm_reason_text "$gp"); p=$(rm_reason_text "$p")
    RM_REASON="Generated file $gp is under .uak/bin/lib/: it lands without a human only when every other file the task changes is inside its Paths, and $p is not (Additive-Paths or an empty new file). Add $p to the Paths, or the human merges the PR"
    return 1
  }
  awk 'NR % 2 == 0' "$TXROOT/merge-list" > "$TXROOT/genlib-changed"
  cut -f 1 "$TXROOT/merge-generated" > "$TXROOT/genlib-outputs"
  while IFS= read -r line || [ -n "$line" ]; do
    gp=${line%%$'\t'*}; cmd=${line#*$'\t'}
    rm_genlib_guard "$RM_BUILD" "$RM_BASE_TIP" "$gp" "$cmd" "$TXROOT/genlib-changed" "$TXROOT/genlib-outputs" || return 1
    rm_genlib_claims "$gp" || return 1
  done < "$TXROOT/merge-genlib"
  return 0
}
# The generator of a command, read only when the BASE's command is in the one form the guard reads whole; anything else
# goes to the human (fail closed). The form: a plain list of words split at blanks, every character a letter, a digit
# or one of . _ / , : @ % + - (no $, backtick, quote, ; & | < > ( ) * ? [ ] { } ~ \ # = or any other character); an
# optional interpreter first (bash, sh, python, python3, node); then the generator, a file of REF (`./` dropped) that is
# no generated file; then arguments, each a flag (-x, --x) or a file or directory of REF, never . or .. or an absolute
# path. A flag before the generator (`python3 -m mod`, `bash -c`) or a word that is no file or directory of REF (`true`,
# `make pages`, `perl x`) is refused. Why (the first review of UAK-213): the earlier split at blanks and quotes skipped
# words with $ and cut "my scripts/gen.sh" at its blank, so `D=scripts; bash $D/gen.sh pages/head.part` let a
# rewritten generator land as long as one other word named a file. Guarded: the generator and each file argument with
# their directory (a word at the root: every path), each directory argument whole. A changed path (CHANGED, one a line;
# a generated file too: OUTPUTS, the base's generated files, are never generators but are no exception here) that is
# guarded is refused, letter case folded: the proof would run the branch's generator, or a module it imports from
# beside it (scripts/random.py shadows the standard one), and say yes to whatever the branch wrote. Sets RM_REASON.
# UAK-219 (the second review of UAK-213): the guard watches paths, not what a link points to, so a symbolic link of REF
# (mode 120000) that a word is, that a directory above a word is, or that lies under a directory the guard watches (the
# generator's or a file argument's directory, a directory argument) is refused: `bash scripts/link.sh`, the link going
# to ../real/gen.sh and real/ in the Paths, landed a rewritten real/gen.sh and a forged page. A word that starts with -
# is a flag only as written (./-x is a path) and only when it names no path of REF, letter case folded; the first word
# is the interpreter only as written (./bash is a file) and only when REF has no path of that name at its root.
rm_genlib_guard() {
  local repo=$1 ref=$2 gp=$3 cmd=$4 changed=$5 outputs=$6 gens= w= o= t= p= d= why= gen= n=0 IFS=' 	'
  gens="$TXROOT/genlib-gens"; : > "$gens"
  # The character set is spelled out: a range such as a-z depends on the locale.
  case "$cmd" in
    *[!ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._/,:@%+\ \	-]*) why='it has shell syntax or a character outside the plain set';;
  esac
  # Every path of REF with its mode, trees too ("MODE TYPE OBJECT<TAB>PATH"), for the checks of links and names.
  [ -n "$why" ] || git -C "$repo" -c core.quotePath=false ls-tree -r -t --full-tree "$ref" > "$TXROOT/genlib-tree" 2>/dev/null ||
    why="the tree of $BASE does not read"
  [ -n "$why" ] || for w in $cmd; do
    n=$((n + 1)); o=$w
    while :; do case "$w" in ./*) w=${w#./};; *) break;; esac; done
    if [ -z "$gen" ]; then
      [ "$n" != 1 ] || case "$w" in
        bash|sh|python|python3|node)
          if rm_genlib_names "$w"; then why="$o names a file of $BASE, not the interpreter $w"; break; fi
          [ "$o" = "$w" ] || { why="$o is not the interpreter $w: it runs a file of the checkout, and $BASE has none"; break; }
          continue;;
      esac
      case "$o" in -*) why="the flag $o comes before its generator"; break;; esac
    fi
    case "$o" in -*)
      if rm_genlib_names "$o"; then why="$o names a file of $BASE, not a flag"; break; fi
      continue;;
    esac
    w=${w%/}
    case "$w" in ''|.|..|/*|../*|*/..|*/../*|*/.|*/./*|*//*) why="$w is no path inside $BASE"; break;; esac
    p=$(rm_genlib_link "$w" "")
    [ -z "$p" ] || { why="$p is a symbolic link in $BASE: the gate guards a path, not what it points to"; break; }
    t=$(git -C "$repo" cat-file -t "$ref:$w" 2>/dev/null)
    if [ -z "$gen" ]; then
      [ "$t" = blob ] || { why="$w is no file of $BASE"; break; }
      ! grep -qxF -- "$w" "$outputs" || { why="$w is a generated file, not a generator"; break; }
      gen=$w; printf '%s\n' "$w" >> "$gens"
    else
      case "$t" in
        blob) grep -qxF -- "$w" "$outputs" || printf '%s\n' "$w" >> "$gens";;
        tree) printf '%s/\n' "$w" >> "$gens";;
        *) why="$w is no file or directory of $BASE"; break;;
      esac
    fi
    # The directory the guard watches for this word (none for a file at the root: there it watches every path).
    d=$(tail -n 1 "$gens")
    case "$d" in "$w/") ;; "$w") case "$w" in */*) d=${w%/*}/;; *) d=;; esac;; *) d=;; esac
    [ -z "$d" ] || p=$(rm_genlib_link "" "$d")
    [ -z "$p" ] || { why="$p, under $d, is a symbolic link in $BASE: the gate guards a path, not what it points to"; break; }
  done
  [ -n "$why" ] || [ -n "$gen" ] || why='it has no generator'
  [ -z "$why" ] || {
    RM_REASON="Generated file $(rm_reason_text "$gp") is under .uak/bin/lib/ and its command ($(rm_reason_text "$cmd")) names no file of $BASE the gate can hold: $(rm_reason_text "$why"). The gate reads only [bash|sh|python|python3|node] FILE [ARG...], FILE a file of $BASE and each ARG a flag or a file or directory of $BASE, with no shell syntax, no symbolic link on the way and no file named like a flag or like the interpreter: the human merges the PR"
    return 1
  }
  # A line ending in / is a directory the command names: every path under it. A file: its directory (none: every path).
  p=$(awk 'FILENAME == ARGV[1] { g = tolower($0); k = 0
             if (substr(g, length(g), 1) == "/") { dir[g] = 1; next }
             gen[g] = 1
             for (i = length(g); i > 0; i--) if (substr(g, i, 1) == "/") { k = i; break }
             if (k == 0) all = 1; else dir[substr(g, 1, k)] = 1; next }
           { l = tolower($0); hit = all || (l in gen); for (d in dir) if (index(l, d) == 1) hit = 1; if (hit) { print; exit } }' \
         "$gens" "$changed")
  [ -z "$p" ] || {
    RM_REASON="Generated file $(rm_reason_text "$gp") is under .uak/bin/lib/ and the task changes $(rm_reason_text "$p"), its generator or a file beside it ($(rm_reason_text "$(head -n 1 "$gens")"), run by: $(rm_reason_text "$cmd")): the human merges the PR"
    return 1
  }
  return 0
}
# A path of REF, letter case folded, among the paths rm_genlib_guard listed (genlib-tree): status 0 when it is one.
rm_genlib_names() {
  UAK_GL_W=$1 awk -F'\t' 'BEGIN { w = tolower(ENVIRON["UAK_GL_W"]) } tolower($2) == w { f = 1; exit } END { exit !f }' "$TXROOT/genlib-tree"
}
# The first symbolic link of REF (genlib-tree, mode 120000) that is $1 or a directory above it, or that lies under the
# directory $2 (ending in /, letter case folded); nothing when there is none. A quoted path is read without its quote.
rm_genlib_link() {
  UAK_GL_W=$1 UAK_GL_D=$2 awk -F'\t' '
    BEGIN { w = ENVIRON["UAK_GL_W"]; d = tolower(ENVIRON["UAK_GL_D"]); n = split(w, part, "/"); q = ""
            for (i = 1; i <= n; i++) { q = (i == 1 ? part[1] : q "/" part[i]); want[q] = 1 } }
    substr($1, 1, 7) == "120000 " { p = $2; if (substr(p, 1, 1) == "\"") p = substr(p, 2)
      if ((p in want) || (d != "" && index(tolower(p), d) == 1)) { print p; exit } }' "$TXROOT/genlib-tree"
}
# Another live claim ($TX/claims, not this task) whose Paths hold the generated file, whole or by any region, or a
# directory of it: refused. A claim whose Paths do not parse is refused too (nothing says it does not hold it). A # that
# starts no region name stays part of a path (`page.html#10-20`), so each such path counts also as the path before its
# first #. Why (the first review of UAK-213): a claim on `PAGE#10-20` did not stop the release.
rm_genlib_claims() {
  local gp=$1 c=
  command -v held_norm > /dev/null 2>&1 || . "$UAK_BIN/lib/done.sh"
  printf '%s' "$gp" | sed 's/#/\\#/g' > "$TXROOT/genlib-path"
  normalize_paths "$(cat "$TXROOT/genlib-path")" > "$TXROOT/genlib-one" 2>/dev/null || { RM_REASON="Generated file $(rm_reason_text "$gp"): its path does not parse"; return 1; }
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] && [ "$(field "$c" ID)" != "$ID" ] || continue
    if ! held_norm "$c" > "$TXROOT/genlib-norm" 2>/dev/null ||
       ! awk '{ print } index($0, "\t") == 0 && (k = index($0, "#")) > 1 { h = substr($0, 1, k - 1); sub(/\/+$/, "", h); if (h != "") print h }' "$TXROOT/genlib-norm" > "$TXROOT/genlib-held" ||
       overlaps "$TXROOT/genlib-one" "$TXROOT/genlib-held"; then
      RM_REASON="Generated file $(rm_reason_text "$gp") is under .uak/bin/lib/ and $(field "$c" ID), a live claim, holds it in its Paths: the human merges the PR"
      return 1
    fi
  done
  return 0
}
rm_gate_scope() {
  local code= path= additive= owner_t= added= shown=
  normalize_paths "$(rm_task_value Paths)" > "$TXROOT/merge-allowed" || { RM_REASON='Invalid claim Paths'; return 1; }
  # Regions (UAK-204): a file held only by regions is not a whole path; its lines are checked by rm_region_check.
  local tab=; tab=$(printf '\t'); : > "$TXROOT/merge-region-files"
  grep "$tab" "$TXROOT/merge-allowed" > "$TXROOT/merge-regions" || :
  [ ! -s "$TXROOT/merge-regions" ] || { grep -v "$tab" "$TXROOT/merge-allowed" > "$TXROOT/merge-whole" || :; mv "$TXROOT/merge-whole" "$TXROOT/merge-allowed"; }
  # Additive-Paths (PROJECT.md, e.g. `e2e/, tests/`): NEW files there need no reservation; edits still do.
  # Why (UpiixSol): 4 of 11 decisions were "this task adds a new test file outside its Paths", 15 min each.
  : > "$TXROOT/merge-additive"
  additive=-; [ ! -f "$TXROOT/coord-source" ] || additive=$(coord_source_field Additive-Paths -)
  if [ -n "$additive" ] && [ "$additive" != - ]; then
    normalize_paths "$additive" > "$TXROOT/merge-additive" 2>/dev/null || : > "$TXROOT/merge-additive"
  fi
  # Scope = what this merge changes in the CURRENT base (the staged candidate vs RM_BASE_TIP), not Task-Base..tip.
  # Why (Reap buildathon, 6 of 13 merged tasks): a branch that merged origin/main inherited other tasks' files
  # (.env.example, workflows, PROJECT.md) and every one of them was sent to the human queue as "outside Paths".
  # One raw listing gives each file's status (A = new) and staged blob (the empty blob = an empty file), names as
  # they are (-z, no "se\303\261al.txt" quoting). Why (audit): a quoted new src/señal.txt was taken for an edit.
  git -C "$RM_BUILD" diff --cached --no-renames --raw --no-abbrev -z "$RM_BASE_TIP" > "$TXROOT/merge-files" || return 1
  # NUL ends a name; a newline inside one becomes \001, so awk reads one name per line and refuses it below (a name
  # with a \001 of its own is refused the same way).
  tr '\n\000' '\001\n' < "$TXROOT/merge-files" > "$TXROOT/merge-list" || return 1
  # One awk pass over the diff: every file against Paths, Additive-Paths, the shared resources and the fixture rule;
  # the first one out of scope (diff order) is printed as its kind, then its name. Why (UAK-008): the loop ran
  # normalize_paths and one overlaps per reserved path for each file, 1,836 processes for a 200-file branch.
  # A changed file's name is compared as it is (case and accented capitals folded, as Paths are), never read as a
  # Paths pattern. Why (UAK-008): src/app,x.txt was split at its comma and src/app[1].txt cut at its glob, and both
  # passed as inside src/app/.
  # The lists by ENVIRON: awk -v would read the backslashes of a path as escapes.
  # Merge-Engine: ci (UAK-131) releases only the ENGINE subset of the shared list, and only for a path whose every
  # shared match is an engine entry: lock files, migrations, PROJECT.md, hackathon.md, the smoke provenance file,
  # smoke-project and secret-scan stay the human's, as does a path that is an engine file and one of those at once.
  # Why (`uak metrics`, 2026-11-21): 38 of 39 queued tasks were "Shared resource/CI needs a human"; 46 of 104 integrated
  # tasks were built by the gate and landed by a person who added no check.
  RM_CI_RELEASED=no; : > "$TXROOT/merge-released"; rm_merge_engine
  rm_libok_file
  # Generated: files (UAK-148): a path named by the BASE tip's PROJECT.md that is no shared resource of the human is not
  # out of scope; each one is printed to merge-generated (with its command) for rm_generated_check, which holds the content.
  # Under ci a generated file of lib/ that `ci` may release (UAK-213) is printed to merge-genlib too, for rm_genlib_scope;
  # the files let in without Paths (Additive-Paths, an empty new file) go to merge-exempt, which such a release refuses.
  : > "$TXROOT/merge-generated"; : > "$TXROOT/merge-genlib"; : > "$TXROOT/merge-exempt"; RM_GEN_ACCEPTED=
  UAK_SCOPE_SHARED=$UAK_SHARED_RES UAK_SCOPE_GEN="$TXROOT/merge-generated-list" UAK_SCOPE_GENOUT="$TXROOT/merge-generated" \
  UAK_SCOPE_GENLIB="$TXROOT/merge-genlib" UAK_SCOPE_EXEMPT="$TXROOT/merge-exempt" \
  UAK_SCOPE_ENGINE=$RM_ENGINE UAK_SCOPE_RELEASED="$TXROOT/merge-released" UAK_SCOPE_LIBOK="$TXROOT/merge-libok" \
  UAK_SCOPE_ALLOWED="$TXROOT/merge-allowed" UAK_SCOPE_ADDITIVE="$TXROOT/merge-additive" \
  UAK_SCOPE_REGIONS="$TXROOT/merge-regions" UAK_SCOPE_RGNOUT="$TXROOT/merge-region-files" awk '
    function load(f, list,   n, l) { n = 0; while ((getline l < f) > 0) if (l != "") list[++n] = l; close(f); return n }
    function fold(p) {
      gsub("Á", "á", p); gsub("É", "é", p); gsub("Í", "í", p); gsub("Ó", "ó", p); gsub("Ú", "ú", p); gsub("Ü", "ü", p)
      gsub("Ñ", "ñ", p); gsub("À", "à", p); gsub("È", "è", p); gsub("Ì", "ì", p); gsub("Ò", "ò", p); gsub("Ù", "ù", p)
      gsub("Â", "â", p); gsub("Ê", "ê", p); gsub("Î", "î", p); gsub("Ô", "ô", p); gsub("Û", "û", p); gsub("Ç", "ç", p)
      gsub("Ã", "ã", p); gsub("Õ", "õ", p); return tolower(p)
    }
    # overlaps: either one is a prefix directory of the other, or a reserve is the whole repo (.).
    function under(p, list, n,   i) {
      for (i = 1; i <= n; i++) if (list[i] == "." || list[i] == p || index(list[i], p "/") == 1 || index(p, list[i] "/") == 1) return 1
      return 0
    }
    function has(s, list, n,   i) { for (i = 1; i <= n; i++) if (index(s, list[i])) return 1; return 0 }
    # 0 = no shared resource, 1 = a human'"'"'s, 2 = a lib file `ci` may release (see rm_released_lib: a .py or .html of
    # lib/ that nothing the gate loads names). Every other shared match, and every other file of lib/, is a human'"'"'s.
    function shared_kind(s,   i, hit, other, lib, rest, k) {
      hit = 0; other = 0; lib = 0
      for (i = 1; i <= nsh; i++) if (index(s, shared[i])) { hit = 1; if (shared[i] == "/.uak/bin/lib/") lib = 1; else other = 1 }
      if (!hit) return 0
      if (engine && lib && !other) {
        k = index(s, "/.uak/bin/lib/"); rest = substr(s, k + 14); sub(/\/$/, "", rest)
        if (rest != "" && index(rest, "/") == 0 && (rest in relset)) return 2
      }
      return 1
    }
    BEGIN {
      engine = (ENVIRON["UAK_SCOPE_ENGINE"] == "ci"); rel = ENVIRON["UAK_SCOPE_RELEASED"]
      if (engine) { while ((getline l < ENVIRON["UAK_SCOPE_LIBOK"]) > 0) if (l != "") relset[l] = 1; close(ENVIRON["UAK_SCOPE_LIBOK"]) }
      # By the exact path (a case or accent variant is another file) and only once: a path listed twice goes to the human.
      while ((getline l < ENVIRON["UAK_SCOPE_GEN"]) > 0) if ((t = index(l, "\t")) > 1) {
        gk = substr(l, 1, t - 1); if (gk in genset) gdup[gk] = 1; else genset[gk] = l
      }
      close(ENVIRON["UAK_SCOPE_GEN"]); genout = ENVIRON["UAK_SCOPE_GENOUT"]; genlib = ENVIRON["UAK_SCOPE_GENLIB"]
      exempt = ENVIRON["UAK_SCOPE_EXEMPT"]
      na = load(ENVIRON["UAK_SCOPE_ALLOWED"], allow); nd = load(ENVIRON["UAK_SCOPE_ADDITIVE"], add)
      while ((getline l < ENVIRON["UAK_SCOPE_REGIONS"]) > 0) if ((t = index(l, "\t")) > 1) rset[substr(l, 1, t - 1)] = 1
      close(ENVIRON["UAK_SCOPE_REGIONS"]); rgnout = ENVIRON["UAK_SCOPE_RGNOUT"]
      nfx = split("/fixtures/ /testdata/ /__fixtures__/ /test-fixtures/", fx, " ")
      nkeep = split("/contracts/ /types/ /shared-types/ /migrations/ /db/migration/ /.github/ /.uak/", keep, " ")
      # Each is a "*/name/*" pattern on "/path/": "*/*.lock/*" is any ".lock/" (the path starts with a slash).
      nsh = split(ENVIRON["UAK_SCOPE_SHARED"], shared, " ")
      # Under `ci` what judges or guards a merge is never released (workflows, smoke, smoke-project, secret-scan and
      # .githooks/ are shared and not engine above; guard joins them here, and none of them is test data under a
      # fixtures directory). `human` keeps the list as it was.
      # Under ci the whole of .github/ (a composite action a required workflow calls, CODEOWNERS) and guard go to a human too
      # (the path is folded to lower case before this match, so any letter case is caught).
      if (engine) {
        shared[++nsh] = "/.uak/bin/guard/"; shared[++nsh] = "/.github/"
        keep[++nkeep] = "/.githooks/"; keep[++nkeep] = "/.uak/bin/guard/"
      }
    }
    NR % 2 == 1 { n = split($0, m, " "); st = m[n]; blob = m[4]; omode = substr(m[1], 2); nmode = m[2]; next }
    {
      path = $0
      if (index(path, "\001") || index(path, "\r")) { print "newline"; print ""; exit }
      # Shared resources first, so the reason says what it really is (MLB: the smoke provenance file, written by
      # init-smoke, was reported as "outside Paths"). Test data is not a shared resource (Hacktoberfest: a fixture
      # repo migrations/*.sql went to the human), only when the fixture directory holds the shared-looking path:
      # db/migration/fixtures/V9__x.sql is still a migration (Flyway scans db/migration recursively). Why (audit, Oct 2026).
      lp = "/" tolower(path) "/"; fixture = 0
      for (i = 1; i <= nfx; i++) if ((k = index(lp, fx[i])) && !has(substr(lp, 1, k - 1) "/", keep, nkeep)) fixture = 1
      sk = fixture ? 0 : shared_kind(lp)
      # A symlink (mode 120000, before or after) is never a released file: a released name linked to a loaded file
      # would put that file on the allowlist by its name.
      if (sk == 2 && (nmode == "120000" || omode == "120000")) sk = 1
      if (sk == 1 || (sk == 2 && !engine)) { print "shared"; print path; exit }
      if (sk == 2) print path >> rel
      p = fold(path)
      if (under(p, allow, na)) next
      # Held by regions only: an edit of the file with its mode kept, checked line by line after this pass.
      if (p in rset) {
        if (st != "M" || omode != nmode || nmode == "120000") { print "regionfile"; print path; exit }
        print path "\t" p >> rgnout; next
      }
      # A generated file: only one the human did not keep (sk 0: no shared resource, and never .github/ or guard), never a
      # symlink; its content is checked against its command after the merge, not trusted here.
      # Only a plain file, added or edited with its mode kept (a deletion or a mode change goes to the human).
      # Or, under ci, a lib file `ci` may release (sk 2: a .py or .html of the base that nothing the gate loads names, never
      # a symlink), on the conditions rm_genlib_scope checks after this pass (UAK-213).
      if ((sk == 0 || sk == 2) && (path in genset) && !(path in gdup) && nmode == "100644" && (st == "A" || (st == "M" && omode == nmode)) &&
          index(lp, "/.github/") == 0 && index(lp, "/.uak/bin/guard/") == 0) {
        if (!(path in genseen)) { genseen[path] = 1; print genset[path] >> genout; if (sk == 2) print genset[path] >> genlib }
        next
      }
      # A new EMPTY file (package marker such as __init__.py, .gitkeep) changes no behavior of other tasks: the empty
      # blob, SHA-1 or SHA-256. Why (MLB hackathon): an empty app/__init__.py and analysis/__init__.py sent two merges to the human.
      if (st == "A" && (under(p, add, nd) || blob == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391" ||
          blob == "473a0f4c3be8a93681a267e3b1e9a7dcda1185436fe141f7749120a303721813")) { print path >> exempt; next }
      print (st == "A" ? "added" : "edit"); print path; exit
    }' "$TXROOT/merge-list" > "$TXROOT/merge-verdict" || { RM_REASON='Scope check failed'; return 1; }
  { IFS= read -r code; IFS= read -r path; } < "$TXROOT/merge-verdict"
  case "$code" in
    '') [ ! -s "$TXROOT/merge-region-files" ] || rm_region_check || return 1
        [ ! -s "$TXROOT/merge-genlib" ] || rm_genlib_scope || return 1
        [ ! -s "$TXROOT/merge-released" ] || rm_ci_release || return 1
        # The generated files let in by their command, for the record of the merge (Generated-Accepted:).
        RM_GEN_ACCEPTED=$(cut -f 1 "$TXROOT/merge-generated" | tr '\n' ' ' | sed 's/ $//')
        return 0;;
    regionfile) RM_REASON="Region claim on $(rm_reason_text "$path"): regions allow editing lines of the file, not adding, deleting, renaming it or changing its mode (claim it whole)"; return 1;;
    newline) RM_REASON='Path with newline not supported'; return 1;;
    shared) RM_REASON="Shared resource/CI needs a human: $(rm_reason_text "$path")"; return 1;;
  esac
  added=no; [ "$code" != added ] || added=yes
  # The verdict reads the raw name; only what the reason shows of it is cleaned (UAK-323).
  shown=$(rm_reason_text "$path")
  if printf '%s' "$path" | grep -Eq '(^|/)(__pycache__|node_modules|\.pytest_cache|\.next|dist|build|target|\.gradle)/|\.pyc$|\.class$|(^|/)\.DS_Store$'; then
    RM_REASON="Generated file committed: $shown. Remove it from the branch (git rm -r --cached $shown), add the pattern to .gitignore, push, and ask for review again"
  elif [ "$added" = yes ] && owner_t=$(rm_path_owner "$path") && [ -n "$owner_t" ] &&
       case "$(field "$TX/tasks/$(printf '%s' "$owner_t" | sed "s/^ (Paths of //;s/)\$//").md" State)" in INTEGRATED|CANCELLED) false;; *) true;; esac; then
    # Only while that task is still to merge: "merge it first" for an integrated task loops (audit, Oct 2026).
    # A stacked branch carries a dependency's new file. Why (Hacktoberfest): HACK-010 and HACK-021 merged their
    # dependency's branch, and its fixture went to the human queue as this task's file.
    owner_t=${owner_t#' (Paths of '}; owner_t=${owner_t%')'}
    RM_REASON="New file outside Paths: $shown belongs to $owner_t (its Paths), carried by a branch merge. Merge $owner_t first, then git merge --no-edit origin/$BASE here and uak merge $ID again"
  elif [ "$added" = yes ]; then
    RM_REASON="New file outside Paths: $shown. Move it into the task's Paths, or a human adds its dir to Additive-Paths in PROJECT.md (new files there need no reservation)"
  else
    RM_REASON="Edits a file outside Paths: $shown$(rm_path_owner "$path"). Revert that file on the branch (git checkout origin/$BASE -- $shown), or the human merges the PR"
  fi
  return 1
}
# The candidate is a fresh clone: no .venv, no node_modules, no git-ignored data. The gate puts the worktree's
# (or the main checkout's) virtualenv first on PATH and exports UAK_MAIN_CHECKOUT for project scripts.
# Why (MLB hackathon): 6 of 17 human-queue entries were "Smoke red" because the clone had no Python env;
# agents worked around it with PATH=<main>/.venv/Scripts:$PATH by hand.
rm_gate_env() {
  local v=
  RM_MAIN=$(cd "$ROOT" && cd "$(git rev-parse --git-common-dir)/.." 2>/dev/null && pwd -P) || RM_MAIN=$ROOT
  RM_GATE_PATH=$PATH
  for v in "$ROOT/.venv" "$RM_MAIN/.venv" "$ROOT/venv" "$RM_MAIN/venv"; do
    if [ -d "$v/Scripts" ]; then RM_GATE_PATH="$v/Scripts:$PATH"; break; fi
    if [ -d "$v/bin" ]; then RM_GATE_PATH="$v/bin:$PATH"; break; fi
  done
  # A port of its own: Verify that starts the app reads $UAK_PORT; the main checkout has none, and a worktree's may be serving.
  # Above the worktree range (8100-8990) so the gate never meets a task's server. Why (Hacktoberfest): an
  # approved e2e task went to the human queue with "no UAK_PORT" from a merge run in the main checkout.
  # A free pair: a server left by an earlier gate (npm run dev &) would answer this gate's e2e with old code. Above
  # UAK_PORT_BASE's range when the team moved it. Why (audit, Oct 2026): the port was never probed.
  local gbase=9100 gtry=0
  case "${UAK_PORT_BASE:-}" in ''|*[!0-9]*) ;; *) gbase=$((UAK_PORT_BASE + 1000));; esac
  RM_GATE_PORT=$(( gbase + ($$ % 80) * 10 ))
  # Not on Windows: there a connect to a closed port retries for ~2 s, and wt stop's netstat clears the port after.
  case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) gtry=40;; esac
  while [ "$gtry" -lt 40 ] && { (exec 3<>"/dev/tcp/127.0.0.1/$RM_GATE_PORT") 2>/dev/null || (exec 3<>"/dev/tcp/127.0.0.1/$((RM_GATE_PORT + 1))") 2>/dev/null; }; do
    RM_GATE_PORT=$((RM_GATE_PORT + 10)); [ "$RM_GATE_PORT" -lt "$((gbase + 800))" ] || RM_GATE_PORT=$gbase; gtry=$((gtry + 1))
  done
  [ -z "${RM_BUILD:-}" ] || rm_gate_node
}
# Servers a Verify left running on the gate's ports (npm run dev &) are stopped, as wt stop does for a worktree.
# Why (audit, Oct 2026): they outlived the deleted candidate and a later gate on the same port tested old code.
rm_gate_stop() {
  [ -n "${RM_BUILD:-}" ] && [ -d "$RM_BUILD" ] && [ -f "$UAK_BIN/wt" ] || return 0
  printf 'UAK_PORT=%s\n' "$RM_GATE_PORT" > "$RM_BUILD/.uak-env"
  (cd "$RM_BUILD" && bash "$UAK_BIN/wt" stop) > /dev/null 2>&1 || true
  rm -f "$RM_BUILD/.uak-env"
  # Also anything still running inside the candidate (its working directory is there): a server on another port, a
  # watcher. Why (macOS CI): the port lookup missed a server Verify had started in the background.
  local b= pid=
  b=$(cd "$RM_BUILD" && pwd -P) || return 0
  if [ -d /proc/self ]; then
    for pid in $(ls /proc 2>/dev/null | grep -E '^[0-9]+$'); do
      [ "$pid" != "$$" ] || continue
      case "$(readlink "/proc/$pid/cwd" 2>/dev/null)" in "$b"|"$b"/*) kill "$pid" 2>/dev/null;; esac
    done
  elif command -v lsof >/dev/null 2>&1; then
    lsof -a -d cwd -Fpn 2>/dev/null | awk -v b="$b" '/^p/ { p = substr($0, 2) } /^n/ { n = substr($0, 2); if (n == b || index(n, b "/") == 1) print p }' |
      while IFS= read -r pid; do [ "$pid" = "$$" ] || kill "$pid" 2>/dev/null; done
  fi
  return 0
}
# Node packages for the candidate: each package.json (up to 2 levels deep) gets a copy of the worktree's or the main
# checkout's node_modules when its lockfile is identical; a changed lockfile gets `npm ci`. Why (MLB hackathon): 3 merges
# went to the human queue with "vitest: command not found" though Verify had passed in the worktree.
# Never a link to the checkout's folder (UAK-486): the project's smoke, a Verify and a generator run in the candidate, and
# `npm ci` in one of them empties node_modules through a link. The merge was green and the person had no packages left.
# This link (a junction on Windows) is only for one inside a copied folder, made again to its place in the candidate.
rm_link_dir() { # $1 existing dir, $2 link path
  case "$(uname -s 2>/dev/null)" in
    MINGW*|MSYS*|CYGWIN*) command -v cygpath >/dev/null 2>&1 &&
      # No path conversion: Git Bash rewrote cmd's arguments and mklink said "Invalid switch".
      MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' cmd /c mklink /J "$(cygpath -w "$2")" "$(cygpath -w "$1")" >> "$TXROOT/gate-node.log" 2>&1 && [ -e "$2" ];;
    *) ln -s "$1" "$2" 2>/dev/null;;
  esac
}
# Makes one node_modules, a real folder that shares nothing with a checkout. $4 says for whom:
#   next   a package that names `next`: `npm ci` for a package-lock.json with npm on PATH, else (or when npm ci fails) a
#          copy of the node_modules whose lockfile is the same. Returns 1, nothing done, for a package that does not name it.
#   copy   any other package: that copy, and no npm.
#   regen  the worktree of a regeneration ($TXROOT/regen): a copy of the candidate's own folder.
# gate-node.log gets one line: how it was made and the seconds, or why it was not. A copy that stops (a full disk, no
# permission) is removed whole: no half folder and no link in its place, and the red smoke's reason quotes that line.
# A folder that was made is listed in gate-folders (rm_regenerate reads it), not in gate-links: those the exit cleanup unlinks.
# A member of a workspace with no lockfile of its own gets nothing here: it finds its packages in the folder above.
# The links inside a copy: one that climbs no higher than the candidate stays as it is. Any other is followed in the
# checkout: a place of the checkout (a workspace member, `file:`) becomes the same place of the candidate, or the link is
# taken out, with a line, when the candidate has none; a place outside every checkout (a store) is linked by its full path.
# Why (black boxes, 2026-12-11): "Next 16 Turbopack refuses a node_modules symlink outside the project root, so next dev
# answers 500 and every web task fails smoke".
rm_gate_node_copy() { # $1 the package's folder in the candidate (empty: its root), $2 its lockfile (regen: empty), $3 a link that leads out (then no npm), $4 next|copy|regen
  local at="${1:+$1/}" dst= src= t0= rc= err= cperr= npm= why= cow= to=$RM_BUILD who='its commands cannot find their packages'
  local win= l= rel= v= t= up= n= m= sp= bp= wp= mp=
  case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) win=yes;; esac
  [ "$4" != regen ] || to="$TXROOT/regen"
  dst="$to/${at}node_modules"
  # A key "next" of the top level's dependencies or devDependencies, however the JSON is laid out (no jq, no node).
  [ "$4" != next ] || LC_ALL=C awk '
    { line = $0
      while (match(line, /"([^"\\]|\\.)*"|[][{}:,]/)) {
        tok = substr(line, RSTART, RLENGTH); line = substr(line, RSTART + RLENGTH)
        if (tok == "{" || tok == "[") { depth++; if (depth == 2) inside = (tok == "{" && sect) }
        else if (tok == "}" || tok == "]") { if (depth == 2) inside = 0; depth-- }
        else if (tok == ",") { if (depth == 1) sect = 0 }
        else if (tok == ":") {
          if (depth == 1) sect = (last == "\"dependencies\"" || last == "\"devDependencies\"")
          if (depth == 2 && inside && last == "\"next\"") found = 1
        } else last = tok
      } }
    END { exit !found }' < "$RM_BUILD/${at}package.json" 2>/dev/null || return 1
  [ "$4" != next ] || who='next cannot find its packages'
  if [ -L "$dst" ]; then
    printf 'node: %snode_modules not made, %s: the branch commits a link there that leads nowhere\n' "$at" "$who" >> "$TXROOT/gate-node.log"
    return 0
  fi
  [ -z "$3" ] || npm="; npm ci not run beside the link $3, which leads out of the candidate"
  if [ "$4" = next ] && [ -z "$3" ] && [ "$2" = package-lock.json ] && command -v npm >/dev/null 2>&1; then
    t0=$SECONDS
    # --prefix . as in rm_gate_node. HUSKY=0: a `prepare` that runs husky would put its hooks on the clone the gate commits in.
    # The gate's bounded runner (no stdin; its log is moved so a later reason does not quote it), at most 900 s.
    rm_regen_run "$RM_BUILD/${1:-.}" 'HUSKY=0 exec npm ci --prefix . --prefer-offline --no-audit --no-fund --loglevel=error' 900; rc=$?
    mv -f "$TXROOT/gate-regenerate.log" "$TXROOT/gate-npm.log" 2>/dev/null
    if [ "$rc" = 0 ] && [ -d "$dst" ] && [ ! -L "$dst" ]; then
      printf '%s\n' "$dst" >> "$TXROOT/gate-folders"
      printf 'node: %snode_modules made by npm ci in %s s\n' "$at" "$((SECONDS - t0))" >> "$TXROOT/gate-node.log"
      return 0
    fi
    # Without the words rm_gate_log looks for (error, fail, exit): after a copy that worked, the reason is the smoke's line.
    if [ "$RM_REGEN_LATE" = yes ]; then npm="; npm ci stopped at its limit of 900 s"; else npm="; npm ci gave $rc after $((SECONDS - t0)) s"; fi
    err=$(grep -Ev '^[[:space:]]*$' "$TXROOT/gate-npm.log" | head -n 1 | tr -d '\r' | cut -c 1-100)
    rm -rf "$dst"
  fi
  why="no node_modules with the same $2"
  bp=$(cd "$RM_BUILD" && pwd -P); wp=$(cd "$ROOT" && pwd -P); mp=$(cd "$RM_MAIN" && pwd -P)
  for src in "$ROOT/$at" "$RM_MAIN/$at"; do
    if [ "$4" = regen ]; then src="$RM_BUILD/$at"
    else [ -d "${src}node_modules" ] && [ "$(tr -d '\r' < "${src}$2" | cksum)" = "$(tr -d '\r' < "$RM_BUILD/$at$2" | cksum)" ] || continue; fi
    # Copy-on-write only when a trial on one file works: an old cp, another disk or file system gets the plain copy.
    case "$(uname -s 2>/dev/null)" in Darwin) cow=-c;; *) cow=--reflink=auto;; esac
    cp "$cow" "${src}${2:-package.json}" "$TXROOT/gate-cp-trial" 2>/dev/null || cow=
    t0=$SECONDS
    # "/.": the content, also when the checkout's node_modules is a link. -P: links inside stay links. head ends at the
    # first error, and cp at its next one: a full disk is not tried again for each of thousands of files.
    # winsymlinks:lnk: Git Bash would copy all that a junction leads to; the loop below makes each one again.
    cperr=$([ -z "$win" ] || export MSYS=winsymlinks:lnk; mkdir -p "$dst" 2>&1 && { LC_ALL=C cp ${cow:+"$cow"} -RP "${src}node_modules/." "$dst/" 2>&1 | head -n 1; exit "${PIPESTATUS[0]}"; }); rc=$?
    # A read-only folder in it would outlive every rm -rf. The copy is a real folder and chmod -R follows no link in it.
    chmod -R u+w "$dst" 2>/dev/null
    if [ "$rc" = 0 ]; then
      sp=$(cd "${src}node_modules" && pwd -P)
      find "${src}node_modules/." -type l -print0 2>/dev/null | while IFS= read -r -d '' l; do
        rel=${l#"${src}node_modules/./"}; v=$(readlink "$l" 2>/dev/null)
        # The common link (.bin, a member, pnpm's own) costs one readlink: relative, and its leading ../ stay in the candidate.
        if [ -z "$win" ]; then
          case "$v" in (''|/*|*[!./]*/../*|*[!./]*/..) ;; (*)
            t=$v; up="/${at}node_modules/$rel"; up=${up%/*}
            while :; do case "$t" in
              (../*) [ -n "$up" ] || break; up=${up%/*}; t=${t#../};;
              (..) [ -n "$up" ] || break; t=;;
              (./*) t=${t#./};;
              (*) continue 2;;
            esac; done;;
          esac
        fi
        case "$v" in (/*) t=$v;; (*) t="${l%/*}/$v";; esac
        n=0; while [ -L "$t" ] && [ "$n" -lt 40 ]; do n=$((n + 1)); m=$(readlink "$t"); case "$m" in (/*) t=$m;; (*) t="${t%/*}/$m";; esac; done
        if [ -d "$t" ]; then t=$(cd "$t" && pwd -P); else m=$(cd "${t%/*}" 2>/dev/null && pwd -P) && t="$m/${t##*/}"; fi
        case "$t/" in
          ("$sp"/*) m="$dst${t#"$sp"}";;
          ("$bp"/*) m="$to${t#"$bp"}";;
          ("$wp"/*) m="$to${t#"$wp"}";;
          ("$mp"/*) m="$to${t#"$mp"}";;
          (*) m=$t; [ -e "$t" ] || continue;;
        esac
        rm -rf "${dst:?}/${rel:?}"   # the link itself: no slash at its end
        if [ ! -e "$m" ]; then
          printf 'node: %snode_modules/%s taken out: it leads to %s, which the candidate does not have\n' "$at" "$rel" "$t" >> "$TXROOT/gate-node.log"
        elif [ -n "$win" ] && [ ! -d "$m" ]; then cp -L "$m" "$dst/$rel" 2>/dev/null
        else rm_link_dir "$m" "$dst/$rel"; fi
      done
      [ "$4" = regen ] || printf '%s\n' "$dst" >> "$TXROOT/gate-folders"
      printf 'node: %snode_modules copied from %s in %s s (cp %s-RP)%s\n' "$at" "$src" "$((SECONDS - t0))" "${cow:+$cow }" "$npm" >> "$TXROOT/gate-node.log"
      return 0
    fi
    rm -rf "$dst"
    why="the copy stopped: ${cperr##*: }"
    [ "$4" != regen ] || break
  done
  printf 'node: %snode_modules not made, %s: %s%s\n' "$at" "$who" "$why" "$npm${err:+ ($err)}" >> "$TXROOT/gate-node.log"
  return 0
}
# While npm runs here the candidate holds no link that leads out of it. `npm ci` empties the node_modules of its folder and
# of every workspace member, through a link too (npm 10.8.2, lib/commands/ci.js), and a link could lead to the person's
# checkout: a merge emptied it. The gate makes none (UAK-486), and npm is not run at all beside one it did not make
# (committed, or left by a smoke). Every folder npm makes comes first, a folder before those inside it, as npm ci of a
# workspace empties its members; the copies come last, only where there is still no folder. So a member's `prepare` that
# uses a tool of the folder above does not find it when that folder is a copy: it is made after.
# The step runs again on the same candidate (a conflict regenerated, each task of a train). A folder is made once for a
# candidate, and again only when its package.json or its lockfile is no longer the one it was made for (gate-node-made).
rm_gate_node() {
  local pj= d= lock= src= nm= l= t= f= pass= out= same= top= sum= made="$TXROOT/gate-node-made"
  if [ -s "$made" ]; then
    while IFS=$'\t' read -r sum lock nm; do
      case "$nm" in "$RM_BUILD"/*) ;; *) continue;; esac
      [ "$sum" != "$(cat "${nm%/*}/package.json" "${nm%/*}/$lock" 2>/dev/null | cksum)" ] || { printf '%s\t%s\t%s\n' "$sum" "$lock" "$nm"; continue; }
      rm -rf "${nm:?}"
    done < "$made" > "$made.kept"
    mv -f "$made.kept" "$made"
  fi
  git -C "$RM_BUILD" ls-files -- 'package.json' '*/package.json' '*/*/package.json' 2>/dev/null | grep -v node_modules |
    awk -F/ '{ print NF "\t" $0 }' | LC_ALL=C sort -n | cut -f 2- > "$TXROOT/gate-node-folders"
  : > "$TXROOT/gate-node-copies"   # what the second pass reads: the packages whose folder in a checkout has the same lockfile
  top=$(cd "$RM_BUILD" && pwd -P) || return 0
  for pass in folders copies; do
    while IFS= read -r pj; do
      d=$(dirname "$pj"); [ "$d" != . ] || d=
      nm="$RM_BUILD/${d:+$d/}node_modules"
      rmdir "$nm" 2>/dev/null   # an empty folder is what npm ci of a folder above leaves of a member's: made again
      [ ! -e "$nm" ] || continue
      lock=
      for f in package-lock.json pnpm-lock.yaml yarn.lock bun.lockb npm-shrinkwrap.json; do [ -f "$RM_BUILD/${d:+$d/}$f" ] && { lock=$f; break; }; done
      [ -n "$lock" ] || continue
      [ "$pass" = folders ] || { rm_gate_node_copy "$d" "$lock" '' copy; continue; }
      # Nothing is at this path: what is found there from now on was made for these two files.
      printf '%s\t%s\t%s\n' "$(cat "$RM_BUILD/${d:+$d/}package.json" "$RM_BUILD/${d:+$d/}$lock" 2>/dev/null | cksum)" "$lock" "$nm" >> "$made"
      # Each pattern below has its opening parenthesis: without it bash 3.2 (macOS) cannot parse this file.
      out=$(find "$RM_BUILD" \( -name .git -o -name node_modules -type d \) -prune -o -type l -print 2>/dev/null |
        while IFS= read -r l; do
          t=$(cd "$l" 2>/dev/null && pwd -P) || continue
          case "$t/" in ("$top"/*) ;; (*) printf '%s' "${l#"$RM_BUILD"/}"; break;; esac
        done)
      ! rm_gate_node_copy "$d" "$lock" "$out" next || continue
      same=no
      for src in "$ROOT/${d:+$d/}" "$RM_MAIN/${d:+$d/}"; do
        # Ignoring CR: a Windows checkout (core.autocrlf) has the same lockfile with other line ends.
        [ -d "${src}node_modules" ] && [ "$(tr -d '\r' < "${src}$lock" | cksum)" = "$(tr -d '\r' < "$RM_BUILD/${d:+$d/}$lock" | cksum)" ] || continue
        same=yes; printf '%s\n' "$pj" >> "$TXROOT/gate-node-copies"; break
      done
      [ "$same" = no ] || continue
      printf 'node: no node_modules with the same %s for %s\n' "$lock" "${d:-.}" >> "$TXROOT/gate-node.log"
      [ "$lock" = package-lock.json ] && command -v npm >/dev/null 2>&1 || continue
      if [ -n "$out" ]; then
        printf 'node: npm ci not run for %s beside the link %s, which leads out of the candidate\n' "${d:-.}" "$out" >> "$TXROOT/gate-node.log"
        continue
      fi
      # --prefix .: in a folder that a package.json above lists in "workspaces", npm would work on the folder above.
      (cd "$RM_BUILD/${d:-.}" && npm ci --prefix . --no-audit --no-fund --loglevel=error) < /dev/null >> "$TXROOT/gate-node.log" 2>&1 || true
    done < "$TXROOT/gate-node-$pass"
  done
  return 0
}
# `Gate-Files: PATH, PATH` in the base's PROJECT.md (UAK-460): git-ignored files a smoke or a Verify needs (local.properties,
# .env), each COPIED into the candidate, mode 600, from the owner's worktree, else from the main checkout, only while the smoke
# or the Verify runs: a generator never sees them, as what it writes is committed. Never a link: a Verify is the branch's
# code, and through a link it would write the person's own file. The copy is made from one of the gate's own ($TXROOT/
# gate-files.d), which rm_gate_hide reads afterwards: the person or the Verify can change the file meanwhile.
# $TXROOT/gate-files lists what is in (PATH<TAB>THE GATE'S COPY), gate-files.log says it for the kept log: a path, never content.
# Skipped, with a line there: a path that is absolute, climbs or is Git's or the gate's own; one tracked or not ignored in
# the candidate; one absent, a folder, a device or a pipe (never opened), over 1 MB, or a link that leads out of the two
# checkouts (one inside them is followed: `wt new` leaves one). The list is read from the base only (never the branch).
rm_gate_files() {
  local tab=$'\t' list= p= at= w= real= src= why= top= dst= here= common= n= from= snap= k=0 link=
  : > "$TXROOT/gate-files"; : > "$TXROOT/gate-files.log"; rm -rf "$TXROOT/gate-files.d"
  uak_cfg_var "$TXROOT/merge-engine-project" Gate-Files -; list=$CFG
  [ "$list" != - ] || return 0
  top=$(cd "$RM_BUILD" && pwd -P) && (umask 077; mkdir -p "$TXROOT/gate-files.d") || {
    printf 'Gate-Files: skipped: the gate could not make its folder for them\n' > "$TXROOT/gate-files.log"; return 0; }
  common=$(cd "$RM_MAIN" 2>/dev/null && CDPATH= cd -- "$(git rev-parse --git-common-dir 2>/dev/null)" && pwd -P) || common=
  # The Worktree on claims is text anyone can push: only a worktree of this repository is read.
  at=$(field "${RECORD:-}" Worktree 2>/dev/null) || at=
  here=$( [ -n "$common" ] && [ -n "$at" ] && [ -e "$at/.git" ] && cd "$at" 2>/dev/null && pwd -P) || here=
  [ -z "$here" ] || [ "$(cd "$here" && CDPATH= cd -- "$(git rev-parse --git-common-dir 2>/dev/null)" && pwd -P)" = "$common" ] || here=
  printf '%s\n' "$list" | tr ',' '\n' > "$TXROOT/gate-files.want"
  while IFS= read -r p || [ -n "$p" ]; do
    p=${p#"${p%%[!$tab ]*}"}; p=${p%"${p##*[!$tab ]}"}
    [ -n "$p" ] || continue
    why= src= link= dst="$RM_BUILD/$p"
    case "/$(printf '%s' "$p" | tr 'A-Z' 'a-z')/" in
      //*|/[a-z]:*|*\\*|*[[:cntrl:]]*) why='not a path from the top of the project';;
      *[!/]//) why='it is a folder: name each file';;
      */../*|*/./*|*//*) why='not a plain path';;
      */.git/*|*/.uak-env/*) why='a file of Git or of the gate';;
    esac
    if [ -n "$why" ]; then :
    elif [ -n "$(git -C "$RM_BUILD" --literal-pathspecs ls-files -- "$p" 2>/dev/null | head -n 1)" ]; then why='it is tracked, so the candidate has its own'
    elif ! real=$(cd "$(dirname "$dst")" 2>/dev/null && pwd -P); then why='its folder is not in the candidate'
    elif case "$real/" in "$top"/*) false;; esac; then why='its folder leads out of the candidate'
    elif [ -e "$dst" ] || [ -L "$dst" ]; then why='the candidate has something there'
    elif ! git -C "$RM_BUILD" check-ignore -q -- "$p" 2>/dev/null; then why='Git does not ignore it in the candidate'
    else
      why='no such file in the worktree of the owner or in the main checkout'
      for w in "$here" "$RM_MAIN"; do
        [ -n "$w" ] || continue
        if [ ! -f "$w/$p" ]; then
          if [ -d "$w/$p" ]; then why='it is a folder: name each file'
          elif [ -e "$w/$p" ]; then why='it is not a regular file'
          elif [ -L "$w/$p" ]; then why='it is a link that leads to no file'; fi
          continue
        fi
        # Where the file really is: `wt new` leaves a link to the main checkout's .env in a worktree.
        real="$w/$p"; n=0
        while [ -L "$real" ] && [ "$n" -lt 9 ]; do
          n=$((n + 1)); from=$(readlink "$real")
          case "$from" in /*) real=$from;; *) real="$(dirname "$real")/$from";; esac
        done
        real="$(cd "$(dirname "$real")" 2>/dev/null && pwd -P)/$(basename "$real")"
        case "$real" in
          "$common"/*) ;;
          "${here:-$RM_MAIN}"/*|"$RM_MAIN"/*) [ -L "$real" ] || { src=$real; [ ! -L "$w/$p" ] || link=' (of the file its link leads to)'; break; };;
        esac
        why='it leads out of the checkout'
      done
      if [ -n "$src" ]; then
        k=$((k + 1)); snap="$TXROOT/gate-files.d/$k"; why=
        # Read once, and no more than the bound. `set -C`: written to a new file only, never through something already there.
        if ! (umask 077; set -C; head -c 1048577 "$src" > "$snap") 2>/dev/null; then why='it could not be read'
        elif [ "$(wc -c < "$snap")" -gt 1048576 ]; then rm -f "$snap"; why='it is larger than 1 MB'
        else
          # Listed first: what is in the candidate is always in the list, also when the gate is stopped here.
          printf '%s\t%s\n' "$p" "$snap" >> "$TXROOT/gate-files"
          (umask 077; set -C; cat "$snap" > "$dst") 2>/dev/null || why='it could not be copied'
        fi
      fi
    fi
    if [ -n "$why" ]; then printf 'Gate-Files: %s skipped: %s\n' "$(rm_reason_text "$p")" "$why"
    else printf 'Gate-Files: %s is in the candidate, a copy%s\n' "$(rm_reason_text "$p")" "$link"; fi >> "$TXROOT/gate-files.log"
  done < "$TXROOT/gate-files.want"
  return 0
}
# Takes the copies out again: never what a link the Verify left there leads to, and nothing outside the candidate.
rm_gate_files_out() {
  local p= src= top= real=
  top=$(cd "$RM_BUILD" 2>/dev/null && pwd -P) || return 0
  while IFS=$'\t' read -r p src; do
    real=$(cd "$(dirname "$RM_BUILD/$p")" 2>/dev/null && pwd -P) || continue
    case "$real/" in "$top"/*) rm -f "$RM_BUILD/$p";; esac
  done < "$TXROOT/gate-files"
  return 0
}
# FILE (a log of the gate's temp folder) without the text of the Gate-Files: a Verify can print its .env, and a red gate keeps
# its log and copies a line of it to claims. `[hidden]` takes the place of: a whole line of such a file; the value of KEY=VALUE,
# KEY: VALUE or a quoted one from 4 characters (not true, false, null, none); the password of an address; a word with a digit
# from 6; and any 12 characters in a row of a value or of a line with no key. What a program encodes first (base64) or a value
# under 4 characters cannot be known. Fails, and the caller shows nothing of the log, when a file cannot be read, is over
# 64 KB, or awk fails.
rm_gate_hide() { # FILE
  local p= src=
  [ -s "$TXROOT/gate-files" ] && [ -s "$1" ] || return 0
  while IFS=$'\t' read -r p src; do
    [ -r "$src" ] && [ "$(wc -c < "$src")" -le 65536 ] || return 1
  done < "$TXROOT/gate-files"
  UAK_GH_LIST="$TXROOT/gate-files" LC_ALL=C awk '
    function exact(s) { if (length(s) >= 4 && !(s in F)) { F[s] = 1; L[++nf] = s } }
    function runs(s, i) { for (i = 1; i + 11 <= length(s); i++) G[substr(s, i, 12)] = 1 }
    function trim(s) { gsub(/^[ \t]+|[ \t]+$/, "", s); return s }
    function value(s, q) {
      s = trim(s); sub(/,$/, "", s); q = substr(s, 1, 1)
      if ((q == "\"" || q == sq) && length(s) > 1 && substr(s, length(s)) == q) s = substr(s, 2, length(s) - 2)
      if (tolower(s) ~ /^(true|false|null|none)$/) return
      exact(s); runs(s)
    }
    function learn(s, v, n, i, w) {
      sub(/\r$/, "", s); s = trim(s); if (s == "") return
      exact(s)
      if (match(s, /^(export[ \t]+)?["\47]?[A-Za-z_][A-Za-z0-9_.-]*["\47]?[ \t]*[=:]/)) {
        v = substr(s, RLENGTH + 1); value(v); if (match(v, /[ \t]#/)) value(substr(v, 1, RSTART - 1))
      } else runs(s)
      v = s
      while (match(v, /:[ \t]*"[^"]*"/)) { w = substr(v, RSTART + 1, RLENGTH - 1); v = substr(v, RSTART + RLENGTH); value(w) }
      v = s
      while (match(v, /:\/\/[^\/@: \t]*:[^@ \t]*@/)) {
        w = substr(v, RSTART + 3, RLENGTH - 4); v = substr(v, RSTART + RLENGTH); exact(substr(w, index(w, ":") + 1)) }
      n = split(s, W, /[ \t=,;"\47]+/)
      for (i = 1; i <= n; i++) if (length(W[i]) >= 6 && W[i] ~ /[0-9]/) exact(W[i])
    }
    BEGIN {
      sq = sprintf("%c", 39); list = ENVIRON["UAK_GH_LIST"]
      while ((got = (getline l < list)) > 0) {
        f = substr(l, index(l, "\t") + 1)
        while ((r = (getline s < f)) > 0) learn(s)
        if (r < 0) { bad = 1; exit 4 }
        close(f)
      }
      if (got < 0) { bad = 1; exit 4 }
    }
    {
      n = length($0); hit = 0
      for (k = 1; k <= nf; k++) {
        p = 1
        while ((i = index(substr($0, p), L[k])) > 0) {
          p += i - 1; for (j = p; j < p + length(L[k]); j++) M[j] = NR
          p += length(L[k]); hit = 1
        }
      }
      for (i = 1; i + 11 <= n; i++) if (substr($0, i, 12) in G) { for (j = i; j < i + 12; j++) M[j] = NR; hit = 1 }
      if (!hit) { print; next }
      out = ""; from = 1; on = 0
      for (i = 1; i <= n + 1; i++) {
        now = (i <= n && M[i] == NR)
        if (now && !on) { out = out substr($0, from, i - from) "[hidden]"; on = 1 }
        else if (!now && on) { from = i; on = 0 }
      }
      print out (on ? "" : substr($0, from))
    }
    END { if (bad) exit 4 }' "$1" > "$TXROOT/gate-hidden" 2>/dev/null && mv -f "$TXROOT/gate-hidden" "$1"
}
# REASON, for a red smoke or Verify whose copied log line says that this machine lacks a tool or a file: it starts with
# `ENV:` and says who can go on. Any other REASON comes back as it is. Why (UAK-460): of 57 gate refusals in eight projects 20
# were a red smoke or Verify, several of them a missing SDK, tool or Node, and read as red code.
rm_env_reason() { # REASON GATE-LOG-TEXT
  local line=${2%' (log: '*}
  if printf '%s\n' "$line" | LC_ALL=C grep -Eiq 'command not found|: not found|SDK location not found|is not recognized'; then
    printf "ENV: the gate's machine lacks it; the owner runs uak merge %s on a machine that has it, or add the file to Gate-Files. " "$ID"
  fi
  printf '%s' "$1"
}
# Keeps a failed gate log (the temp dir is deleted) and returns ": last error line (log: PATH)", PATH from the main checkout.
# Why (MLB, Codex): "merge smoke failed without exposing the diagnostic log".
rm_gate_log() {
  local src="$TXROOT/gate-$1.log" dir= dst= line= rc= common= main= name= folders= p= as= q= w= n= names= tab=$'\t' nl=$'\n'
  # Before anything of the log leaves the gate's temp folder.
  rm_gate_hide "$src" && rm_gate_hide "$TXROOT/gate-node.log" || {
    printf ': the log is not kept and no line of it is shown: the kit could not check it for text of the Gate-Files'; return 0; }
  dir="$(git -C "$ROOT" rev-parse --absolute-git-dir 2>/dev/null)/uak-out"; mkdir -p "$dir" 2>/dev/null || return 0
  dst="$dir/gate-$ID-$1-$NOW.log"; cp "$src" "$dst" 2>/dev/null || return 0
  # What the gate did with node_modules explains most "command not found" in a candidate.
  [ ! -s "$TXROOT/gate-node.log" ] || { printf '\n--- node_modules for the candidate\n'; cat "$TXROOT/gate-node.log"; } >> "$dst" 2>/dev/null
  common=$(cd "$ROOT" 2>/dev/null && CDPATH= cd -- "$(git rev-parse --git-common-dir 2>/dev/null)" && pwd -P) || common=
  # The cause, not the kit's own summary line ("PRODUCT_FAIL: adapter exit=127"): a "not found" first, then the last
  # error line that is not a kit verdict. Why (Hacktoberfest): 4 gate reasons quoted only "adapter exit=N". The names are
  # replaced before the cut, so no half path stays; if that fails (RC), no line is shown.
  for n in 1 2 3 4; do
    line=$(grep -Ev '^[[:space:]]*$' "$dst" | {
      if [ "$n" = 1 ]; then grep -Ei 'command not found|: not found|SDK location not found|no such file|cannot find|is not recognized'
      elif [ "$n" = 2 ]; then grep -Ev '^[[:space:]]*[A-Z][A-Z0-9_]*(_FAIL|_PASS|_RESULT|_SKIP)([: ]|$)' | grep -Ei 'error|fail|not found|no module|exit'
      elif [ "$n" = 3 ]; then grep -Ei 'error|fail|not found|no module|exit'
      else cat; fi; } | tail -n 1 | LC_ALL=C tr '\r' ' ')
    [ -n "$line" ] || continue
    line=$(rm_no_folders "$line" 2>/dev/null) || { rc=$?; break; }
    line=$(printf '%s\n' "$line" | cut -c 1-140)
    [ -z "$line" ] || break
  done
  # Added after the line was chosen: these are the gate's words, not the project's.
  [ ! -s "$TXROOT/gate-files.log" ] || { printf '\n--- Gate-Files for the candidate\n'; cat "$TXROOT/gate-files.log"; } >> "$dst" 2>/dev/null
  # The line is the project's text (its smoke, a Verify, a generator: what an agent or a test prints), and every gate
  # reason that quotes a log takes it from here (smoke, Verify, generated files, the train), so it is cleaned here once,
  # by the kit's one cleaner of untrusted text (lib/untrusted.sh, uak_clean; no cut: the line is cut at 140 above, as on
  # main): a control byte, a bad byte or a hidden character is one "?", a tab a space (CR and LF are spaces already:
  # one_line), as the terminal and the queue file must show no escape. Then a backtick becomes a quote, as a pair on the
  # card marks the gate's own command (noPath, without_paths keep it whole); "(log: " loses its colon, and a "(log" that
  # only colons follow to the end of the line gets a ")" after it, as the kit's note gives it a space (UAK-328: after the
  # cut and the cleaner, which add, drop and cut characters), as both readers drop a "(log: …)" note up to its ")" and a
  # copied one would hide what follows, the way out included; "|" a "/" (the queue's separator, as on main). The kit's
  # own note is added after. Why (review of UAK-261, round 3): a generator's
  # line that was one pair starting "bash .uak/bin/uak " reached the "needs a human" card as the gate's command.
  # A line with none of these, and none of the folders above, comes out byte for byte as on main (a differential against main's printf pins it). The
  # cleaner refuses (exit 3) under an awk that reads characters, and any failure of it (or of its file) shows a fixed
  # text instead of the line, never the raw line; every caller is a red verdict already, which stays red.
  if [ -z "$rc" ] && line=$( { . "${UAK_BIN:-${BASH_SOURCE[0]%/lib/*}}/lib/untrusted.sh" && one_line "$line" | uak_clean 0; } 2>/dev/null); then
    line=$(printf '%s' "$line" | LC_ALL=C tr '|`' "/'" | LC_ALL=C sed 's/(log: /(log /g;s/(log\(:*\)$/(log)\1/')
  else
    rc=${rc:-$?}
    case "$rc" in
      3) line="the last error line is not shown: this machine's awk reads characters, not bytes, so the kit cannot clean it";;
      *) line="the last error line is not shown: the kit's cleaner of untrusted text failed (exit $rc)";;
    esac
  fi
  # The note goes to the queue, the inbox and the worklog on claims: the path from the main checkout (`.git/uak-out/FILE`, or
  # `.git/worktrees/NAME/uak-out/FILE` when the gate ran in a worktree), never the absolute one, which names the person's
  # home folder (UAK-457). A git folder with another name or place (a submodule, --separate-git-dir) is not called .git.
  dir=$(cd "$dir" 2>/dev/null && pwd -P) || dir=
  case "$common" in
    */.git) case "$dir" in "$common"/*) dst=".git${dir#"$common"}/${dst##*/}";; *) dst="<git folder>/uak-out/${dst##*/}";; esac;;
    *) dst="<git folder>/uak-out/${dst##*/}";;
  esac
  printf ': %s (log: %s)' "$line" "$dst"
}
# TEXT (one line of a gate log) with each folder of this machine replaced by the word that stands for it. Not cleaned:
# a control byte or a hidden character outside those folders stays, and the caller cleans what it shows (uak_clean). Fails when
# the kit's cleaner cannot be loaded or its awk fails; the caller then shows nothing of the text.
rm_no_folders() { # TEXT
  local common= main= name= folders= p= as= q= w= n= names= tab=$'\t' nl=$'\n'
  # The reason is published on claims, so a text of a gate log that it quotes (a line, the name of a missing
  # command) names no folder of this machine (UAK-457: a virtualenv's "…/bin/python3:
  # No module named x" held a home folder). FOLDERS: one "WORD<TAB>PATH" per line, the word that stands for the path: the main
  # checkout `.`, its -wt `../NAME-wt`, this person's home `~` (HOME, the account's own when HOME is another or not set, and
  # Windows' USERPROFILE), the temporary folder `<tmp>`; each as the shell has it, as it resolves, and as Windows writes it.
  common=$(cd "$ROOT" 2>/dev/null && CDPATH= cd -- "$(git rev-parse --git-common-dir 2>/dev/null)" && pwd -P) || common=
  main=$(cd "$ROOT" 2>/dev/null && pwd -P) || main=$ROOT
  case "$common" in */.git) main=${common%/.git};; esac
  name=${main##*/}
  for p in "$ROOT" "${ROOT%-wt/*}"; do
    [ "$(CDPATH= cd -- "$p" 2>/dev/null && pwd -P)" != "$main" ] || folders="$folders.$tab$p$nl../$name-wt$tab$p-wt$nl"
  done
  for p in ".$tab$main" "../$name-wt$tab$main-wt" "~$tab${HOME:-}" "~$tab$(unset HOME; printf '%s' ~)" "~$tab${USERPROFILE:-}" \
    "<tmp>$tab${TMPDIR:-}" "<tmp>$tab${TMP_BASE:-}" "<tmp>$tab${TMP:-}" "<tmp>$tab${TEMP:-}" "<tmp>$tab/tmp"; do
    as=${p%%"$tab"*} p=${p#*"$tab"}
    [ -n "$p" ] || continue
    folders="$folders$as$tab$p$nl"
    q=$(CDPATH= cd -- "$p" 2>/dev/null && pwd -P) || continue
    [ "$q" != / ] || continue
    folders="$folders$as$tab$q$nl"
    command -v cygpath > /dev/null 2>&1 || continue
    for n in -m -ms -ml; do w=$(cygpath "$n" "$q" 2>/dev/null) && folders="$folders$as$tab$w$nl"; done
  done
  # NAMES (awk, after the kit's cleaner, whose byte table it uses): the first line read is the text, the others are FOLDERS.
  # A path is compared as text, byte by byte, never as a pattern. A "/" of it is a run of "/" or "\" in the text (escaped
  # in JSON or by Python), a byte may be written %XX (a file: URL), and a drive letter's path is compared in any case. The
  # longest match wins (the checkout lies in the home folder). after(): a name that goes on is another folder (/home/ana in
  # /home/anabel, /home/ana-old, /home/ana.bak); a typographic quote or a final "." ends it. A path of two parts or more is
  # replaced wherever it stands (-I/home/ana/i, /mnt/c/Users/ana); one of a single part (/tmp, /root) only where a path
  # starts, so src/tmp/x stays; a root (/, C:/, Git Bash's /c) stands for no folder. It stops past the 140 characters that
  # the cut keeps: a long line costs no more.
  names='
    function dec(i,   h) { h = substr(s, i + 1, 2); W = 1
      if (substr(s, i, 1) == "%" && h ~ /^[0-9A-Fa-f][0-9A-Fa-f]$/ && h != "00") { W = 3; return substr(UAK_BYTES, uak_hex(toupper(h)), 1) }
      return substr(s, i, 1) }
    function after(i,   c, b) {
      while ((c = dec(i)) ~ /^[.@+-]$/) i += W
      if (c == "") return 0
      if (c ~ /[A-Za-z0-9_]/ || (W == 3 && c == " ")) return 1
      b = index(UAK_BYTES, c)
      return b >= 195 && b != 226 && b != 239 && !(b == 227 && index(UAK_BYTES, dec(i + W)) == 128) }
    function starts(i,   t, c) { t = (i > 12) ? substr(s, i - 12, 12) : substr(s, 1, i - 1)
      sub(/\033\[[0-9;]*m$/, "", t)
      if (t == "" || substr(t, length(t) - 2, 2) == "\342\200") return 1
      c = substr(t, length(t), 1)
      return t !~ /:[\/\\]$/ && c !~ /[A-Za-z0-9_.@+~*?})-]/ && index(UAK_BYTES, c) < 128 }
    function match_at(k, i,   j, m, c, d) { m = length(path[k])
      if (single[k] && !starts(i)) return 0
      for (j = 1; j <= m; j++) { d = substr(path[k], j, 1); c = substr(s, i, 1)
        if (d == "/") { if (c != "/" && c != "\\") return 0
          i++; if (j > 1) while ((c = substr(s, i, 1)) == "/" || c == "\\") i++ }
        else if (c == d || (drive[k] && tolower(c) == tolower(d))) i++
        else if (c == "%" && dec(i) == d) i += 3
        else return 0 }
      return after(i) ? 0 : i }
    function add(w, p, d) { if (p in seen) return
      seen[p] = 1; path[++N] = p; word[N] = w; drive[N] = d; single[N] = (p ~ /^([A-Za-z]:)?\/[^\/]*$/) }
    NR == 1 { s = $0; next }
    { t = index($0, "\t"); w = substr($0, 1, t - 1); p = substr($0, t + 1)
      gsub(/\\/, "/", p); gsub(/\/\/*/, "/", p); sub(/\/$/, "", p)
      if (p ~ /^\/[A-Za-z]$/) next
      if (p ~ /^\/./) add(w, p, 0)
      else if (p ~ /^[A-Za-z]:\/./) { add(w, p, 1); add(w, "/" tolower(substr(p, 1, 1)) substr(p, 3), 1) } }
    END { if (UAK_BAD) exit UAK_BAD
      n = length(s); o = ""
      for (i = 1; i <= n; ) { c = substr(s, i, 1); b = index(UAK_BYTES, c); e = 0
        if (length(o) > 1000 && (b < 128 || b > 191)) break
        for (k = 1; k <= N; k++) if ((m = match_at(k, i)) > e) { e = m; best = k }
        if (e) { o = o word[best]; i = e } else { o = o c; i++ } }
      printf "%s\n", o }'
  . "${UAK_BIN:-${BASH_SOURCE[0]%/lib/*}}/lib/untrusted.sh" && printf '%s\n%s' "$1" "$folders" | LC_ALL=C awk "$UAK_CLEAN_AWK$names"
}
# Merge-Smoke: affected (PROJECT.md on the base): the gate hands the project's smoke only the test files that name a changed
# file or were changed themselves (UAK_SMOKE_TESTS, honoured by .uak/bin/smoke); lint, the project smoke and Verify still
# run. A change under .uak/bin (the engine) or to the test harness runs everything. Default: full.
# Sets RM_SMOKE_NOTE (the merge record's Smoke line) and RM_SMOKE_TESTS (set only when a list is handed over).
# Why (v6.1.0 session): each `uak merge` ran the whole suite on the maintainer's machine, over 10 minutes per task; CI
# runs every test on every push anyway.
# Merge-Engine: ci and no Merge-Smoke line (UAK-281): the base moves only to the candidate commit whose required checks
# are green on the forge (rm_train_ci, the same RM_ENGINE decides it), so the local smoke is a filter, never the proof: it
# gets the test files smoke's own affected choice picks (tf_affected_select of the gate's lib/tests.sh over the files the
# candidate changes on its base, in the one folder that holds .uak/tests), and says so in one line. A selector's "all"
# for a file the whole suite depends on (shared by every command, a test helper or data, shared plumbing) runs only the
# test files the candidate adds or edits, once each other changed file is placed alone. Anything the gate cannot tell
# runs the whole smoke, as before: a diff it cannot read, no changed file, no test file or two folders of them, a file no
# test file names, an "all" for another reason (a file it cannot place), a selector that fails, cannot be loaded,
# answers a line it cannot read or a test file that is not here, or runs over UAK_SMOKE_SELECT_SECONDS (default 120).
# Why (2026-12-01 to 03): with the forge running the whole suite on the candidate (38 min), the gate ran it first (40 min).
rm_smoke_scope() {
  local changed="$TXROOT/smoke-changed" tests="$TXROOT/smoke-tests" pats="$TXROOT/smoke-pats" hit="$TXROOT/smoke-hit" total= n=
  local ms= root= rel="$TXROOT/smoke-rel" one="$TXROOT/smoke-one" sel="$TXROOT/smoke-sel" lim= end= pid= i= lines= all= why= v= tab=
  RM_SMOKE_NOTE=full; unset RM_SMOKE_TESTS RM_SMOKE_NONE
  ms=$(coord_source_field Merge-Smoke '')
  if [ -z "$ms" ] && [ "${RM_ENGINE:-human}" = ci ]; then
    tab=$(printf '\t')
    if [ -n "${RM_SMOKE_FROM:-}" ]; then
      git -C "$RM_BUILD" -c core.quotePath=false diff --no-renames --name-only "$RM_SMOKE_FROM" HEAD > "$changed" 2>/dev/null
    else
      git -C "$RM_BUILD" -c core.quotePath=false diff --no-renames --cached --name-only HEAD > "$changed" 2>/dev/null
    fi || { RM_SMOKE_NOTE='full (changed files not readable)'; return 0; }
    [ -s "$changed" ] || { RM_SMOKE_NOTE='full (no changed file read)'; return 0; }
    # The folder whose .uak/tests the smoke runs: the only one that holds test files (kit/ in the kit's repository).
    git -C "$RM_BUILD" -c core.quotePath=false ls-files 2>/dev/null | grep -E '(^|/)\.uak/tests/test_[A-Za-z0-9_]+\.py$' |
      sed 's@\.uak/tests/[^/]*$@@' | LC_ALL=C sort -u > "$TXROOT/smoke-roots"
    case "$(grep -c '' "$TXROOT/smoke-roots")" in
      0) RM_SMOKE_NOTE='full (no test files)'; return 0;;
      1) root=$(cat "$TXROOT/smoke-roots");;
      *) RM_SMOKE_NOTE='full (test files in more than one folder)'; return 0;;
    esac
    (LC_ALL=C ls -1 "$RM_BUILD/${root}.uak/tests" 2>/dev/null | LC_ALL=C grep -E '^test_[A-Za-z0-9_]+[.]py$') > "$tests" || :
    total=$(grep -c . "$tests")
    [ "${total:-0}" -gt 0 ] || { RM_SMOKE_NOTE='full (no test files)'; return 0; }
    # Paths as the selector reads them: from that folder, ../ for what lies outside it.
    UAK_SS_ROOT=$root awk '
      BEGIN { p = ENVIRON["UAK_SS_ROOT"]; u = p; gsub(/[^\/]+\//, "../", u) }
      p != "" && substr($0, 1, length(p)) == p { print substr($0, length(p) + 1); next }
      { print u $0 }' "$changed" > "$rel" || { RM_SMOKE_NOTE='full (changed files not readable)'; return 0; }
    lim=${UAK_SMOKE_SELECT_SECONDS:-120}; case "$lim" in ''|*[!0-9]*|0) lim=120;; esac
    end=$((SECONDS + lim)); lines=$(grep -c '' "$rel"); i=0
    # Round 0 asks for the whole change; after an "all" for a file the whole suite depends on, each file alone.
    while [ "$i" -le "$lines" ]; do
      if [ "$i" -eq 0 ]; then cp "$rel" "$one"; else sed -n "${i}p" "$rel" > "$one"; fi
      i=$((i + 1))
      ( . "${UAK_BIN:-${BASH_SOURCE[0]%/lib/*}}/lib/tests.sh" && tf_affected_select "$RM_BUILD${root:+/${root%/}}" "$one" "$tests" ) > "$sel" 2>/dev/null < /dev/null &
      pid=$!
      while kill -0 "$pid" 2>/dev/null; do
        [ "$SECONDS" -lt "$end" ] || { kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; RM_SMOKE_NOTE="full (the choice of affected tests ran over $lim s)"; return 0; }
        sleep 0.1 2>/dev/null || sleep 1
      done
      wait "$pid" || { RM_SMOKE_NOTE='full (the choice of affected tests failed)'; return 0; }
      if grep -q "^ALL$tab" "$sel"; then
        why=$(sed -n "s/^ALL$tab//p" "$sel" | head -n 1)
        case "$why" in
          *' is shared by every command'|*' is a test helper (another test imports it)'|*' is under .uak/tests and is not a test file (a helper or data)'|*' is shared plumbing: no command of commands.tsv is implemented in it') all=yes; continue;;
        esac
        RM_SMOKE_NOTE='full (a changed file the kit cannot place)'; return 0
      fi
      # Each line: a test file found here, a tab, why; "-" is a changed file no test file names.
      v=$(awk -F'\t' 'NR == FNR { ok[$0] = 1; next }
        $1 == "-" { print "none"; exit }
        NF < 2 || $2 == "" || !($1 in ok) { print "bad"; exit }' "$tests" "$sel")
      case "$v" in
        none) RM_SMOKE_NOTE='full (a changed file no test file names)'; return 0;;
        '') ;;
        *) RM_SMOKE_NOTE='full (the choice of affected tests is not readable)'; return 0;;
      esac
      [ "$i" -gt 1 ] || [ -n "$all" ] || break
    done
    if [ -n "$all" ]; then
      grep -E '^\.uak/tests/test_[A-Za-z0-9_]+\.py$' "$rel" | sed 's@.*/@@' | grep -Fx -f "$tests" > "$hit" || :
    else
      cut -f 1 "$sel" > "$hit"
    fi
    RM_SMOKE_TESTS=$(sed 's@\.py$@@' "$hit" | LC_ALL=C sort -u | tr '\n' ' ' | sed 's@ $@@')
    n=0; [ -z "$RM_SMOKE_TESTS" ] || n=$(printf '%s\n' $RM_SMOKE_TESTS | wc -l | tr -d ' ')
    [ -n "$RM_SMOKE_TESTS" ] || { unset RM_SMOKE_TESTS; printf 'affected-none\n' > "$TXROOT/smoke-none-token" && RM_SMOKE_NONE=$TXROOT/smoke-none-token; }
    if [ -n "$all" ]; then
      RM_SMOKE_NOTE="affected $n of $total test files (the ones the candidate adds or edits: it changes a file the whole suite depends on); the forge runs the rest and tests the candidate whole"
    else
      RM_SMOKE_NOTE="affected $n of $total test files; the forge tests the candidate whole"
    fi
    say "Smoke: $RM_SMOKE_NOTE"
    return 0
  fi
  [ "$ms" = affected ] || return 0
  # A train's candidate: what every task of it changes on the base (UAK-228); a single merge: the staged merge.
  if [ -n "${RM_SMOKE_FROM:-}" ]; then
    git -C "$RM_BUILD" diff --name-only "$RM_SMOKE_FROM" HEAD > "$changed" 2>/dev/null || { RM_SMOKE_NOTE='full (changed files not readable)'; return 0; }
  else
    git -C "$RM_BUILD" diff --cached --name-only HEAD > "$changed" 2>/dev/null || { RM_SMOKE_NOTE='full (changed files not readable)'; return 0; }
  fi
  # Any change under .uak/bin is the engine: every test sources its libs, and no test names lib/claim.sh by file name.
  # Why (review of UAK-052): basename matching ran 0 of 52 tests for a change to lib/claim.sh.
  if grep -Eq '(^|/)\.uak/bin/|(^|/)\.uak/tests/test_hack\.py$' "$changed"; then
    RM_SMOKE_NOTE='full (engine changed)'; return 0; fi
  git -C "$RM_BUILD" ls-files | grep -E '(^|/)\.uak/tests/test_[A-Za-z0-9_]+\.py$' > "$tests" || :
  total=$(sed 's@.*/@@' "$tests" | sort -u | wc -l | tr -d ' ')
  [ "${total:-0}" -gt 0 ] || { RM_SMOKE_NOTE='full (no test files)'; return 0; }
  # Test files changed themselves, and test files that name a changed file (by its file name).
  grep -E '(^|/)\.uak/tests/test_[A-Za-z0-9_]+\.py$' "$changed" > "$hit" || :
  grep -Ev '(^|/)\.uak/tests/' "$changed" | sed 's@.*/@@' | sort -u > "$pats" || :
  if [ -s "$pats" ]; then
    (cd "$RM_BUILD" && xargs grep -lFf "$pats" < "$tests" 2>/dev/null) >> "$hit" || :
  fi
  RM_SMOKE_TESTS=$(sed 's@.*/@@;s@\.py$@@' "$hit" | sort -u | tr '\n' ' ' | sed 's@ $@@')
  n=0; [ -z "$RM_SMOKE_TESTS" ] || n=$(printf '%s\n' $RM_SMOKE_TESTS | wc -l | tr -d ' ')
  # The none-signal is a token file only the gate creates; smoke ignores any other value (a stale export of the user's).
  [ -n "$RM_SMOKE_TESTS" ] || { printf 'affected-none\n' > "$TXROOT/smoke-none-token" && RM_SMOKE_NONE=$TXROOT/smoke-none-token; }
  RM_SMOKE_NOTE="affected $n of $total test files"
}
rm_prepare_candidate() {
  local verify= missing= shown= sg= gl= lp=' (log: ' head= note= pre= post= sep= fill= tick='`' cr=$'\r'
  rm_cand_merge || return 1
  rm_gate_env
  rm_regen_declared || return 1
  rm_smoke_scope
  # A backtick pair in a reason marks a command the gate wrote, and only that: the dashboard leaves it whole (noPath,
  # without_paths) and shortens every path outside it. So no text copied into a reason keeps a backtick: the log line is
  # cleaned where every reason copies it (rm_gate_log: backticks, control bytes, a "(log: " of its own), and here the
  # base's name and the missing command turn each backtick into a quote. The "(log: …)" note is the file's real path and
  # goes in as it is: both readers drop it before they look for the pair. Why (review of UAK-261): a log line with one
  # backtick (bash's "unexpected token `('") moved the pairs and the card cut the command again; a pair in it kept an
  # absolute path whole on the card; a copied "(log: " hid the way out.
  rm_run_smoke || {
    gl=$(rm_gate_log smoke); RM_REASON="Smoke red or product unverified$gl"
    # The base has no product smoke: the init-smoke line uak start prints (smoke-init.sh suggest, read on the candidate,
    # else on this checkout) and who commits it. Any other red keeps the reason above. Why (v6.7.0, 2026-11-21): "merge
    # gate sends every PR to the human because .uak/bin/smoke-project does not exist and setup never asked for it" (UAK-261).
    # The command is between backticks: a page that shortens paths leaves it whole (the dashboard cut `--path /api/queue`
    # to `--path queue`), and the "(log: …)" note goes last, so a page that drops it leaves no "exit 2.. " behind. A
    # line that is not uak's, or holds a backtick or a "(log: " the readers would take for marks, or a ; | & < > or $(
    # (the readers keep only one plain command whole: such a line would show with its paths cut), gives way to the plain
    # `uak init-smoke`, which detects the same app itself.
    if grep -Fq 'PRODUCT_UNVERIFIED: missing .uak/bin/smoke-project' "$TXROOT/gate-smoke.log" 2>/dev/null &&
       ! git -C "$RM_BUILD" cat-file -e "$RM_BASE_TIP:.uak/bin/smoke-project" 2>/dev/null; then
      head=${gl%"$lp"*}; note=${gl#"$head"}
      # The line is the candidate's script's output (the branch's code): only a line the kit's cleaner (lib/untrusted.sh)
      # leaves as it is (no control byte, bad byte or hidden character; a CR ending it, as on Windows, goes first) is
      # used; any other, or a failure of the cleaner, gives way to the next line, then to the fixed command.
      sg=$( (cd "$RM_BUILD" && bash .uak/bin/lib/smoke-init.sh suggest) 2>/dev/null | head -n 1); sg=${sg%"$cr"}
      case "$sg" in *"$tick"*|*'(log: '*|*[\;\|\&\<\>]*|*'$('*) sg=;; 'bash .uak/bin/uak '*) ;; *) sg=;; esac
      [ -z "$sg" ] || [ "$( { . "$UAK_BIN/lib/untrusted.sh" && printf '%s' "$sg" | uak_clean 0; } 2>/dev/null)" = "$sg" ] || sg=
      [ -n "$sg" ] || { sg=$(bash "$UAK_BIN/lib/smoke-init.sh" suggest 2>/dev/null | head -n 1); sg=${sg%"$cr"}; }
      case "$sg" in *"$tick"*|*'(log: '*|*[\;\|\&\<\>]*|*'$('*) sg=;; 'bash .uak/bin/uak '*) ;; *) sg=;; esac
      [ -z "$sg" ] || [ "$( { . "$UAK_BIN/lib/untrusted.sh" && printf '%s' "$sg" | uak_clean 0; } 2>/dev/null)" = "$sg" ] || sg=
      [ -n "$sg" ] || sg='bash .uak/bin/uak init-smoke'
      case "$sg" in *'/ROUTE'*) fill=' (fill in ROUTE and the command that starts the app)';; esac
      sep='. '
      case "$head" in *.) sep=' ';; esac
      pre=$(printf '%s' "Smoke red or product unverified$head$sep$BASE has no .uak/bin/smoke-project, so the gate cannot check the product. Way out: in a checkout of $BASE run " | tr "$tick" "'")
      post=$(printf '%s' "$fill, then a human commits .uak/bin/smoke-project and .uak/bin/.smoke-project.provenance to $BASE and pushes them; uak merge $ID then runs it" | tr "$tick" "'")
      RM_REASON="$pre$tick$sg$tick$post$note"
    fi
    RM_REASON=$(rm_env_reason "$RM_REASON" "$gl")
    return 1; }
  verify=$(rm_task_value Verify); verify=$(printf '%s\n' "$verify" | sed 's/^`//;s/`$//')
  [ -n "$verify" ] || { RM_REASON='Missing runnable Verify'; return 1; }
  rm_run_verify "$verify" || { gl=$(rm_gate_log verify); RM_REASON=$(rm_env_reason "Verify / acceptance red$gl" "$gl"); rm_gate_stop; return 1; }
  rm_gate_stop
  # Green while a command was missing: a negated check (`! rg …`) passes for any code. Why (HackADA): rg was not on
  # every machine, and a Verify meant to fail on the old brand name passed wherever it was missing.
  # bash names itself first ("bash: line 1: rg: …", "/bin/bash: rg: …" on 3.2), so only the end of the line is fixed.
  # The name bash printed is the Verify's text: it is read as on main (its newline dropped), and what the reason shows is
  # cleaned as rm_gate_log cleans a line (the kit's cleaner, lib/untrusted.sh: a control byte, bad byte or hidden
  # character is one "?", a tab a space; then no pair, no "(log: ", a ")" after a "(log" that only colons follow to its end:
  # UAK-328) and trimmed of spaces at its ends, so an ordinary name keeps its bytes. Why (CI of UAK-261, round 4): the newline turned into a space and test_v59's sentence broke.
  # A name that is a path of this machine is shown as rm_gate_log shows one (rm_no_folders: ~/bin/x): the reason is published.
  # The verdict reads the raw name: a name the cleaning would empty, or a cleaner that fails (exit 3 under an awk that
  # reads characters), still refuses, with a fixed text in place of the name.
  missing=$(rm_verify_missing); shown=; [ -z "$missing" ] || { shown=$( { shown=$(rm_no_folders "$missing") && . "$UAK_BIN/lib/untrusted.sh" && printf '%s' "$shown" | uak_clean 0; } 2>/dev/null) && shown=$(printf '%s\n' "$shown" | LC_ALL=C tr "$tick" "'" | LC_ALL=C sed 's/^ *//;s/ *$//;s/(log: /(log /g;s/(log\(:*\)$/(log)\1/') || shown=; }
  [ -z "$missing" ] || {
    [ -n "$shown" ] || { RM_REASON="Verify passed while a command was missing on this machine (its name is not shown: the kit could not clean it): a negated check passes for any code. Install it, or change Verify to grep -E (uak plan FILE --amend)"; return 1; }
    RM_REASON="Verify passed while $shown was missing on this machine: a negated check (! $shown …) passes for any code. Install $shown, or change Verify to grep -E (uak plan FILE --amend)"; return 1;
  }
  git -C "$RM_BUILD" diff --quiet && [ "$(git -C "$RM_BUILD" write-tree)" = "$RM_TREE" ] || {
    RM_REASON='Smoke/Verify modified tracked files of the candidate; needs a new review'; return 1;
  }
  git -C "$RM_BUILD" diff --quiet && git -C "$RM_BUILD" diff --cached --quiet && {
    RM_REASON='Candidate adds no changes'; return 1;
  }
  rm_commit_and_check
}
# The project's smoke and a task's Verify on the gate's checkout, with the gate's environment (one place for the single
# merge and the train). The project's commands run with the caller's SSH settings, not uak's (lib/net.sh, uak_caller_ssh).
rm_run_smoke() {
  local rc=0
  rm_gate_files
  (cd "$RM_BUILD" && { uak_caller_ssh 2>/dev/null || :; } && unset UAK_SMOKE_TESTS UAK_SMOKE_GATE_NONE UAK_TASK UAK_SESSION UAK_AGENT UAK_AGENT_HUMAN && { [ -z "${RM_SMOKE_TESTS:-}" ] || export UAK_SMOKE_TESTS="$RM_SMOKE_TESTS"; } && { [ -z "${RM_SMOKE_NONE:-}" ] || export UAK_SMOKE_GATE_NONE="$RM_SMOKE_NONE"; } && PATH="$RM_GATE_PATH" UAK_MAIN_CHECKOUT="$RM_MAIN" UAK_PORT="$RM_GATE_PORT" bash .uak/bin/smoke) > "$TXROOT/gate-smoke.log" 2>&1 || rc=$?
  rm_gate_files_out; return "$rc"
}
rm_run_verify() {
  local verify=$1 rc=0
  rm_gate_files
  (cd "$RM_BUILD" && { uak_caller_ssh 2>/dev/null || :; } && PATH="$RM_GATE_PATH" UAK_MAIN_CHECKOUT="$RM_MAIN" UAK_PORT="$RM_GATE_PORT" bash -c "$verify" < /dev/null) > "$TXROOT/gate-verify.log" 2>&1 || rc=$?
  rm_gate_files_out; return "$rc"
}
rm_verify_missing() {
  # The name goes into the reason: the line of a Gate-Files file that a shell took for a command is hidden first.
  if grep -Eq ': command not found$' "$TXROOT/gate-verify.log"; then rm_gate_hide "$TXROOT/gate-verify.log" || { printf 'a command'; return 0; }; fi
  grep -E ': command not found$' "$TXROOT/gate-verify.log" | head -n 1 | sed 's/: command not found$//;s/.*: //'
}
# The merge of one task on the gate's checkout and every check of it that does not run the project: approved commit,
# scope, regions, rows and entries joined and proved, secrets, generated files. A single merge clones the base; a task of
# a train (RM_TRAIN_AT set) is merged on the commit before it, which is its base for every check (RM_BASE_TIP).
rm_cand_merge() {
  local branch= task_base=
  RECORD=$(task_file); CLAIM=$(claim_file)
  rm_authority_check || return 1
  resolve_task_tip || return 1; RM_REVIEWED_TIP=$RM_TIP
  approval_check "$RM_REVIEWED_TIP" "$(field "$RECORD" PR)" || return 1
  task_base=$(field "$RECORD" Task-Base); branch=$(field "$RECORD" Branch)
  # The fetch above brought the base and the branch, so a Task-Base missing here is in neither: the base was rewritten
  # and the branch moved onto it. Nothing rewrites Task-Base on a hand-in, so the reason says the way that works: a human
  # merge on the forge, recorded by integrate (a merge commit or a squash). Never the old base put back: it can carry what
  # the rewrite removed. Why (v6.9.0, 2026-12-01): "falls to MERGE_HUMAN with 'Task-Base not available' after
  # rewriting the base branch's history", and the reason named nothing else (UAK-261).
  # The value shown is a commit id or said not to be one: a claims field is text anyone can push, and an escape sequence in
  # it must not reach the terminal or the queue file. The command is between backticks so a page that shortens paths
  # leaves it whole.
  git -C "$TX" cat-file -e "$task_base^{commit}" 2>/dev/null || {
    case "$task_base" in
      ''|-) RM_REASON="Task-Base not available: no Task-Base is recorded for $ID, so the gate cannot tell what the task changed; merging $BASE into the branch and handing in again do not record one";;
      *) case "$task_base" in
           *[!0123456789abcdef]*) task_base='a value that is not a commit id';;
           ???????*) task_base=$(printf '%s' "$task_base" | cut -c 1-7);;
           *) task_base='a value that is not a commit id';;
         esac
         RM_REASON="Task-Base not available: the base recorded for $ID, $task_base, is in neither the history of $BASE nor the branch (the usual cause: $BASE rewritten or force-pushed, and the branch moved onto it); merging $BASE into the branch and handing in again keep that base, so this answer would come again";;
    esac
    # The only backticks are the gate's pair around its command: the base's name is a branch name, which may hold one,
    # and turns it into a quote (rm_prepare_candidate says why). $ID is a task id (valid_id): no backtick.
    RM_REASON=$(printf '%s' "$RM_REASON. The gate does not choose another base. Way out: a human merges the pull request on the forge, then " | tr '`' "'")
    RM_REASON="$RM_REASON\`bash .uak/bin/uak integrate $ID\` records it"
    return 1; }
  git -C "$TX" merge-base --is-ancestor "$task_base" "$RM_REVIEWED_TIP" || { RM_REASON='Task-Base is not in the current history'; return 1; }
  git -C "$TX" diff --quiet "$task_base" "$RM_REVIEWED_TIP" && { RM_REASON='The task has no implementation'; return 1; }
  if [ -z "${RM_TRAIN_AT:-}" ]; then
    RM_BUILD="$TXROOT/candidate"
    git clone -q --no-checkout "$REMOTE_URL" "$RM_BUILD" || { RM_REASON='Could not clone the current base'; return 1; }
    git -C "$RM_BUILD" config user.name "$USER_NAME"; git -C "$RM_BUILD" config user.email "$USER_EMAIL"
    git -C "$RM_BUILD" fetch -q origin "refs/heads/$BASE:refs/uak/base" || { RM_REASON='Remote base not available'; return 1; }
    RM_BASE_TIP=$(git -C "$RM_BUILD" rev-parse refs/uak/base)
  else RM_BASE_TIP=$RM_TRAIN_AT; fi
  git -C "$RM_BUILD" fetch -q "$TX" "+$RM_REVIEWED_TIP:refs/uak/task" || { RM_REASON='Task TIP not available'; return 1; }
  git -C "$RM_BUILD" checkout -q -f --detach "$RM_BASE_TIP" || return 1
  # Validates the merge with the current base without rewriting the approved SHA.
  # A conflict only in files the base declares Generated: is resolved by regenerating them (UAK-203, rm_generated_conflict).
  # A conflict only in rows the task holds (and generated files) is joined and proved (UAK-210, rm_row_conflict).
  RM_REGEN= RM_REGENERATED= RM_GEN_HINT= RM_ROWS_JOINED= RM_ROW_HINT= RM_CONFLICT_WITH=
  if ! git -C "$RM_BUILD" merge --no-ff --no-commit "$RM_REVIEWED_TIP" > "$TXROOT/candidate-merge.log" 2>&1; then
    git -C "$RM_BUILD" diff --name-only --diff-filter=U > "$TXROOT/candidate-unmerged" 2>/dev/null || :
    rm_row_conflict || {
      rm_conflict_names
      RM_REASON='Conflict with current base; a human must resolve and request a new review'; return 1;
    }
  fi
  RM_TREE=$(git -C "$RM_BUILD" write-tree) || { RM_REASON='Could not capture the candidate tree'; return 1; }
  rm_gate_scope || return 1
  [ -f "$RM_BUILD/.uak/bin/secret-scan" ] || { RM_REASON='Missing built-in secret scanner'; return 1; }
  (cd "$RM_BUILD" && bash .uak/bin/secret-scan --tracked --decisions "$TX/DECISIONS.md") > "$TXROOT/gate-secrets.log" 2>&1 || {
    RM_REASON='Secret gate red'; return 1;
  }
  # The regenerated files (UAK-203): only once the scope check and the secret scan passed, then scanned again.
  if [ -n "$RM_REGEN" ]; then
    rm_gate_env; rm_regenerate || return 1
    RM_TREE=$(git -C "$RM_BUILD" write-tree) || { RM_REASON='Could not capture the candidate tree'; return 1; }
    (cd "$RM_BUILD" && bash .uak/bin/secret-scan --tracked --decisions "$TX/DECISIONS.md") > "$TXROOT/gate-secrets.log" 2>&1 || {
      RM_REASON='Secret gate red'; return 1;
    }
  fi
}
# Generated files (UAK-148): the gate does not trust the content of a file it released from Paths. On the merge COMMIT
# (HEAD = the result with both parents, so a generator that reads history sees the task's commits, as it does on the
# task's tip), in the gate's own checkout, after smoke and Verify and with their environment (PATH, port, SSH, no time
# limit but the lock's), it runs the BASE tip's COMMAND for each released file and requires that nothing changed: no
# tracked file (content or mode, staged or not), the file still tracked, no new untracked file COMMAND left that is not
# ignored, HEAD where it was. Otherwise the merge is refused naming the file and the command, and the commit, which
# lives only in the gate's clone, is never pushed: the commit that lands is the one this ran on. A COMMAND that fails or
# is missing refuses too. The command comes from the base tip's PROJECT.md only; what it runs (kit_hashes.py of the
# candidate) just ran in smoke and Verify. Why (v6.8): 21 tasks went to the human for known-files.txt.
rm_generated_check() {
  local line= gp= cmd= head0= changed= fresh=
  [ -s "$TXROOT/merge-generated" ] || return 0
  head0=$(git -C "$RM_BUILD" rev-parse HEAD) || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    gp=${line%%$'\t'*}; cmd=${line#*$'\t'}
    git -C "$RM_BUILD" ls-files --others --exclude-standard > "$TXROOT/gen-before" 2>/dev/null
    (cd "$RM_BUILD" && { uak_caller_ssh 2>/dev/null || :; } && PATH="${RM_GATE_PATH:-$PATH}" UAK_MAIN_CHECKOUT="${RM_MAIN:-}" UAK_PORT="${RM_GATE_PORT:-}" bash -c "$cmd" < /dev/null) > "$TXROOT/gate-generated.log" 2>&1 ||
      { RM_REASON="Generated file $(rm_reason_text "$gp"): its command failed or is missing ($(rm_reason_text "$cmd"))$(rm_gate_log generated)"; return 1; }
    [ "$(git -C "$RM_BUILD" rev-parse HEAD 2>/dev/null)" = "$head0" ] && git -C "$RM_BUILD" diff --cached --quiet ||
      { RM_REASON="Generated file $(rm_reason_text "$gp"): its command ($(rm_reason_text "$cmd")) moved HEAD or staged changes"; return 1; }
    git -C "$RM_BUILD" ls-files --others --exclude-standard 2>/dev/null | grep -vxF -f "$TXROOT/gen-before" > "$TXROOT/gen-after" || :
    fresh=$(head -n 5 "$TXROOT/gen-after" | tr '\n' ' ')
    [ -z "$fresh" ] || { RM_REASON="Generated file $(rm_reason_text "$gp"): its command ($(rm_reason_text "$cmd")) left untracked files: $(rm_reason_text "${fresh% }")"; return 1; }
    changed=$(git -C "$RM_BUILD" -c core.quotePath=false diff --name-only HEAD 2>/dev/null | head -n 5 | tr '\n' ' ')
    [ -z "$changed" ] || {
      case "$changed" in
        "$gp ") RM_REASON="Generated file $(rm_reason_text "$gp") differs from what its command produces ($(rm_reason_text "$cmd")): run it and commit the result";;
        *) RM_REASON="Generated file $(rm_reason_text "$gp"): its command ($(rm_reason_text "$cmd")) changed other files too: $(rm_reason_text "${changed% }")";;
      esac
      return 1
    }
    git -C "$RM_BUILD" ls-files --error-unmatch -- "$gp" > /dev/null 2>&1 ||
      { RM_REASON="Generated file $(rm_reason_text "$gp") is not in the merge result (a deletion is the human's)"; return 1; }
  done < "$TXROOT/merge-generated"
  return 0
}
# A conflict only in generated files (UAK-203). After a merge that stopped on conflicts: when every unmerged path is a
# file the BASE tip's PROJECT.md declares `Generated:` (once, never the branch's lines), each one a plain file (mode
# 100644 at every stage) that both sides changed in place (stages 2 and 3 are the base tip's and the reviewed tip's blob
# at that same path, stage 1 the single merge base's, or no stage 1 and no file in the merge base: add/add), it takes
# the branch's side of each, stages it, writes the paths and the base's commands to merge-regen and sets RM_REGEN;
# rm_regenerate puts the command's output there later. Anything else (another file, a deletion, a rename, a symlink, a
# mode, a criss-cross history with no single merge base) returns 1 before anything is resolved, and the caller refuses
# as before. RM_GEN_HINT keeps "PATH<TAB>COMMAND" of the generated files among the conflicts, refused or not, for the
# human's hint. Runs only on a conflict: the clean merge starts no process for it.
rm_generated_conflict() {
  local gl="$TXROOT/merge-conflict-gen" u="$TXROOT/merge-unmerged" v="$TXROOT/merge-conflict-verdict" mb= verdict= gp= s1= s2= s3= cmd=
  RM_REGEN= RM_GEN_HINT=; : > "$TXROOT/merge-regen"; : > "$TXROOT/merge-gen-hint"
  git -C "$RM_BUILD" show "$RM_BASE_TIP:.uak/PROJECT.md" 2>/dev/null | uak_generated_list > "$gl" 2>/dev/null
  [ -s "$gl" ] || return 1
  git -C "$RM_BUILD" ls-files -u -z > "$u.z" 2>/dev/null || return 1
  tr '\n\000' '\001\n' < "$u.z" > "$u" || return 1
  [ -s "$u" ] || return 1
  UAK_GC_GEN=$gl UAK_GC_HINT="$TXROOT/merge-gen-hint" awk '
    BEGIN { f = ENVIRON["UAK_GC_GEN"]; while ((getline l < f) > 0) { t = index(l, "\t"); p = substr(l, 1, t - 1); n[p]++; c[p] = substr(l, t + 1) }
            close(f); hint = ENVIRON["UAK_GC_HINT"]; ok = 1 }
    { t = index($0, "\t"); split(substr($0, 1, t - 1), m, " "); p = substr($0, t + 1)
      if (!(p in seen)) { seen[p] = 1; order[++np] = p; if (n[p] == 1) print p "\t" c[p] >> hint }
      mode[p, m[3]] = m[1]; sha[p, m[3]] = m[2] }
    END {
      for (i = 1; i <= np; i++) {
        p = order[i]
        if (n[p] != 1 || index(p, "\001") || index(p, "\r") || sha[p, 2] == "" || sha[p, 3] == "") ok = 0
        for (s = 1; s <= 3; s++) if (sha[p, s] != "" && mode[p, s] != "100644") ok = 0
      }
      if (!ok) { print "no"; exit }
      print "ok"
      for (i = 1; i <= np; i++) { p = order[i]; print p "\t" (sha[p, 1] == "" ? "-" : sha[p, 1]) "\t" sha[p, 2] "\t" sha[p, 3] "\t" c[p] }
    }' "$u" > "$v" || return 1
  [ ! -s "$TXROOT/merge-gen-hint" ] || RM_GEN_HINT=$(cat "$TXROOT/merge-gen-hint")
  IFS= read -r verdict < "$v"; [ "$verdict" = ok ] || return 1
  mb=$(git -C "$RM_BUILD" merge-base --all "$RM_BASE_TIP" "$RM_REVIEWED_TIP" 2>/dev/null) || return 1
  case "$mb" in ''|*[!0-9a-f]*) return 1;; esac
  while IFS="$(printf '\t')" read -r gp s1 s2 s3 cmd; do
    [ "$s2" = "$(git -C "$RM_BUILD" rev-parse -q --verify "$RM_BASE_TIP:$gp" 2>/dev/null)" ] &&
      [ "$s3" = "$(git -C "$RM_BUILD" rev-parse -q --verify "$RM_REVIEWED_TIP:$gp" 2>/dev/null)" ] || return 1
    if [ "$s1" = - ]; then ! git -C "$RM_BUILD" cat-file -e "$mb:$gp" 2>/dev/null || return 1
    else [ "$s1" = "$(git -C "$RM_BUILD" rev-parse -q --verify "$mb:$gp" 2>/dev/null)" ] || return 1; fi
  done <<EOF
$(sed 1d "$v")
EOF
  while IFS="$(printf '\t')" read -r gp s1 s2 s3 cmd; do
    git -C "$RM_BUILD" checkout -q --theirs -- "$gp" && git -C "$RM_BUILD" add -- "$gp" || return 1
    printf '%s\t%s\n' "$gp" "$cmd" >> "$TXROOT/merge-regen"
  done <<EOF
$(sed 1d "$v")
EOF
  [ -z "$(git -C "$RM_BUILD" ls-files -u 2>/dev/null)" ] || return 1
  RM_REGEN=yes
}
# A conflict only in rows of Markdown tables the task holds (UAK-210), and in generated files (UAK-203). A task whose
# Paths name no `row:` is decided here in the shell and goes to rm_generated_conflict exactly as before (no git, no
# python). Otherwise every unmerged path must be a generated file of the base or a .md/.markdown file the task holds only
# by rows, a plain file both sides changed in place (stages 1, 2, 3 at mode 100644 are the single merge base's, the base
# tip's and the reviewed tip's blobs). For each, regions.py rowjoin builds the file from the base with the task's rows,
# the file is written as a blob (no filters: its bytes as built) and THAT blob is proved by regions.py rowproof (with
# the merge base) before anything is staged; then all of them are staged, and the generated files go to
# rm_generated_conflict. Any failure returns 1 with nothing of the Markdown files staged, and the caller refuses as
# today. RM_ROW_HINT names the files that were built and proved, refused or not, for the human's hint; RM_ROWS_JOINED
# the files staged.
rm_row_conflict() {
  local paths= rs="$TXROOT/merge-row-specs" u="$TXROOT/merge-row-unmerged" gl="$TXROOT/merge-row-gen"
  local cand="$TXROOT/merge-row-files" st="$TXROOT/merge-row-staged" out="$TXROOT/merge-row-out" tab= ok=yes mb= f= s1= s2= s3= p= blob=
  local j= why="$TXROOT/merge-item-why"
  RM_ROWS_JOINED= RM_ROW_HINT=
  paths=$(rm_task_value Paths)
  # UAK-223: entries of a list (PATH#NAME:item:KEY, PATH#NAME:new:item:KEY) are joined like rows, by itemjoin/itemproof.
  case "$paths" in *'#'*row:*|*'#'*:item:*) ;; *) rm_generated_conflict; return $?;; esac
  tab=$(printf '\t')
  { normalize_paths "$paths" > "$rs" 2>/dev/null && grep -Eq "^[^$tab]+$tab((new:)?row:|[A-Za-z_][A-Za-z0-9_]*:(new:)?item:)" "$rs"; } || { rm_generated_conflict; return $?; }
  git -C "$RM_BUILD" show "$RM_BASE_TIP:.uak/PROJECT.md" 2>/dev/null | uak_generated_list 2>/dev/null | cut -f1 > "$gl"
  git -C "$RM_BUILD" ls-files -u -z > "$u.z" 2>/dev/null || { rm_generated_conflict; return $?; }
  tr '\n\000' '\001\n' < "$u.z" | awk '
    { t = index($0, "\t"); split(substr($0, 1, t - 1), m, " "); p = substr($0, t + 1)
      if (!(p in seen)) { seen[p] = 1; order[++np] = p }
      sha[p, m[3]] = m[2]; if (m[1] != "100644") bad[p] = 1 }
    END { for (i = 1; i <= np; i++) { p = order[i]; printf "%s", ((p in bad) ? "x" : "f")
            for (s = 1; s <= 3; s++) printf "\t%s", (sha[p, s] == "" ? "-" : sha[p, s])
            print "\t" p } }' > "$u" || { rm_generated_conflict; return $?; }
  : > "$cand"
  while IFS="$tab" read -r f s1 s2 s3 p <&3; do
    case "$p" in *"$(printf '\001')"*|*"$(printf '\r')"*|'') ok=no; continue;; esac
    ! grep -qxF -- "$p" "$gl" || continue
    case "$p" in *.[mM][dD]|*.[mM][aA][rR][kK][dD][oO][wW][nN]) printf '%s\t%s\t%s\t%s\t%s\n' "$f" "$s1" "$s2" "$s3" "$p" >> "$cand";;
      *) if UAK_IP=$p awk -F'\t' 'BEGIN { p = tolower(ENVIRON["UAK_IP"]) } $1 == p && $2 ~ /^[A-Za-z_][A-Za-z0-9_]*:(new:)?item:/ { f = 1 } END { exit !f }' "$rs"; then
           printf '%s\t%s\t%s\t%s\t%s\n' "$f" "$s1" "$s2" "$s3" "$p" >> "$cand"
         else ok=no; fi;; esac
  done 3< "$u"
  # No Markdown file among the conflicts: the generated files' path, as before.
  [ -s "$cand" ] || { rm_generated_conflict; return $?; }
  mb=$(git -C "$RM_BUILD" merge-base --all "$RM_BASE_TIP" "$RM_REVIEWED_TIP" 2>/dev/null) || mb=
  case "$mb" in ''|*[!0-9a-f]*) mb=; ok=no;; esac
  : > "$st"
  while [ -n "$mb" ] && IFS="$tab" read -r f s1 s2 s3 p <&3; do
    [ "$f" = f ] && [ "$s1" != - ] && [ "$s2" != - ] && [ "$s3" != - ] &&
      [ "$s1" = "$(git -C "$RM_BUILD" rev-parse -q --verify "$mb:$p" 2>/dev/null)" ] &&
      [ "$s2" = "$(git -C "$RM_BUILD" rev-parse -q --verify "$RM_BASE_TIP:$p" 2>/dev/null)" ] &&
      [ "$s3" = "$(git -C "$RM_BUILD" rev-parse -q --verify "$RM_REVIEWED_TIP:$p" 2>/dev/null)" ] || { ok=no; continue; }
    rm -f "$out"; : > "$why"
    case "$p" in *.[mM][dD]|*.[mM][aA][rR][kK][dD][oO][wW][nN]) j=row;; *) j=item;; esac
    # An item file the gate could not join or prove: its reason is said, the merge goes to the human.
    regions_py ${j}join --repo "$RM_BUILD" --mb "$mb" --base "$RM_BASE_TIP" --tip "$RM_REVIEWED_TIP" --path "$p" --specs "$rs" --out "$out" > "$why" 2>&1 < /dev/null &&
      [ -f "$out" ] || { ok=no; [ "$j" = row ] || say "ITEMS $ID: $p was not joined: $(head -n 3 "$why" | tr '\n\r' '  ' | sed 's/ *$//')"; continue; }
    # The proof runs on the blob that will be staged, never on what the builder says it wrote.
    blob=$(git -C "$RM_BUILD" hash-object -w --no-filters --stdin < "$out") || { ok=no; continue; }
    case "$blob" in ''|*[!0-9a-f]*) ok=no; continue;; esac
    regions_py ${j}proof --repo "$RM_BUILD" --mb "$mb" --base "$RM_BASE_TIP" --tip "$RM_REVIEWED_TIP" --path "$p" --specs "$rs" --result "$blob" > "$why" 2>&1 < /dev/null ||
      { ok=no; [ "$j" = row ] || say "ITEMS $ID: $p was not joined: the proof refused it: $(head -n 3 "$why" | tr '\n\r' '  ' | sed 's/ *$//')"; continue; }
    printf '%s\t%s\n' "$blob" "$p" >> "$st"
    RM_ROW_HINT="$RM_ROW_HINT${RM_ROW_HINT:+$'\n'}$p"
  done 3< "$cand"
  # Refused: nothing is staged; rm_generated_conflict only fills RM_GEN_HINT (a Markdown file is still unmerged, so it
  # returns before resolving anything).
  [ "$ok" = yes ] || { rm_generated_conflict > /dev/null 2>&1 || :; return 1; }
  while IFS="$tab" read -r blob p <&3; do
    git -C "$RM_BUILD" update-index --cacheinfo 100644 "$blob" "$p" && git -C "$RM_BUILD" checkout-index -f -- "$p" || return 1
  done 3< "$st"
  [ -z "$(git -C "$RM_BUILD" ls-files -u 2>/dev/null)" ] || rm_generated_conflict || return 1
  RM_ROWS_JOINED=$(cut -f2 "$st" | tr '\n' ' ' | sed 's/ $//')
}
# The regeneration (UAK-203), after the scope check and the secret scan, with the gate's environment (rm_gate_env):
# on a merge commit of the base tip and the reviewed tip (made in the gate's clone, never pushed: a generator that reads
# history sees the task's commits) checked out in a worktree of that clone under TXROOT, it runs each base command of
# merge-regen there, as the check of a generated file does (no stdin, the gate's PATH, port and SSH), each within
# Generated-Seconds (base PROJECT.md, default 600). Refused, nothing written into the clone, when a command fails, is
# missing or runs over; moves HEAD or stages; leaves an untracked file that is not ignored; changes a tracked file that
# is not one of the conflicted generated files; writes in the clone itself; or leaves the file deleted or with another
# mode. Then the regenerated blobs replace the branch's side in the clone's index and tree, and the files join
# merge-generated, so the merge commit is checked against the command again before it can land.
rm_regenerate() {
  local wt="$TXROOT/regen" tree= m0= line= gp= cmd= limit= changed= fresh= entry=
  RM_REGENERATED=
  uak_cfg_var "$TXROOT/merge-engine-project" Generated-Seconds 600; limit=$CFG
  case "$limit" in ''|*[!0-9]*|0) limit=600;; esac
  git -C "$RM_BUILD" ls-files --others --exclude-standard > "$TXROOT/regen-clone-before" 2>/dev/null
  cut -f 1 "$TXROOT/merge-regen" > "$TXROOT/regen-paths"
  tree=$(git -C "$RM_BUILD" write-tree) &&
    m0=$(git -C "$RM_BUILD" commit-tree "$tree" -p "$RM_BASE_TIP" -p "$RM_REVIEWED_TIP" -m "Merge $ID (regeneration of generated files)") &&
    git -C "$RM_BUILD" worktree add -q --detach "$wt" "$m0" > "$TXROOT/gate-regenerate.log" 2>&1 ||
    { RM_REASON="Could not prepare the regeneration of a generated file$(rm_gate_log regenerate)"; rm_regen_drop; return 1; }
  # The node_modules of the clone (gate-folders; gate-links when a caller linked one) are copied into the worktree too (the
  # same environment), never linked: a command that runs `npm ci` there would empty the clone's (UAK-486), which the smoke
  # and Verify need after.
  cat "$TXROOT/gate-links" "$TXROOT/gate-folders" 2>/dev/null | LC_ALL=C sort -u > "$TXROOT/regen-gate-folders"
  while IFS= read -r line; do
    case "$line" in "$RM_BUILD"/node_modules) entry=;; "$RM_BUILD"/*/node_modules) entry=${line#"$RM_BUILD"/}; entry=${entry%/node_modules};; *) continue;; esac
    line="$wt/${entry:+$entry/}node_modules"
    [ ! -e "$line" ] && [ ! -L "$line" ] && [ -d "${line%/*}" ] && [ -d "$RM_BUILD/${entry:+$entry/}node_modules" ] || continue
    rm_gate_node_copy "$entry" '' '' regen
  done < "$TXROOT/regen-gate-folders"
  git -C "$wt" ls-files --others --exclude-standard > "$TXROOT/regen-wt-before" 2>/dev/null
  while IFS= read -r line || [ -n "$line" ]; do
    gp=${line%%$'\t'*}; cmd=${line#*$'\t'}
    if ! rm_regen_run "$wt" "$cmd" "$limit"; then
      if [ "$RM_REGEN_LATE" = yes ]; then RM_REASON="Generated file $(rm_reason_text "$gp"): conflict with $BASE, and its command ran over $limit s ($(rm_reason_text "$cmd"))"
      else RM_REASON="Generated file $(rm_reason_text "$gp"): conflict with $BASE, and its command failed or is missing ($(rm_reason_text "$cmd"))$(rm_gate_log regenerate)"; fi
      rm_regen_drop; return 1
    fi
    RM_REASON="Generated file $(rm_reason_text "$gp"): conflict with $BASE, and its command ($(rm_reason_text "$cmd"))"
    [ "$(git -C "$wt" rev-parse HEAD 2>/dev/null)" = "$m0" ] && git -C "$wt" diff --cached --quiet ||
      { RM_REASON="$RM_REASON moved HEAD or staged changes"; rm_regen_drop; return 1; }
    fresh=$(git -C "$wt" ls-files --others --exclude-standard 2>/dev/null | grep -vxF -f "$TXROOT/regen-wt-before" | head -n 5 | tr '\n' ' ')
    [ -z "$fresh" ] || { RM_REASON="$RM_REASON left untracked files: $(rm_reason_text "${fresh% }")"; rm_regen_drop; return 1; }
    changed=$(git -C "$wt" -c core.quotePath=false diff --name-only HEAD 2>/dev/null | grep -vxF -f "$TXROOT/regen-paths" 2>/dev/null | head -n 5 | tr '\n' ' ')
    [ -z "$changed" ] || { RM_REASON="$RM_REASON changed other files too: $(rm_reason_text "${changed% }")"; rm_regen_drop; return 1; }
    fresh=$(git -C "$RM_BUILD" ls-files --others --exclude-standard 2>/dev/null | grep -vxF -f "$TXROOT/regen-clone-before" | head -n 5 | tr '\n' ' ')
    changed=$(git -C "$RM_BUILD" -c core.quotePath=false diff --name-only 2>/dev/null | head -n 5 | tr '\n' ' ')
    [ -z "$fresh$changed" ] || { RM_REASON="$RM_REASON wrote in the gate's clone: $(rm_reason_text "${changed}${fresh% }")"; RM_REASON=${RM_REASON% }; rm_regen_drop; return 1; }
  done < "$TXROOT/merge-regen"
  : > "$TXROOT/regen-blobs"
  while IFS= read -r line || [ -n "$line" ]; do
    gp=${line%%$'\t'*}; cmd=${line#*$'\t'}
    git -C "$wt" add -- "$gp" 2>/dev/null; entry=$(git -C "$wt" ls-files -s -- "$gp" 2>/dev/null)
    case "$entry" in
      '') RM_REASON="Generated file $(rm_reason_text "$gp"): conflict with $BASE, and after its command ($(rm_reason_text "$cmd")) the file is not in the result (a deletion is the human's)"; rm_regen_drop; return 1;;
      '100644 '*) printf '%s\t%s\n' "$(printf '%s' "$entry" | cut -d ' ' -f 2)" "$gp" >> "$TXROOT/regen-blobs";;
      *) RM_REASON="Generated file $(rm_reason_text "$gp"): conflict with $BASE, and its command ($(rm_reason_text "$cmd")) changed its mode (${entry%% *})"; rm_regen_drop; return 1;;
    esac
  done < "$TXROOT/merge-regen"
  rm_regen_drop
  while IFS="$(printf '\t')" read -r entry gp; do
    git -C "$RM_BUILD" update-index --cacheinfo "100644,$entry,$gp" && git -C "$RM_BUILD" checkout-index -f -- "$gp" ||
      { RM_REASON="Generated file $(rm_reason_text "$gp"): could not write the regenerated file into the candidate"; return 1; }
    RM_REGENERATED="$RM_REGENERATED${RM_REGENERATED:+ }$gp"
  done < "$TXROOT/regen-blobs"
  grep -vxF -f "$TXROOT/merge-generated" "$TXROOT/merge-regen" > "$TXROOT/regen-more" 2>/dev/null || :
  cat "$TXROOT/regen-more" >> "$TXROOT/merge-generated"
}
# One command of rm_regenerate in DIR, stopped after SECONDS (RM_REGEN_LATE=yes). The process is the gate's own child.
rm_regen_run() {
  local pid= t=0
  RM_REGEN_LATE=no
  (cd "$1" && { uak_caller_ssh 2>/dev/null || :; } && PATH="${RM_GATE_PATH:-$PATH}" UAK_MAIN_CHECKOUT="${RM_MAIN:-}" UAK_PORT="${RM_GATE_PORT:-}" exec bash -c "$2" < /dev/null) > "$TXROOT/gate-regenerate.log" 2>&1 &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$t" -ge "$3" ]; then RM_REGEN_LATE=yes; kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; return 1; fi
    sleep 1; t=$((t + 1))
  done
  wait "$pid"
}
# The regeneration worktree is a folder of the gate's temp dir: its node_modules links undone first (never followed by
# the delete, as at exit), then removed and forgotten by the clone.
rm_regen_drop() {
  local l=
  if [ -s "$TXROOT/regen-links" ]; then
    while IFS= read -r l; do
      case "$(uname -s 2>/dev/null)" in
        MINGW*|MSYS*|CYGWIN*) MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' cmd /c rmdir "$(cygpath -w "$l")" >/dev/null 2>&1 || rm -f "$l";;
        *) rm -f "$l";;
      esac
    done < "$TXROOT/regen-links"
    : > "$TXROOT/regen-links"
  fi
  rm -rf "$TXROOT/regen"; git -C "$RM_BUILD" worktree prune 2>/dev/null || :
}
# Every generated file on every merge (UAK-311). Pull requests no longer carry known-files.txt: each merge to the base
# changed the same sorted list, so every other open pull request conflicted on the forge, which then ran none of its CI
# (18 of 18 open pull requests on 2026-12-04). So, after rm_cand_merge and before smoke and Verify (single merge and each
# task of a train), for each file the BASE's PROJECT.md declares `Generated: PATH = COMMAND` (merge-generated-list, read
# from the base by rm_merge_engine; a PATH listed twice, one not tracked as a plain file in the merge, or one just
# regenerated after a conflict by rm_regenerate is left as it is), the gate commits the staged merge in its clone (HEAD
# then has both parents, so a generator that reads history sees the task's commits), runs COMMAND there (no stdin, the
# gate's PATH, port and SSH, within Generated-Seconds) and stages its output; then it puts the clone back to the staged
# merge it was (HEAD at the base tip, MERGE_HEAD the reviewed tip, the index the new tree), so the rest of the gate is
# unchanged. Refused, as the check of a generated file refuses and by its sentences, when COMMAND fails, runs over, moves
# HEAD or stages, leaves an untracked file, changes a file it does not generate, deletes the file or changes its mode.
# A file whose output differs joins RM_REGENERATED (the record's Regenerated:) and merge-generated (the check on the merge
# commit runs it again); a file that did not change leaves merge-generated: it was just checked on that same merge, so
# the command runs once, as before. RM_REGEN_CONFLICT keeps the files regenerated after a conflict: only they get the
# NOTE that the forge may still show one. No Generated: line: nothing runs, no process starts.
rm_regen_declared() {
  local todo="$TXROOT/regen-todo" gp= cmd= line= limit= c0= tree= entry= changed= fresh= other= n0= m0= b0=
  RM_REGEN_CONFLICT=${RM_REGENERATED:-}
  # A path with a tab is no line of that list (PATH<TAB>COMMAND: uak_generated_list drops it): said here, not passed over.
  [ ! -f "$TXROOT/merge-engine-project" ] || while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in *Generated:*=*) ;; *) continue;; esac
    case "${line%%Generated:*}" in *[!-*\ ]*) continue;; esac
    gp=${line#*Generated:}; gp=${gp%%=*}; gp=${gp# }; gp=${gp% }
    case "$gp" in *$'\t'*) say "NOTE $ID: the gate did not regenerate $(rm_reason_text "$gp") (Generated: in PROJECT.md of $BASE): its path holds a tab, which the kit does not read there. Write the path without the tab.";; esac
  done < "$TXROOT/merge-engine-project"
  [ -s "$TXROOT/merge-generated-list" ] || return 0
  # Each path once; one regenerated after a conflict is done already.
  [ "${RM_REGEN:-}" = yes ] || : > "$TXROOT/merge-regen"
  UAK_RD_SKIP="$TXROOT/merge-regen" awk -F'\t' '
    BEGIN { f = ENVIRON["UAK_RD_SKIP"]; while ((getline l < f) > 0) { t = index(l, "\t"); if (t) skip[substr(l, 1, t - 1)] = 1 }; close(f) }
    { n[$1]++; line[NR] = $0; p[NR] = $1 }
    END { for (i = 1; i <= NR; i++) if (n[p[i]] == 1 && !(p[i] in skip)) print line[i] }' "$TXROOT/merge-generated-list" > "$todo.all" || return 1
  : > "$todo"; : > "$TXROOT/regen-modes"
  while IFS= read -r line || [ -n "$line" ]; do
    gp=${line%%$'\t'*}
    # -z: without it Git writes a name with a letter beyond ASCII or a quote as "\303\251.txt", which equals no path.
    if git -C "$RM_BUILD" --literal-pathspecs ls-files -z -s -- "$gp" > "$TXROOT/regen-entry" 2>/dev/null; then entry=$(tr '\000' '\n' < "$TXROOT/regen-entry")
    else say "NOTE $ID: the gate did not regenerate $(rm_reason_text "$gp") (Generated: in PROJECT.md of $BASE): Git could not read it in the merge."; continue; fi
    case "$entry" in
      '100644 '*' 0'$'\t'"$gp"|'100755 '*' 0'$'\t'"$gp") printf '%s\n' "$line" >> "$todo"; printf '%s\t%s\n' "${entry%%$'\t'*}" "$line" >> "$TXROOT/regen-modes";;
    esac
  done < "$todo.all"
  [ -s "$todo" ] || return 0
  cut -f 1 "$todo" > "$TXROOT/regen-paths"
  uak_cfg_var "$TXROOT/merge-engine-project" Generated-Seconds 600; limit=$CFG
  case "$limit" in ''|*[!0-9]*|0) limit=600;; esac
  git -C "$RM_BUILD" ls-files --others --exclude-standard > "$TXROOT/regen-clone-before" 2>/dev/null
  git -C "$RM_BUILD" commit -q -m "Merge $ID (regeneration of generated files)" > "$TXROOT/gate-regenerate.log" 2>&1 &&
    c0=$(git -C "$RM_BUILD" rev-parse HEAD) ||
    { RM_REASON="Could not prepare the regeneration of a generated file$(rm_gate_log regenerate)"; return 1; }
  while IFS= read -r line || [ -n "$line" ]; do
    gp=${line%%$'\t'*}; cmd=${line#*$'\t'}
    if ! rm_regen_run "$RM_BUILD" "$cmd" "$limit"; then
      if [ "$RM_REGEN_LATE" = yes ]; then RM_REASON="Generated file $(rm_reason_text "$gp"): its command ran over $limit s ($(rm_reason_text "$cmd"))"
      else RM_REASON="Generated file $(rm_reason_text "$gp"): its command failed or is missing ($(rm_reason_text "$cmd"))$(rm_gate_log regenerate)"; fi
      return 1
    fi
    [ "$(git -C "$RM_BUILD" rev-parse HEAD 2>/dev/null)" = "$c0" ] && git -C "$RM_BUILD" diff --cached --quiet ||
      { RM_REASON="Generated file $(rm_reason_text "$gp"): its command ($(rm_reason_text "$cmd")) moved HEAD or staged changes"; return 1; }
    fresh=$(git -C "$RM_BUILD" ls-files --others --exclude-standard 2>/dev/null | grep -vxF -f "$TXROOT/regen-clone-before" | head -n 5 | tr '\n' ' ')
    [ -z "$fresh" ] || { RM_REASON="Generated file $(rm_reason_text "$gp"): its command ($(rm_reason_text "$cmd")) left untracked files: $(rm_reason_text "${fresh% }")"; return 1; }
    other=$(git -C "$RM_BUILD" diff --name-only -z HEAD 2>/dev/null | tr '\n\000' '?\n' | grep -vxF -f "$TXROOT/regen-paths" | head -n 5 | tr '\n' ' ')
    [ -z "$other" ] || { RM_REASON="Generated file $(rm_reason_text "$gp"): its command ($(rm_reason_text "$cmd")) changed other files too: $(rm_reason_text "${other% }")"; return 1; }
  done < "$todo"
  while IFS="$(printf '\t')" read -r m0 gp cmd; do
    [ -e "$RM_BUILD/$gp" ] && git -C "$RM_BUILD" add -- "$gp" 2>/dev/null ||
      { RM_REASON="Generated file $(rm_reason_text "$gp") is not in the merge result (a deletion is the human's)"; return 1; }
    entry=$(git -C "$RM_BUILD" --literal-pathspecs ls-files -s -- "$gp" 2>/dev/null)
    n0=${m0%% *}; b0=${m0#* }; b0=${b0%% *}
    case "$entry" in
      '') RM_REASON="Generated file $(rm_reason_text "$gp") is not in the merge result (a deletion is the human's)"; return 1;;
      "$n0 "*) ;;
      *) RM_REASON="Generated file $(rm_reason_text "$gp"): its command ($(rm_reason_text "$cmd")) changed its mode (${entry%% *})"; return 1;;
    esac
    entry=${entry#* }; entry=${entry%% *}
    [ "$entry" = "$b0" ] || changed="$changed$gp"$'\t'
  done < "$TXROOT/regen-modes"
  # Back to the staged merge: HEAD the base tip, MERGE_HEAD the reviewed tip (--no-ff, as rm_cand_merge), the new tree.
  tree=$(git -C "$RM_BUILD" write-tree) &&
    git -C "$RM_BUILD" checkout -q -f --detach "$RM_BASE_TIP" >> "$TXROOT/gate-regenerate.log" 2>&1 &&
    git -C "$RM_BUILD" merge -q --no-ff --no-commit -s ours "$RM_REVIEWED_TIP" >> "$TXROOT/gate-regenerate.log" 2>&1 &&
    git -C "$RM_BUILD" read-tree -u --reset "$tree" >> "$TXROOT/gate-regenerate.log" 2>&1 &&
    [ "$(git -C "$RM_BUILD" write-tree)" = "$tree" ] && [ "$(git -C "$RM_BUILD" rev-parse -q --verify MERGE_HEAD)" = "$RM_REVIEWED_TIP" ] ||
    { RM_REASON="Could not write the regenerated files into the candidate$(rm_gate_log regenerate)"; return 1; }
  RM_TREE=$tree
  # Unchanged: checked on this merge already. Changed: recorded, and checked again on the merge commit that lands.
  while IFS= read -r line || [ -n "$line" ]; do
    gp=${line%%$'\t'*}
    case $'\t'"$changed" in
      *$'\t'"$gp"$'\t'*) RM_REGENERATED="${RM_REGENERATED:-}${RM_REGENERATED:+ }$gp"
                     grep -qxF -- "$line" "$TXROOT/merge-generated" 2>/dev/null || printf '%s\n' "$line" >> "$TXROOT/merge-generated";;
      *) grep -vxF -- "$line" "$TXROOT/merge-generated" > "$TXROOT/merge-generated.new" 2>/dev/null || :
         cat "$TXROOT/merge-generated.new" > "$TXROOT/merge-generated";;
    esac
  done < "$todo"
  [ -n "$changed" ] || return 0
  (cd "$RM_BUILD" && bash .uak/bin/secret-scan --tracked --decisions "$TX/DECISIONS.md") > "$TXROOT/gate-secrets.log" 2>&1 || {
    RM_REASON='Secret gate red'; return 1;
  }
}
# The merge commit, then the generated-file check ON it (UAK-148: a generator reads the history of the result), then the
# commit the gate lands. One function so the test drives the gate's own sequence, not a copy of it.
rm_commit_and_check() {
  git -C "$RM_BUILD" commit -q -m "Merge $ID reviewed by $APPROVED_BY" || { RM_REASON='Could not create the merge commit'; return 1; }
  rm_generated_check || return 1
  RM_CANDIDATE=$(git -C "$RM_BUILD" rev-parse HEAD)
}
# Why (Reap): 9 merges went to the human queue; the fast path (merge on the forge + integrate) was not said.
rm_human_hint() {
  local pr= land=; pr=$(field "$(task_file)" PR)
  # UAK-277: `land` is named only where it works: a pull request on the forge, no conflict with the base (land refuses
  # one), and a reason about the gate's own work, not about checks, approvals or the forge (land refuses those too).
  # An unlisted reason keeps the hint main printed.
  # Also what land checks before it asks the forge for anything (land_run): gh on PATH, a GitHub remote, a pull request of
  # that repository, and (land_ready, rm_ci_commit, rm_ci_required) the checks to require KNOWN: the gate's own read of
  # them in this run (RM_CI_REQ) or Merge-Engine-Checks of the base tip with a name in it. The forge's branch protection
  # is not read here (a call on the hint path): where only it names the checks, the hint is main's line.
  if [ -n "$pr" ] && [ -z "${RM_GEN_HINT:-}${RM_ROW_HINT:-}${RM_CONFLICT_WITH:-}" ] && command -v gh >/dev/null 2>&1 &&
     case "${REMOTE_URL:-}" in *github.com[:/]*) true;; *) false;; esac &&
     printf '%s\n' "$pr" | grep -Eq '^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9][0-9]*$' &&
     { [ -n "${RM_CI_REQ:-}" ] || [ -n "$(printf '%s' "${RM_ENGINE_CHECKS:-}" | tr -d ' \t,*')" ]; }; then
    case "${RM_QUEUE_REASON:-}" in
      *'could not be read'*|*'cannot land: Merge-Engine ci needs'*) ;;
      'Verify / acceptance red'*|'Smoke red'*|'ENV: '*|'Verify passed while'*|'Scope check failed'*|'New file outside Paths'*|\
      'Region claim on'*|'Shared resource/CI needs a human'*|'Candidate validation failed'*|'Atomic publish failed'*|\
      'Queue wait exhausted'*|'Process interrupted'*|"Merge-Engine ci: the train's candidate"*) land=yes;;
    esac
  fi
  if [ -n "$land" ]; then
    say "HUMAN: review the reason; if the PR is fine, one command merges it on the forge and records it: UAK_HUMAN=NAME bash .uak/bin/uak land $ID --reason \"…\""
    say "HUMAN: by hand instead, merge $pr on the forge, then record it: an agent runs bash .uak/bin/uak integrate $ID when the merged commit has an approval; otherwise a human records it: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate $ID --reason \"…\""
  else
    say "HUMAN: review the reason; if the PR is fine, merge ${pr:-it} on the forge, then record it: an agent runs bash .uak/bin/uak integrate $ID when the merged commit has an approval; otherwise a human records it: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate $ID --reason \"…\""
  fi
  [ -z "${RM_GEN_HINT:-}" ] || generated_conflict_hint "$RM_GEN_HINT"
  [ -z "${RM_ROW_HINT:-}" ] || row_conflict_hint "$RM_ROW_HINT"
  [ -z "${RM_CONFLICT_WITH:-}" ] || say "$RM_CONFLICT_WITH"
}
# A conflict names the other task (UAK-228): for each conflicting file (three at most), the tasks whose merges changed it
# on the base side since the merge base (the gate's "Merge ID reviewed by" commits, or a forge merge of a task's branch).
# Why (UAK-226, 2026-12-01): the gate said only "Conflict with current base" and the task being merged.
rm_conflict_names() {
  local f= mb= others= list= n=0
  RM_CONFLICT_WITH=
  [ -s "$TXROOT/candidate-unmerged" ] || return 0
  mb=$(git -C "$RM_BUILD" merge-base "$RM_BASE_TIP" "$RM_REVIEWED_TIP" 2>/dev/null) || return 0
  while IFS= read -r f; do
    [ -n "$f" ] && [ "$n" -lt 3 ] || continue
    others=$(rm_tasks_of_file "$mb" "$f")
    [ -n "$others" ] || continue
    n=$((n + 1)); list="${list}${list:+; }$f: $ID (being merged) and $others"
  done < "$TXROOT/candidate-unmerged"
  [ -z "$list" ] || RM_CONFLICT_WITH="CONFLICT $ID: two tasks changed the same lines: $list. The owner of $ID merges origin/$BASE into its branch, resolves, pushes and hands in again: uak done $ID"
}
rm_tasks_of_file() { # $1 merge base, $2 file: "HACK-002 (in main since abc1234), ..." for the task merges that changed it
  local c= s= t= br= out= where=
  git -C "$RM_BUILD" log --first-parent --format='%H %s' "$1..$RM_BASE_TIP" -- "$2" 2>/dev/null > "$TXROOT/conflict-log" || return 0
  while read -r c s; do
    t=$(printf '%s\n' "$s" | sed -n 's/^Merge \([A-Za-z][A-Za-z0-9]*-[0-9][0-9]*\) reviewed by .*/\1/p')
    if [ -z "$t" ]; then
      br=$(printf '%s\n' "$s" | sed -n 's@^Merge pull request #[0-9]* from [^/ ]*/\([^ ]*\)$@\1@p')
      [ -z "$br" ] || t=$(grep -lxF -- "Branch: $br" "$TX"/tasks/*.md 2>/dev/null | head -n 1 | sed 's@.*/@@;s@\.md$@@')
    fi
    valid_id "$t" 2>/dev/null || continue
    case ", $out" in *", $t ("*) continue;; esac
    where="in $BASE since $(printf '%s' "$c" | cut -c 1-7)"
    if [ -n "${RM_TRAIN_BASE:-}" ] && ! git -C "$RM_BUILD" merge-base --is-ancestor "$c" "$RM_TRAIN_BASE" 2>/dev/null; then where='earlier in this candidate'; fi
    out="${out}${out:+, }$t ($where)"
  done < "$TXROOT/conflict-log"
  printf '%s' "$out"
}
rm_already_integrated() {
  local rec=; rec=$(task_file)
  say "OK merge $ID | already INTEGRATED by $(field "$rec" Merged-By | grep . || field "$rec" Owner) | $(field "$rec" Merge-Commit | cut -c 1-12) | nothing to do"
}
# ---- The merge train (UAK-228). Every task that is approved and waiting is merged into ONE candidate, each on the tree as
# it is at its turn and checked as a single merge is (rm_cand_merge); the candidate is tested once, and the base becomes
# exactly that commit in one atomic push of base and claims. Why: on 2026-11-30 four approved tasks took two hours to land,
# one at a time, each waiting for the base's CI after the one before; the base was red six times on commits that were
# never the commit that had been tested.
# Merge-Train-Max (PROJECT.md, default 8): the most tasks in one candidate; 1 is today's merge, one task at a time.
# The train's keys are read from PROJECT.md on the remote base, as coord_init read it (coord-source), never from claims.
# Why (review of UAK-228): rm_config reads only the authority keys and meta/config.md, so these were never seen.
rm_base_config() { uak_cfg_var "$TXROOT/coord-source" "$1" "$2"; printf '%s' "$CFG"; }
rm_train_max() {
  local m=; m=$(rm_base_config Merge-Train-Max 8)
  case "$m" in ''|*[!0-9]*) m=8;; esac
  [ "$m" -ge 1 ] || m=1
  printf '%s' "$m"
}
rm_nth() { local n=$1; shift; printf '%s\n' "$@" | sed -n "${n}p"; }
rm_count() { printf '%s\n' "$@" | grep -c . | tr -d ' '; }
# rm_reason_text TEXT: TEXT from outside the kit (a file name, a generated file's command, a check's name or what the forge
# answered, what regions.py printed) as a gate reason may show it, cleaned the way rm_gate_log cleans a line: CR and LF
# spaces (one_line), then the kit's one cleaner (lib/untrusted.sh, uak_clean, no cut: a control byte, a bad byte or a
# hidden character is one "?", a tab a space), then a backtick a quote (a pair on the card marks the gate's own command)
# and the readers' log marker, the six bytes "(log: " (both drop a "(log: …)" note up to its ")"), made impossible to
# complete, whatever the kit writes before or after the text (UAK-328): "(log: " inside it loses its colon, as on main;
# a "(log" that only colons follow to the end ("(log", "(log:", "(log::") gets a ")" after it, so neither the kit's ": "
# nor its " " after the text can finish it; and a text that starts "log: " loses that colon, as the kit writes "(" before
# some texts. The rule runs last, after every step that adds, drops or cuts characters (a caller cuts before it). A
# "(log:" followed by anything else is no note and stays, as on main (test_gate_reasons_way_out pins "(log:x" and a
# final "(log)"). A text with none of those comes out byte for byte as it came, so every message with an ordinary name
# is main's. When the cleaner cannot run (exit 3: an awk that reads characters) or fails, a fixed text stands in its
# place, never the raw text; status 0 either way. The caller decides on the raw text and passes only what it shows. Why (UAK-261, round 4):
# six reasons still showed a name an agent chose as it came, and a file named like one plain kit command between two
# backticks reached the card as the gate's.
rm_reason_text() {
  local t= rc=
  if t=$( { . "${UAK_BIN:-${BASH_SOURCE[0]%/lib/*}}/lib/untrusted.sh" && one_line "$1" | uak_clean 0; } 2>/dev/null); then
    printf '%s' "$t" | LC_ALL=C tr '`' "'" | LC_ALL=C sed 's/(log: /(log /g;s/^log: /log /;s/(log\(:*\)$/(log)\1/'
    return 0
  else
    rc=$?
  fi
  case "$rc" in
    3) printf '%s' "(not shown: this machine's awk reads characters, not bytes, so the kit cannot clean it)";;
    *) printf '(not shown: the kit'"'"'s cleaner of untrusted text failed, exit %s)' "$rc";;
  esac
  return 0
}
# The tasks of the next candidate, in order, the head ($ID) always one of them. A task joins when it is in REVIEW, its
# current tip has its approval, its dependencies are INTEGRATED (one that depends on another task of the train waits for
# the next candidate) and the merge would be allowed today: as the identity that queued it when it waits in the queue, or
# as this identity (the owner's minutes after the approval, Merge-Adopt-Seconds, hold). The order: the queue's (Queued, or
# the approval's time for a task nobody queued), then the ID; at most Merge-Train-Max, the head kept.
rm_train_pick() {
  local max= t= key= who= head=$ID out="$TXROOT/train-pick" split= n=
  max=$(rm_train_max); : > "$out"
  key=$(field "$TX/queue/$head.md" Queued); case "$key" in ''|*[!0-9]*) key=$NOW;; esac
  printf '%s %s\n' "$key" "$head" >> "$out"
  split=
  [ "$(field "$TX/queue/train.md" State)" != SPLIT ] || split=" $(field "$TX/queue/train.md" Split-Members) "
  if [ "$max" -gt 1 ]; then
    for t in "$TX"/tasks/*.md; do
      [ -f "$t" ] || continue
      t=$(field "$t" ID); valid_id "$t" || continue
      [ "$t" != "$head" ] || continue
      [ "$(field "$TX/tasks/$t.md" State)" = REVIEW ] || continue
      who=$AGENT
      if [ "$(field "$TX/queue/$t.md" State)" = WAITING ]; then
        who=$(field "$TX/queue/$t.md" Owner); [ -n "$who" ] || who=$AGENT
        key=$(field "$TX/queue/$t.md" Queued)
      else
        case "$(field "$TX/queue/$t.md" State)" in HUMAN|RETURNED|TESTING) continue;; esac
        key=$(field "$TX/reviews/$t.md" Reviewed)
      fi
      case "$key" in ''|*[!0-9]*) key=$NOW;; esac
      if ! rm_train_ok "$t" "$who"; then
        # Told why, one line per task, when it was reviewed or queued (a task nobody reviewed yet is not waiting).
        [ -f "$TX/reviews/$t.md" ] || [ -f "$TX/queue/$t.md" ] || continue
        rm_train_left "$t" "$(cat "$TXROOT/train-ok-why" 2>/dev/null)"
        continue
      fi
      printf '%s %s\n' "$key" "$t" >> "$out"
    done
  fi
  sort -n -k1,1 -k2,2 "$out" | awk '{ print $2 }' > "$out.all"
  # A candidate red on the forge was split: its first half alone is the next one, the head only when it is in that half.
  # Why (review of UAK-228): the head was always added back, so the "half" could be the same set in another order.
  if [ -n "$split" ]; then
    while IFS= read -r t; do case "$split" in *" $t "*) printf '%s\n' "$t";; esac; done < "$out.all" > "$out.half"
    if [ -s "$out.half" ]; then
      while IFS= read -r t; do
        grep -qxF -- "$t" "$out.half" || rm_train_left "$t" "the last candidate was red on the forge, and the first half of it ($(printf '%s' "$split" | sed 's/^ //;s/ $//')) is tested alone first"
      done < "$out.all"
      cp "$out.half" "$out.all"; grep -qxF -- "$head" "$out.all" || head=
    fi
  fi
  # The head first among equals of the cap: the others by queue order, then the head put back in its place.
  n=$max; [ -z "$head" ] || n=$((max - 1))
  { [ -z "$head" ] || printf '%s\n' "$head"; awk -v h="$head" '$0 != h' "$out.all" | head -n "$n"; } > "$out.ids"
  while IFS= read -r t; do
    if grep -qxF -- "$t" "$out.ids"; then printf '%s\n' "$t"
    else rm_train_left "$t" "the candidate is full (Merge-Train-Max: $max); it joins the next one"; fi
  done < "$out.all"
}
# A task that does not join this candidate, and why: kept in a file (rm_train_pick runs in $(...)) and said once per merge
# by rm_train_say_left. Why (review of UAK-228): a task left out was not told, and nobody knew why it stayed in REVIEW.
rm_train_left() {
  [ -n "$2" ] || return 0
  cat "$TXROOT/train-left" "$TXROOT/train-left-said" 2>/dev/null | grep -q "^TRAIN: $1 left out" && return 0
  printf '%s\n' "TRAIN: $1 left out of this candidate: $(one_line "$2"). It stays in REVIEW; nothing was queued for a human." >> "$TXROOT/train-left"
}
rm_train_say_left() {
  local l=
  [ -s "$TXROOT/train-left" ] || return 0
  while IFS= read -r l; do say "$l"; done < "$TXROOT/train-left"
  # The task's owner is told too, as a request to task:ID, in the next transaction of this merge (rm_train_tell).
  # Why (review of UAK-228): the line reached only the identity that merged, and the owner never knew why it waited.
  cat "$TXROOT/train-left" >> "$TXROOT/train-tell"
  cat "$TXROOT/train-left" >> "$TXROOT/train-left-said"; : > "$TXROOT/train-left"
}
# Each line of a task left out, to its owner as a request, unless the same request with the same reason is already in the
# message log: once per reason, not at every merge (a line said again in a later merge finds itself there).
rm_train_tell() {
  local l= m= text=
  while IFS= read -r l; do
    m=$(printf '%s\n' "$l" | sed -n 's/^TRAIN: \([^ ]*\) left out of this candidate: .*/\1/p'); valid_id "$m" || continue
    text="Merge of $m: ${l#TRAIN: }"
    grep -qF -- "| task:$m | request | $m | $(one_line "$text" | tr '|' '/')" "$TX/$MSG_LOG" 2>/dev/null || msg_append "task:$m" request "$m" "$text"
  done < "$TXROOT/train-tell"
}
rm_train_ok() { # $1 a task, $2 the identity that merges it (default: this one): may it join a candidate now? Why not: $TXROOT/train-ok-why
  : > "$TXROOT/train-ok-why"
  ( ID=$1; AGENT=${2:-$AGENT}; RECORD=$(task_file); CLAIM=$(claim_file); why="$TXROOT/train-ok-why"
    [ "$(field "$RECORD" State)" = REVIEW ] || exit 1
    resolve_task_tip >/dev/null 2>&1 || { printf '%s' "$RM_REASON" > "$why"; exit 1; }
    approval_check "$RM_TIP" "$(field "$RECORD" PR)" >/dev/null 2>&1 || { rm_approval_why "$RM_TIP" > "$why"; exit 1; }
    RM_ACTION=check; rm_coord_mutate >/dev/null 2>&1 && exit 0
    case "$RM_REASON" in
      "$ID depends on "*) printf 'it depends on %s, which is %s, not INTEGRATED: it joins a candidate once %s has landed' "$DO_DEP" "$DO_ST" "$DO_DEP" > "$why";;
      *) printf '%s' "$RM_REASON" > "$why";;
    esac
    exit 1 )
}
# Why the approval of $ID does not hold for the tip $1, in words: rejected, made by its own author, for an older tip.
rm_approval_why() {
  local rv="$TX/reviews/$ID.md" who= sha=
  [ "$RM_REVIEW_MODE" = claims ] && [ -f "$rv" ] || { printf '%s' "$RM_REASON"; return 0; }
  who=$(field "$rv" Reviewer); sha=$(field "$rv" SHA)
  if [ "$(field "$rv" Verdict)" != approve ]; then printf 'its last review is a %s by %s on %s' "$(field "$rv" Verdict)" "$who" "$(printf '%s' "$sha" | cut -c 1-7)"
  elif [ "$who" = "$(field "$RECORD" Owner)" ]; then printf 'its only approval is by its own author, %s' "$who"
  elif [ "$sha" != "$1" ]; then printf 'its approval is for an older tip (%s approved %s; the tip is now %s): it needs a review of the tip' "$who" "$(printf '%s' "$sha" | cut -c 1-7)" "$(printf '%s' "$1" | cut -c 1-7)"
  else printf '%s' "$RM_REASON"; fi
}
# What the finalize needs of each task of the train, kept beside the candidate (and on claims while the forge tests it).
rm_train_save_vals() {
  mkdir -p "$TXROOT/train"
  printf '%s\n' "ID: $ID" "Tip: $RM_REVIEWED_TIP" "Approved-By: $APPROVED_BY" "Commit: $RM_CANDIDATE" \
    "Regenerated: ${RM_REGENERATED:-}" "Regenerated-Conflict: ${RM_REGEN_CONFLICT:-}" "Rows-Joined: ${RM_ROWS_JOINED:-}" "Generated-Accepted: ${RM_GEN_ACCEPTED:-}" \
    "Reads-List: ${RM_READS_LIST:-}" "Reads-Lines: $(printf '%s' "${RM_READS_LINES:-}" | tr '\n' '\036')" \
    "CI-Released: $RM_CI_RELEASED" "CI-Count: $RM_CI_COUNT" "CI-Checks: $(one_line "$RM_CI_CHECKS")" > "$TXROOT/train/$ID.md"
}
rm_train_load() { # $1 ID, from $TXROOT/train: sets the globals rm_record_integrated reads
  local v="$TXROOT/train/$1.md"
  [ -f "$v" ] || { RM_REASON="The values of $1 in the train are missing"; return 1; }
  ID=$1; RECORD=$(task_file); CLAIM=$(claim_file)
  RM_REVIEWED_TIP=$(field "$v" Tip); APPROVED_BY=$(field "$v" Approved-By); RM_CANDIDATE=$(field "$v" Commit)
  RM_REGENERATED=$(field "$v" Regenerated); RM_ROWS_JOINED=$(field "$v" Rows-Joined); RM_GEN_ACCEPTED=$(field "$v" Generated-Accepted)
  RM_READS_LIST=$(field "$v" Reads-List); RM_READS_LINES=$(field "$v" Reads-Lines | tr '\036' '\n')
  RM_CI_RELEASED=$(field "$v" CI-Released); RM_CI_COUNT=$(field "$v" CI-Count); RM_CI_CHECKS=$(field "$v" CI-Checks)
  RM_SMOKE_NOTE=${RM_TRAIN_SMOKE:-full}
  RM_ADOPTED=no; [ "$(field "$RECORD" Owner)" = "$AGENT" ] || RM_ADOPTED=yes
  return 0
}
# Builds the candidate: the base, then each task merged in turn on the commit before it. A task that cannot be merged
# leaves the candidate: to the human with its reason (what a single merge sends there), or out of this candidate when it
# only waits (its checks still running), and the rest go on. Sets RM_TRAIN_BASE, RM_TRAIN_IDS and RM_TRAIN_COMMITS.
rm_train_build() {
  local head=$ID m= prev=
  RM_TRAIN_IDS= RM_TRAIN_COMMITS= RM_TRAIN_LEFT= RM_TRAIN_AT=
  rm_train_say_left
  rm -rf "$TXROOT/candidate" "$TXROOT/train"; RM_BUILD="$TXROOT/candidate"
  git clone -q --no-checkout "$REMOTE_URL" "$RM_BUILD" || { RM_REASON='Could not clone the current base'; return 1; }
  git -C "$RM_BUILD" config user.name "$USER_NAME"; git -C "$RM_BUILD" config user.email "$USER_EMAIL"
  git -C "$RM_BUILD" fetch -q origin "refs/heads/$BASE:refs/uak/base" || { RM_REASON='Remote base not available'; return 1; }
  RM_TRAIN_BASE=$(git -C "$RM_BUILD" rev-parse refs/uak/base); prev=$RM_TRAIN_BASE
  for m in "$@"; do
    ID=$m; RM_TRAIN_AT=$prev; RM_CI_RELEASED=no RM_CI_COUNT=0 RM_CI_CHECKS= RM_GEN_ACCEPTED=
    if rm_cand_merge && rm_gate_env && rm_regen_declared && rm_commit_and_check; then
      rm_reads_check; rm_train_save_vals
      prev=$RM_CANDIDATE; RM_TRAIN_IDS="$RM_TRAIN_IDS $m"; RM_TRAIN_COMMITS="$RM_TRAIN_COMMITS $prev"
      continue
    fi
    git -C "$RM_BUILD" merge --abort > /dev/null 2>&1 || :
    git -C "$RM_BUILD" checkout -q -f --detach "$prev" > /dev/null 2>&1 || { RM_REASON='Could not go back to the candidate'; ID=$head; RM_TRAIN_AT=; return 1; }
    case "$RM_REASON" in
      'Merge-Engine ci: waiting'*) say "MERGE_WAIT $m | $RM_REASON. Left out of this candidate; nothing was queued for a human.";;
      # Its approval no longer holds for its tip (the author pushed since the candidate was chosen): it waits for a review,
      # as a single merge's precheck says, never a human's problem.
      'Missing verifiable approval on claims'|'Approval missing, rejected, self-made or stale for the current SHA'|'GitHub shows no current independent approval on this SHA'*)
         rm_train_left "$m" "while the candidate was built, $(rm_approval_why "$RM_REVIEWED_TIP")"; rm_train_say_left;;
      *) RM_QUEUE_REASON=$RM_REASON
         RM_KEEP_LOCK=yes rm_coord_update human || :
         say "MERGE_HUMAN $m | $RM_QUEUE_REASON"; rm_human_hint; RM_CONFLICT_WITH=
         RM_TRAIN_LEFT="$RM_TRAIN_LEFT $m";;
    esac
  done
  ID=$head; RECORD=$(task_file); CLAIM=$(claim_file); RM_TRAIN_AT=
  RM_TRAIN_IDS=${RM_TRAIN_IDS# }; RM_TRAIN_COMMITS=${RM_TRAIN_COMMITS# }
  return 0
}
# Tests the candidate up to its Kth task (the commit after it): the project's smoke once, then the Verify of each of its
# tasks, on that exact commit. A job that fails is run again alone, with no change, only when $2 is yes and only once
# for the candidate: green the second time, it is recorded as unstable (RM_TRAIN_UNSTABLE) and blames nobody. A red sets
# RM_TRAIN_JOB and RM_TRAIN_LINES (the job and the lines that failed).
rm_train_test() {
  local k=$1 again=$2 c= i= m= verify= job= missing=
  RM_TRAIN_JOB= RM_TRAIN_LINES=
  c=$(rm_nth "$k" $RM_TRAIN_COMMITS)
  git -C "$RM_BUILD" checkout -q -f --detach "$c" || { RM_TRAIN_JOB='checkout'; RM_TRAIN_LINES="could not check out $c"; return 1; }
  rm_gate_env
  RM_SMOKE_FROM=$RM_TRAIN_BASE; rm_smoke_scope; RM_SMOKE_FROM=; RM_TRAIN_SMOKE="train of $k: $RM_SMOKE_NOTE"
  i=0
  while [ "$i" -le "$k" ]; do
    if [ "$i" -eq 0 ]; then job=smoke; m=$ID
    else m=$(rm_nth "$i" $RM_TRAIN_IDS); job="Verify of $m"; fi
    i=$((i + 1))
    if rm_train_job "$job" "$m"; then continue; fi
    if [ "$again" = yes ]; then
      again=no
      git -C "$RM_BUILD" checkout -q -f --detach "$c" > /dev/null 2>&1 || :
      if rm_train_job "$job" "$m"; then RM_TRAIN_UNSTABLE="${RM_TRAIN_UNSTABLE}${RM_TRAIN_UNSTABLE:+|}$job"; continue; fi
    fi
    RM_TRAIN_JOB=$job
    if [ "$job" = smoke ]; then RM_TRAIN_LINES=$(ID=$m; rm_gate_log smoke); else RM_TRAIN_LINES=$(ID=$m; rm_gate_log verify); fi
    RM_TRAIN_LINES=${RM_TRAIN_LINES#: }
    return 1
  done
  git -C "$RM_BUILD" diff --quiet && git -C "$RM_BUILD" diff --cached --quiet && [ "$(git -C "$RM_BUILD" write-tree)" = "$(git -C "$RM_BUILD" rev-parse "$c^{tree}")" ] || {
    RM_TRAIN_JOB='the tests'; RM_TRAIN_LINES='smoke or a Verify modified tracked files of the candidate'; return 1; }
  return 0
}
rm_train_job() { # $1 job, $2 its task: one run, green or red
  local verify= missing= RECORD=$RECORD
  if [ "$1" = smoke ]; then rm_run_smoke; return $?; fi
  verify=$(ID=$2; rm_task_value Verify); verify=$(printf '%s\n' "$verify" | sed 's/^`//;s/`$//')
  [ -n "$verify" ] || { printf 'Missing runnable Verify\n' > "$TXROOT/gate-verify.log"; return 1; }
  # The files of Gate-Files come from the worktree of this task's owner, not of the train's first (UAK-460).
  RECORD=$(ID=$2; task_file)
  rm_run_verify "$verify" || { rm_gate_stop; return 1; }
  rm_gate_stop
  missing=$(rm_verify_missing)
  [ -z "$missing" ] || { printf 'Verify passed while %s was missing on this machine\n' "$missing" >> "$TXROOT/gate-verify.log"; return 1; }
  return 0
}
# The local test of a train (smoke and Verify on the gate's checkout): the whole candidate once; red, the culprit is found
# by halves over the commits the candidate already has (the first half alone, then the half that holds the failure), at
# most ceil(log2 N) more tests. Sets RM_TRAIN_GREEN (how many tasks, from the first, are green together: they land) and
# RM_TRAIN_CULPRIT (the task that turns it red, or empty) with RM_TRAIN_WHY.
rm_train_local() {
  local n= lo=0 hi=0 k= job= lines=
  n=$(rm_count $RM_TRAIN_IDS); k=$n
  RM_TRAIN_CULPRIT= RM_TRAIN_WHY= RM_TRAIN_GREEN=0
  while :; do
    if rm_train_test "$k" "$([ "$hi" -eq 0 ] && printf yes || printf no)"; then
      [ "$hi" -ne 0 ] || { RM_TRAIN_GREEN=$n; return 0; }
      lo=$k
    else
      hi=$k; job=$RM_TRAIN_JOB; lines=$RM_TRAIN_LINES
    fi
    [ $((hi - lo)) -gt 1 ] || break
    k=$(( (lo + hi) / 2 ))
    say "TRAIN: the candidate is red ($job); testing its first $k task(s) alone to find which task breaks it."
  done
  RM_TRAIN_GREEN=$lo; RM_TRAIN_CULPRIT=$(rm_nth "$hi" $RM_TRAIN_IDS)
  RM_TRAIN_WHY="$job failed on the candidate with $( [ "$lo" -eq 0 ] && printf 'nothing before it' || printf '%s before it' "$(rm_nth_list "$lo" $RM_TRAIN_IDS)")${lines:+: $lines}"
  RM_TRAIN_WHY=$(ID=$RM_TRAIN_CULPRIT; rm_env_reason "$RM_TRAIN_WHY" "$lines")
}
rm_nth_list() { local n=$1; shift; printf '%s\n' "$@" | head -n "$n" | tr '\n' ' ' | sed 's/ $//'; }
# The claims side of the train: one transaction each, under the merge lock.
rm_train_mutate() {
  local lock="$TX/queue/merge-lock.md" tr="$TX/queue/train.md" head=$ID m= current_base=
  case "$RM_ACTION" in
    train_finalize)
      rm_authority_check || return 3
      rm_lock_owned || { RM_REASON='Lock lost; candidate cancelled'; return 3; }
      [ "$NOW" -lt "$(field "$lock" Lease-Until)" ] || { RM_REASON='Lock expired; candidate cancelled'; return 3; }
      git -C "$TX" fetch -q origin "refs/heads/$BASE:refs/uak/base" || { RM_REASON='Could not revalidate the base'; return 3; }
      current_base=$(git -C "$TX" rev-parse refs/uak/base)
      [ "$current_base" = "$RM_TRAIN_BASE" ] || { RM_REASON='Base moved; revalidate the candidate'; return 3; }
      for m in $RM_TRAIN_LAND; do
        rm_train_load "$m" || { ID=$head; return 3; }
        [ "$(field "$RECORD" State)" = REVIEW ] && [ -f "$CLAIM" ] || { RM_REASON="$m is no longer in REVIEW; the train starts again"; ID=$head; return 3; }
        resolve_task_tip || { ID=$head; return 3; }
        # A member whose author pushed while the candidate was tested: what was tested is not its tip any more.
        [ "$RM_TIP" = "$RM_REVIEWED_TIP" ] || {
          RM_TRAIN_CHANGED=$m
          RM_REASON="$m changed while the candidate was tested (its tip is now $(printf '%s' "$RM_TIP" | cut -c 1-7), the candidate holds $(printf '%s' "$RM_REVIEWED_TIP" | cut -c 1-7))"
          ID=$head; return 3; }
        approval_check "$RM_TIP" "$(field "$RECORD" PR)" || { RM_TRAIN_CHANGED=$m; RM_REASON="$m lost its approval while the candidate was tested: $RM_REASON"; ID=$head; return 3; }
        # A check of the tip that releases an engine file is read again, as the single merge does.
        [ "$(field "$TXROOT/train/$m.md" CI-Released)" != yes ] || rm_ci_checks "$(field "$RECORD" PR)" "$RM_TIP" || { ID=$head; return 3; }
      done
      ID=$head
      git -C "$TX" fetch -q "$RM_TRAIN_SRC" "+$RM_TRAIN_SRCREF:refs/uak/candidate" || { RM_REASON='Candidate not available'; return 3; }
      [ "$(git -C "$TX" rev-parse refs/uak/candidate)" = "$RM_TRAIN_LAND_COMMIT" ] || {
        RM_TRAIN_FORGED=yes
        RM_REASON="$RM_TRAIN_BRANCH holds $(git -C "$TX" rev-parse --short refs/uak/candidate), not the candidate that was tested ($(printf '%s' "$RM_TRAIN_LAND_COMMIT" | cut -c 1-7)): someone pushed to it"
        return 3; }
      for m in $RM_TRAIN_LAND; do
        rm_train_load "$m"; rm_record_integrated
        rm -f "$CLAIM"; [ -f "$TX/queue/$m.md" ] || printf '%s\n' "ID: $m" "Owner: $AGENT" "Queued: $NOW" > "$TX/queue/$m.md"
        put "$TX/queue/$m.md" State INTEGRATED; put "$TX/queue/$m.md" Commit "$RM_CANDIDATE"; put "$TX/queue/$m.md" Train "$RM_TRAIN_LAND_COMMIT"
      done
      ID=$head; RECORD=$(task_file); CLAIM=$(claim_file)
      rm_train_side_records
      rm -f "$tr"; rm -rf "$TX/queue/train"
      [ "${RM_TRAIN_MORE:-no}" = yes ] || rm -f "$lock";;
    train_return)
      rm_lock_owned || { RM_REASON='Lock lost; nothing was returned'; return 3; }
      rm_train_side_records
      [ "${RM_TRAIN_DROP:-no}" != yes ] || { rm -f "$tr"; rm -rf "$TX/queue/train"; };;
    train_save)
      # The candidate is on its branch and the forge tests it: the train is recorded and the lock let go, so a merge
      # meanwhile reads its runs instead of building another (a task approved now waits for the next candidate).
      rm_lock_owned || { RM_REASON='Lock lost; candidate cancelled'; return 3; }
      [ -z "${RM_TRAIN_PUSHREF:-}" ] || git -C "$TX" fetch -q "$RM_BUILD" "$RM_TRAIN_LAND_COMMIT:refs/uak/probe" || { RM_REASON='Candidate not available'; return 3; }
      rm -rf "$TX/queue/train"; mkdir -p "$TX/queue/train"
      for m in $RM_TRAIN_LAND; do cp "$TXROOT/train/$m.md" "$TX/queue/train/$m.md"; done
      printf '%s\n' 'State: TESTING' "Candidate: $RM_TRAIN_LAND_COMMIT" "Base: $RM_TRAIN_BASE" "Branch: $RM_TRAIN_BRANCH" \
        "Members: $RM_TRAIN_LAND" "Rerun: ${RM_TRAIN_RERUN:-no}" "Failed: ${RM_TRAIN_FAILED:-}" "Smoke: ${RM_TRAIN_SMOKE:-}" \
        "Owner: $AGENT" "Started: ${RM_TRAIN_STARTED:-$NOW}" > "$tr"
      for m in $RM_TRAIN_LAND; do
        [ -f "$TX/queue/$m.md" ] || printf '%s\n' "ID: $m" "Owner: $AGENT" "Queued: $NOW" > "$TX/queue/$m.md"
        put "$TX/queue/$m.md" State TESTING; put "$TX/queue/$m.md" Train "$RM_TRAIN_LAND_COMMIT"
      done
      [ -f "$TX/queue/$head.md" ] && [ "$(field "$TX/queue/$head.md" State)" != TESTING ] && put "$TX/queue/$head.md" State WAITING
      rm -f "$lock";;
    train_human)
      rm_lock_owned || { RM_REASON='Lock lost'; return 3; }
      for m in $RM_TRAIN_LAND; do ID=$m; RECORD=$(task_file); CLAIM=$(claim_file); rm_human_entry; done
      ID=$head; RECORD=$(task_file); CLAIM=$(claim_file)
      rm -f "$tr" "$lock"; rm -rf "$TX/queue/train";;
    train_drop)
      rm_lock_owned || { RM_REASON='Lock lost'; return 3; }
      for m in $(field "$tr" Members); do [ "$(field "$TX/queue/$m.md" State)" != TESTING ] || put "$TX/queue/$m.md" State WAITING; done
      rm -f "$tr"; rm -rf "$TX/queue/train"
      [ -z "${RM_TRAIN_SPLIT:-}" ] || printf '%s\n' 'State: SPLIT' "Split-Members: $RM_TRAIN_SPLIT" "Owner: $AGENT" "Updated: $NOW" > "$tr";;
  esac
  return 0
}
# The task sent back (RM_TRAIN_CULPRIT) and the unstable jobs (RM_TRAIN_UNSTABLE), written in the transaction that lands
# the rest, or in one of their own when nothing lands.
rm_train_side_records() {
  local head=$ID job= u="$TX/meta/unstable.md" cand=
  cand=${RM_TRAIN_CAND:-$RM_TRAIN_LAND_COMMIT}
  if [ -n "${RM_TRAIN_UNSTABLE:-}" ]; then
    mkdir -p "$TX/meta"; [ -f "$u" ] || printf '%s\n' '# Unstable jobs: failed, then passed when run again alone with no change (uak merge, UAK-228)' > "$u"
    printf '%s\n' "$RM_TRAIN_UNSTABLE" | tr '|' '\n' | while IFS= read -r job; do
      [ -n "$job" ] || continue
      job=$(rm_reason_text "$job")
      grep -qF -- "| $cand | $job |" "$u" || printf '%s\n' "- $NOW | $cand | $job | $(one_line "$RM_TRAIN_IDS")" >> "$u"
    done
  fi
  [ -n "${RM_TRAIN_CULPRIT:-}" ] || return 0
  ID=$RM_TRAIN_CULPRIT; RECORD=$(task_file); CLAIM=$(claim_file)
  [ -f "$TX/queue/$ID.md" ] || printf '%s\n' "ID: $ID" "Owner: $AGENT" "Queued: $NOW" > "$TX/queue/$ID.md"
  put "$TX/queue/$ID.md" State RETURNED; put "$TX/queue/$ID.md" Updated "$NOW"; put "$TX/queue/$ID.md" Reason "$(one_line "$RM_TRAIN_WHY")"
  if [ -f "$RECORD" ]; then
    put "$RECORD" Next "Fix: $(one_line "$RM_TRAIN_WHY")"
    [ ! -f "$CLAIM" ] || put "$CLAIM" Next "Fix: $(one_line "$RM_TRAIN_WHY")"
  fi
  msg_append "task:$ID" request "$ID" "Merge of $ID sent back by the gate: $(one_line "$RM_TRAIN_WHY"). Fix it on the branch, push, and hand it in again: uak done $ID"
  ID=$head; RECORD=$(task_file); CLAIM=$(claim_file)
}
# Lands the first $1 tasks of the train: the base becomes the commit after the last of them, the one that was tested.
rm_train_land() {
  local k=$1 m= line= job= n= sep= names=
  RM_TRAIN_LAND=$(rm_nth_list "$k" $RM_TRAIN_IDS); RM_TRAIN_LAND_COMMIT=$(rm_nth "$k" $RM_TRAIN_COMMITS)
  [ -n "${RM_TRAIN_SRC:-}" ] || { RM_TRAIN_SRC=$RM_BUILD; RM_TRAIN_SRCREF=$RM_TRAIN_LAND_COMMIT; }
  clock_now
  rm_coord_update train_finalize || return $?
  for m in $RM_TRAIN_LAND; do
    line=$(field "$TXROOT/train/$m.md" Approved-By)
    say "OK merge $m | INTEGRATED | $(field "$TXROOT/train/$m.md" Commit) | review $line | atomic claims+$BASE"
  done
  # The notes of a single merge, each for its own task only.
  for m in $RM_TRAIN_LAND; do
    line=$(field "$TXROOT/train/$m.md" Regenerated-Conflict)
    [ -z "$line" ] || say "NOTE $m: the gate regenerated $line after a conflict with $BASE, so the forge may still show the pull request as conflicting although the merge is in $BASE."
    line=$(field "$TXROOT/train/$m.md" Rows-Joined)
    [ -z "$line" ] || say "NOTE $m: the gate joined the rows of $line after a conflict with $BASE, so the forge may still show the pull request as conflicting although the merge is in $BASE."
  done
  say "TRAIN: $(rm_count $RM_TRAIN_LAND) task(s) landed in one push ($RM_TRAIN_LAND); $BASE is $RM_TRAIN_LAND_COMMIT, the commit that was tested ($RM_TRAIN_TESTED)."
  # A job's name is the forge's text: each one is shown cleaned (rm_reason_text), as rm_train_side_records wrote it.
  if [ -n "${RM_TRAIN_UNSTABLE:-}" ]; then
    names=$(printf '%s\n' "$RM_TRAIN_UNSTABLE" | tr '|' '\n' | while IFS= read -r job; do printf '%s%s' "$sep" "$(rm_reason_text "$job")"; sep=', '; done)
    say "UNSTABLE: $names failed, then passed run again alone with no change: recorded in claims meta/unstable.md, no task sent back."
  fi
  [ -z "${RM_TRAIN_UNSTABLE:-}" ] || [ ! -f "$TX/meta/unstable.md" ] ||
    say "UNSTABLE: times each job is recorded in meta/unstable.md: $(awk -F' [|] ' '/^- / { print $3 }' "$TX/meta/unstable.md" | sort | uniq -c |
      while read -r n job; do printf '%s %s\n' "$n" "$(rm_reason_text "$job")"; done |
      awk '{ c = $1; sub(/^ *[0-9]+ /, ""); if (!($0 in n)) name[++k] = $0; n[$0] += c }
        END { for (i = 1; i <= k; i++) printf "%s%s %d", (i > 1 ? ", " : ""), name[i], n[name[i]] }')."
  return 0
}
rm_train_repo() {
  printf '%s\n' "$REMOTE_URL" | grep -Eq '^(git@github\.com:|https://github\.com/)[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$' || return 1
  printf '%s\n' "$REMOTE_URL" | sed 's@^git\@github.com:@@;s@^https://github.com/@@;s@\.git$@@'
}
# Merge-Engine: ci. The candidate goes to a branch of its own (uak-train/BASE-SHA) and the forge's runs of that commit are
# its test: green, the base is moved to it; running, the train is recorded and the merge returns (the next `uak merge`
# reads the runs and goes on); red, once the run is complete its failed jobs are run again once with no change (green
# then: unstable, recorded), and red again sends back the task when it is alone, or splits the train: the first half
# alone is the next candidate. A final answer that can never turn green, or no answer for Merge-Train-Wait-Seconds, sends
# its tasks to the human queue and drops it (rm_train_human). A forge that could not be read (a call that failed or ran
# past its bound, an answer that is not whole or holds an unknown word: github.sh, gh_whole) is no answer: the merge
# waits, nobody is blamed, nothing is recorded and the bound's clock is not reset (UAK-228, second and third reviews: a
# listing that failed with HTTP 502, then one cut short with exit 0, was read as "no failed run" and the task sent back).
# Returns 0 when it landed, 3 when it waits or went to the human, 4 when nothing landed and the caller goes on.
rm_train_ci() {
  local repo= n= verdict= started= refused= bound= last= rr= unread= red= lines=
  repo=$(rm_train_repo) || { say "MERGE_WAIT $ID | Merge-Engine ci: the remote is not on github.com, so the runs of the candidate cannot be read; nothing reaches $BASE untested. Nothing was queued for a human."; return 3; }
  RM_TRAIN_CAND=$RM_TRAIN_LAND_COMMIT
  if [ -z "${RM_TRAIN_RESUMED:-}" ]; then
    RM_TRAIN_BRANCH="uak-train/$BASE-$(printf '%s' "$RM_TRAIN_CAND" | cut -c 1-12)"
    RM_TRAIN_PUSHREF="refs/uak/probe:refs/heads/$RM_TRAIN_BRANCH"; RM_TRAIN_RERUN=no RM_TRAIN_FAILED=
    clock_now; RM_TRAIN_STARTED=$NOW
    rm_coord_update train_save || { say "MERGE_WAIT $ID | $RM_REASON. Nothing reached $BASE: run uak merge $ID again."; return 3; }
    RM_HELD=no; RM_TRAIN_PUSHREF=
    say "TRAIN: candidate $RM_TRAIN_CAND ($RM_TRAIN_LAND) pushed to $RM_TRAIN_BRANCH; the forge tests it."
  fi
  rm_ci_commit "$repo" "$RM_TRAIN_CAND"; verdict=$?
  if [ "$verdict" -eq 0 ]; then
    RM_TRAIN_TESTED="its runs on the forge: $RM_CI_COUNT required check(s) green"
    [ "$RM_TRAIN_RERUN" != yes ] || RM_TRAIN_TESTED="its runs on the forge, $(rm_reason_text "$(printf '%s' "$RM_TRAIN_FAILED" | sed 's/|/, /g')") run a second time after failing once: $RM_CI_COUNT required check(s) green"
    return 0
  fi
  # The red checks' names are the forge's text: every message shows them cleaned (rm_reason_text); RM_CI_RED stays raw,
  # as RM_TRAIN_FAILED and every decision below read it. The same for what the forge answered (GH_UNREAD, a refused
  # re-run, a job's failed lines). Why (UAK-328): a check named like one plain kit command between two backticks, or
  # with control bytes, reached the terminal, the queue and the task's record as it came.
  [ -z "$RM_CI_RED" ] || red=$(rm_reason_text "$RM_CI_RED")
  # A final answer: nothing the forge runs later can make this commit green. Dropped at once.
  if [ -z "$RM_CI_RED" ] && [ "$RM_CI_WAIT" != yes ] && rm_train_final; then rm_train_human "$RM_REASON"; return 3; fi
  # No final answer for too long: the forge never started a run, a check never ends, a re-run it keeps refusing, a forge
  # that cannot be read.
  rm_train_bound; bound=$RM_TRAIN_BOUND
  case "${RM_TRAIN_STARTED:-}" in ''|*[!0-9]*) RM_TRAIN_STARTED=$NOW;; esac
  if [ $((NOW - RM_TRAIN_STARTED)) -ge "$bound" ]; then
    last=${RM_REASON#Merge-Engine ci: }
    # Red and complete, its failed jobs never asked to run again: the listing of the runs is what the last merges waited for.
    if [ -n "$RM_CI_RED" ] && [ "$RM_CI_RUNNING" != yes ] && [ "$RM_TRAIN_RERUN" != yes ] && ! gh_failed_runs "$repo" "$RM_TRAIN_CAND" > /dev/null; then
      last="$red is red and the forge could not be read for the failed workflow runs of the candidate ($(rm_reason_text "$GH_UNREAD")); nobody was blamed and no re-run was asked"
    fi
    rm_train_human "the forge gave no final answer for candidate $RM_TRAIN_CAND in $((NOW - RM_TRAIN_STARTED)) s (Merge-Train-Wait-Seconds: $bound); the last: $last"
    return 3
  fi
  if [ "$RM_CI_UNREAD" = yes ]; then
    say "MERGE_WAIT $ID | TRAIN: the forge could not be read for candidate $RM_TRAIN_CAND of $RM_TRAIN_LAND on $RM_TRAIN_BRANCH (${RM_REASON#Merge-Engine ci: }): that is no answer, so nobody was blamed and nothing was recorded. $BASE stays where it is: run uak merge $ID again (without a final answer for $bound s, Merge-Train-Wait-Seconds, the candidate goes to the human queue)."
    return 3
  fi
  if [ -z "$RM_CI_RED" ]; then
    say "MERGE_WAIT $ID | TRAIN: candidate $RM_TRAIN_CAND of $RM_TRAIN_LAND on $RM_TRAIN_BRANCH: $RM_REASON. $BASE stays where it is; a task approved meanwhile waits for the next candidate: run uak merge $ID again when the runs have finished (without a final answer for $bound s, Merge-Train-Wait-Seconds, the candidate goes to the human queue)."
    return 3
  fi
  # The forge runs no failed job again while its run is in progress, and a verdict waits for the whole run.
  if [ "$RM_CI_RUNNING" = yes ]; then
    say "MERGE_WAIT $ID | TRAIN: candidate $RM_TRAIN_CAND is red ($red) while its run is still in progress; $( [ "$RM_TRAIN_RERUN" = yes ] && printf 'its failed jobs already ran again once' || printf 'when the run is complete, its failed jobs are asked to run a second time, with no change')$(printf '. ')Run uak merge $ID again when the runs have finished."
    return 3
  fi
  if [ "$RM_TRAIN_RERUN" != yes ] && [ "$RM_TRAIN_RERUN" != none ]; then
    RM_TRAIN_FAILED=$(printf '%s' "$RM_CI_RED" | sed 's/ ([a-z_]*)//g;s/, /|/g')
    rr=0; gh_rerun_failed "$repo" "$RM_TRAIN_CAND" > "$TXROOT/train-rerun" 2>&1 || rr=$?
    unread=$(sed -n 's/^unread: //p' "$TXROOT/train-rerun" | head -n 1)
    # The listing of the runs could not be read: no answer, not "no failed run". Nothing asked, recorded or blamed.
    if [ "$rr" -ne 0 ] || [ -n "$unread" ]; then
      say "MERGE_WAIT $ID | TRAIN: candidate $RM_TRAIN_CAND is red ($red) and the forge could not be read for its failed workflow runs ($(rm_reason_text "${unread:-no answer}")): nobody was blamed, no re-run was asked and nothing was recorded. Run uak merge $ID again to read them once more (without a final answer for $bound s, Merge-Train-Wait-Seconds, the candidate goes to the human queue)."
      return 3
    fi
    started=$(sed -n 's/^started //p' "$TXROOT/train-rerun" | tr '\n' ' ' | sed 's/ $//')
    refused=$(sed -n 's/^refused //p' "$TXROOT/train-rerun" | awk 'NR > 1 { printf "; " } { printf "%s", $0 }')
    if [ -n "$started" ]; then
      RM_TRAIN_RERUN=yes; RM_TRAIN_STARTED=$NOW
      rm_train_resave || { say "MERGE_WAIT $ID | ${RM_REASON:-the train could not be recorded}. Nothing reached $BASE: run uak merge $ID again."; return 3; }
      say "MERGE_WAIT $ID | TRAIN: candidate $RM_TRAIN_CAND is red ($red); its failed jobs run again once (run $started started), with no change, to tell an unstable job from a real failure. Run uak merge $ID again when they have finished."
      return 3
    fi
    if [ -n "$refused" ]; then
      say "MERGE_WAIT $ID | TRAIN: candidate $RM_TRAIN_CAND is red ($red) and the forge did not run its failed jobs again (refused $(rm_reason_text "$refused")); nothing was blamed or recorded: run uak merge $ID again to ask once more (without a final answer for $bound s, Merge-Train-Wait-Seconds, the candidate goes to the human queue)."
      return 3
    fi
    # The whole listing holds no failed workflow run. That is "the red check is not of a workflow (another app's check):
    # nothing to run again, the red stands" only when the read of the workflow runs of the same commit (rm_ci_commit, a
    # moment before) agrees that none of them failed; disagreeing, or not read, it is no answer (UAK-228, third review).
    if [ "${RM_CI_WF_READ:-no}" != yes ] || [ "${RM_CI_WF_FAILED:-x}" != 0 ]; then
      say "MERGE_WAIT $ID | TRAIN: candidate $RM_TRAIN_CAND is red ($red) and the forge could not be read for its failed workflow runs (the listing holds no failed run, and the read of the workflow runs of the same commit $( [ "${RM_CI_WF_READ:-no}" = yes ] && printf 'counts %s failed: they disagree' "$RM_CI_WF_FAILED" || printf 'is missing')): nobody was blamed, no re-run was asked and nothing was recorded. Run uak merge $ID again to read them once more (without a final answer for $bound s, Merge-Train-Wait-Seconds, the candidate goes to the human queue)."
      return 3
    fi
    RM_TRAIN_RERUN=none
  fi
  n=$(rm_count $RM_TRAIN_LAND)
  if [ "$n" -le 1 ]; then
    RM_TRAIN_CULPRIT=$RM_TRAIN_LAND
    lines=$(gh_failed_lines "$repo" "$RM_TRAIN_CAND" | tr '\n' ' ')
    RM_TRAIN_WHY="$red failed on the forge for candidate $RM_TRAIN_CAND $( [ "$RM_TRAIN_RERUN" = yes ] && printf '(and again when run once more)' || printf '(the forge lists no failed workflow run of it to run again: the red check is not of a workflow, so the red stands)')${lines:+: $(rm_reason_text "$lines")}"
    RM_TRAIN_DROP=yes; RM_TRAIN_DELREFS=":refs/heads/$RM_TRAIN_BRANCH"
    rm_coord_update train_return || return $?
    rm_coord_update train_drop || :
    say "MERGE_RETURNED $RM_TRAIN_CULPRIT | $RM_TRAIN_WHY. Sent back to its owner; $BASE did not move."
    RM_TRAIN_CULPRIT= RM_TRAIN_DROP=; return 4
  fi
  RM_TRAIN_SPLIT=$(rm_nth_list "$(( (n + 1) / 2 ))" $RM_TRAIN_LAND); RM_TRAIN_DELREFS=":refs/heads/$RM_TRAIN_BRANCH"
  rm_coord_update train_drop || return $?
  say "TRAIN: candidate $RM_TRAIN_CAND is red on the forge ($red) $( [ "$RM_TRAIN_RERUN" = yes ] && printf 'and again when run once more' || printf 'and the forge lists no failed workflow run of it to run again (the red check is not of a workflow, so the red stands)'); nothing lands. The first half alone ($RM_TRAIN_SPLIT) is the next candidate, then the rest."
  RM_TRAIN_SPLIT=; return 4
}
# Merge-Train-Wait-Seconds (PROJECT.md on the base): 1 to 999999999 s. Empty: the default, 10800 s. 0, a word or a number
# too large for the shell's arithmetic: the default too, said once a merge. Why (review of UAK-228): 0 dropped every
# candidate at once, and 99999999999999999999 made the bound never expire ("integer expression expected").
rm_train_bound() {
  RM_TRAIN_BOUND=$(rm_base_config Merge-Train-Wait-Seconds '')
  case "$RM_TRAIN_BOUND" in
    '') RM_TRAIN_BOUND=10800; return 0;;
    *[!0-9]*) ;;
    *) [ "${#RM_TRAIN_BOUND}" -gt 9 ] || [ "$RM_TRAIN_BOUND" -eq 0 ] || return 0;;
  esac
  [ -n "${RM_TRAIN_BOUND_SAID:-}" ] || say "TRAIN: Merge-Train-Wait-Seconds: $(one_line "$RM_TRAIN_BOUND" | cut -c 1-40) in PROJECT.md is not a number of seconds from 1 to 999999999; the default, 10800 s, is used."
  RM_TRAIN_BOUND_SAID=yes RM_TRAIN_BOUND=10800
}
# Is the forge's answer final (RM_REASON of rm_ci_commit, not a wait and not a red job)? A required check that no run of
# the commit has while everything else is complete, a failed commit status, no required check green, no checks to require.
# A forge that could not be read is not an answer: it waits, bounded by Merge-Train-Wait-Seconds.
rm_train_final() {
  case "$RM_REASON" in
    'Merge-Engine ci: no check run of the tip matches the required'*|'Merge-Engine ci: a commit status of the tip is'*|\
    'Merge-Engine ci: no required check run succeeded'*|'Merge-Engine ci needs the checks to require'*) return 0;;
  esac
  return 1
}
# A candidate that can never pass, or got no answer in time: its tasks go where a single merge sends the same refusal
# (the human queue, with the reason), its branch and queue/train.md are removed in one push, and the next merge starts
# clean. Why (review of UAK-228): a required check that never existed for the candidate held every later merge in
# MERGE_WAIT for ever, with no bound and no way to a person.
rm_train_human() {
  local m=
  RM_QUEUE_REASON="Merge-Engine ci: the train's candidate $RM_TRAIN_CAND ($RM_TRAIN_LAND) on $RM_TRAIN_BRANCH cannot land: ${1#Merge-Engine ci: }"
  if [ "$RM_HELD" != yes ]; then
    rm_coord_update lock || { say "MERGE_BUSY $ID | another merge holds the lock; nothing was lost. Run uak merge $ID again."; return 3; }
    RM_HELD=yes
  fi
  RM_TRAIN_DELREFS=
  ! git -C "$TX" ls-remote --exit-code --heads origin "$RM_TRAIN_BRANCH" >/dev/null 2>&1 || RM_TRAIN_DELREFS=":refs/heads/$RM_TRAIN_BRANCH"
  rm_coord_update train_human || { say "MERGE_WAIT $ID | ${RM_REASON:-the train could not be recorded}. Nothing reached $BASE: run uak merge $ID again."; return 3; }
  RM_HELD=no
  for m in $RM_TRAIN_LAND; do say "MERGE_HUMAN $m | $RM_QUEUE_REASON"; ( ID=$m; RM_GEN_HINT= RM_ROW_HINT= RM_CONFLICT_WITH=; rm_human_hint ); done
  say "TRAIN: the candidate $RM_TRAIN_CAND is dropped (its branch deleted, queue/train.md removed); $BASE did not move. The next uak merge starts clean."
}
rm_train_resave() {
  RM_TRAIN_PUSHREF=
  rm_coord_update lock || return $?
  RM_HELD=yes; rm_coord_update train_save || return $?; RM_HELD=no
}
# A train the forge is testing (queue/train.md, State TESTING): read back so that this merge goes on with it, or starts
# again (and says why) when the base moved, a task of it changed or lost its approval.
rm_train_resume() {
  local tr="$TX/queue/train.md" m= why=
  [ "$(field "$tr" State)" = TESTING ] || return 1
  RM_TRAIN_LAND=$(field "$tr" Members); RM_TRAIN_LAND_COMMIT=$(field "$tr" Candidate); RM_TRAIN_BASE=$(field "$tr" Base)
  RM_TRAIN_BRANCH=$(field "$tr" Branch); RM_TRAIN_RERUN=$(field "$tr" Rerun); RM_TRAIN_FAILED=$(field "$tr" Failed)
  RM_TRAIN_SMOKE=$(field "$tr" Smoke); RM_TRAIN_IDS=$RM_TRAIN_LAND; RM_TRAIN_STARTED=$(field "$tr" Started)
  rm -rf "$TXROOT/train"; mkdir -p "$TXROOT/train"
  git -C "$TX" fetch -q origin "refs/heads/$BASE:refs/uak/base" || why='the base could not be read'
  [ -n "$why" ] || [ "$(git -C "$TX" rev-parse refs/uak/base)" = "$RM_TRAIN_BASE" ] || why="$BASE moved since the candidate was built"
  for m in $RM_TRAIN_LAND; do
    [ -z "$why" ] || break
    cp "$TX/queue/train/$m.md" "$TXROOT/train/$m.md" 2>/dev/null || { why="the values of $m are missing"; break; }
    ( rm_train_load "$m" && [ "$(field "$RECORD" State)" = REVIEW ] && resolve_task_tip >/dev/null 2>&1 &&
      [ "$RM_TIP" = "$RM_REVIEWED_TIP" ] && approval_check "$RM_TIP" "$(field "$RECORD" PR)" >/dev/null 2>&1 ) ||
      why="$m changed, left REVIEW or lost its approval"
  done
  if [ -n "$why" ]; then
    RM_TRAIN_DELREFS=":refs/heads/$RM_TRAIN_BRANCH"; rm_coord_update train_drop || :
    say "TRAIN: starts again: $why; the candidate $RM_TRAIN_LAND_COMMIT on $RM_TRAIN_BRANCH is dropped, nothing of it reached $BASE."
    return 1
  fi
  # The policy and the checks to require, from the base the train is built on (no candidate was built in this process).
  local keep=$RM_BUILD; RM_BUILD=$TX; RM_BASE_TIP=$RM_TRAIN_BASE; rm_merge_engine; RM_BUILD=$keep
  RM_TRAIN_SRC=origin; RM_TRAIN_SRCREF="refs/heads/$RM_TRAIN_BRANCH"; RM_TRAIN_RESUMED=yes
  say "TRAIN: goes on with candidate $RM_TRAIN_LAND_COMMIT ($RM_TRAIN_LAND) on $RM_TRAIN_BRANCH: reading its runs."
  return 0
}
# The train, with the merge lock held. Returns what merge_run_gate returns.
rm_train_run() {
  local members= round=0 rc=0 head=$ID n= landed= job= sep= names=
  RM_TRAIN_UNSTABLE= RM_TRAIN_CULPRIT= RM_TRAIN_SRC= RM_TRAIN_SRCREF= RM_TRAIN_RESUMED= RM_TRAIN_DELREFS= RM_TRAIN_MORE=no
  if [ -n "${RM_TAKEN_BACK:-}" ]; then say "TRAIN: starts again: an earlier merge by $AGENT of $ID was stopped before it finished; nothing of it reached $BASE."; fi
  if [ -f "$TX/queue/train.md" ] && rm_train_resume; then
    RM_TRAIN_DELREFS=":refs/heads/$RM_TRAIN_BRANCH"
    rm_train_ci; rc=$?
    case "$rc" in
      0) RM_TRAIN_UNSTABLE=$( [ "$RM_TRAIN_RERUN" = yes ] && printf '%s' "$RM_TRAIN_FAILED")
         rm_coord_update lock || { say "MERGE_BUSY $ID | another merge holds the lock; nothing was lost. Run uak merge $ID again."; return 3; }
         RM_HELD=yes; RM_TRAIN_COMMITS=$RM_TRAIN_LAND_COMMIT; RM_TRAIN_IDS=$RM_TRAIN_LAND
         RM_TRAIN_COMMITS=$(for m in $RM_TRAIN_LAND; do field "$TXROOT/train/$m.md" Commit; done | tr '\n' ' ')
         RM_TRAIN_CHANGED=; RM_TRAIN_FORGED=
         if ! rm_train_land "$(rm_count $RM_TRAIN_LAND)"; then
           RM_QUEUE_REASON=${RM_REASON:-'Atomic publish failed'}
           # A member that changed, or a branch that no longer holds the commit that was tested: this candidate can never
           # land, so it is dropped (its branch deleted) and the next merge starts clean.
           if [ -n "$RM_TRAIN_CHANGED" ] || [ -n "$RM_TRAIN_FORGED" ]; then
             RM_TRAIN_DELREFS=":refs/heads/$RM_TRAIN_BRANCH"; rm_coord_update train_drop || :
             say "TRAIN: starts again: $RM_QUEUE_REASON; the candidate $RM_TRAIN_LAND_COMMIT on $RM_TRAIN_BRANCH is dropped, nothing of it reached $BASE. Run uak merge $ID again."
           else say "MERGE_WAIT $ID | $RM_QUEUE_REASON. Nothing was lost: run uak merge $ID again."; fi
           rm_coord_update unlock || :; RM_HELD=no; return 3
         fi
         RM_HELD=no
         [ "$(field "$(task_file)" State)" = INTEGRATED ] && return 0
         say "MERGE_WAIT $ID | the candidate that landed did not hold $ID; it joins the next one: run uak merge $ID again."
         return 3;;
      3) if [ "$RM_HELD" = yes ]; then rm_coord_update unlock || :; RM_HELD=no; fi; return 3;;
    esac
    # Nothing landed: go on with a new candidate under the lock, unless this merge's own task was just sent back.
    [ "$(field "$TX/queue/$ID.md" State)" != RETURNED ] || { rm_coord_update unlock || :; RM_HELD=no; RM_FINISHED=yes; return 3; }
    rm_coord_update lock || { say "MERGE_BUSY $ID | another merge holds the lock; nothing was lost. Run uak merge $ID again."; return 3; }
    RM_HELD=yes; RM_TRAIN_FIRST=
  fi
  members=${RM_TRAIN_FIRST:-$(rm_train_pick)}
  while [ -n "$members" ] && [ "$round" -lt 8 ]; do
    round=$((round + 1)); RM_TRAIN_UNSTABLE= RM_TRAIN_CULPRIT= RM_TRAIN_SRC= RM_TRAIN_SRCREF= RM_TRAIN_RESUMED= RM_TRAIN_DELREFS=
    # shellcheck disable=SC2086
    rm_train_build $members || { RM_QUEUE_REASON=${RM_REASON:-'Candidate validation failed'}; break; }
    [ -n "$RM_TRAIN_IDS" ] || break
    n=$(rm_count $RM_TRAIN_IDS); RM_TRAIN_CAND=$(rm_nth "$n" $RM_TRAIN_COMMITS)
    say "TRAIN: one candidate of $n task(s) on $BASE $(printf '%s' "$RM_TRAIN_BASE" | cut -c 1-12): $RM_TRAIN_IDS."
    rm_train_local
    if [ -n "$RM_TRAIN_UNSTABLE" ] && [ "$RM_TRAIN_GREEN" -eq "$n" ]; then
      # Shown in the TRAIN: line: each name cleaned; RM_TRAIN_UNSTABLE stays raw.
      names=$(printf '%s\n' "$RM_TRAIN_UNSTABLE" | tr '|' '\n' | while IFS= read -r job; do printf '%s%s' "$sep" "$(rm_reason_text "$job")"; sep=', '; done)
      RM_TRAIN_TESTED="smoke and the Verify of each task on that commit; $names failed once and passed when run a second time alone, with no change"
    else RM_TRAIN_TESTED="smoke and the Verify of each task, once, on that commit"; fi
    members=
    if [ -n "$RM_TRAIN_CULPRIT" ]; then
      say "MERGE_RETURNED $RM_TRAIN_CULPRIT | $RM_TRAIN_WHY. Sent back to its owner; the others go on."
      # The tasks after the culprit were never tested without it: the next round builds them again.
      members=$(printf '%s\n' $RM_TRAIN_IDS | awk -v c="$RM_TRAIN_CULPRIT" 'f { print } $0 == c { f = 1 }' | tr '\n' ' ')
    fi
    if [ "$RM_TRAIN_GREEN" -gt 0 ] && [ "$RM_ENGINE" = ci ]; then
      RM_TRAIN_LAND=$(rm_nth_list "$RM_TRAIN_GREEN" $RM_TRAIN_IDS); RM_TRAIN_LAND_COMMIT=$(rm_nth "$RM_TRAIN_GREEN" $RM_TRAIN_COMMITS)
      if [ -n "$RM_TRAIN_CULPRIT" ] || [ -n "$RM_TRAIN_UNSTABLE" ]; then rm_coord_update train_return || :; RM_TRAIN_CULPRIT=; fi
      rm_train_ci; rc=$?
      case "$rc" in
        0) rm_coord_update lock || { say "MERGE_BUSY $ID | another merge holds the lock; nothing was lost. Run uak merge $ID again."; return 3; }
           RM_HELD=yes; RM_TRAIN_DELREFS=":refs/heads/$RM_TRAIN_BRANCH"; RM_TRAIN_UNSTABLE=
           rm_train_land "$RM_TRAIN_GREEN" || { rc=$?; break; }
           RM_HELD=no; landed=yes; break;;
        3) if [ "$RM_HELD" = yes ]; then rm_coord_update unlock || :; RM_HELD=no; fi; return 3;;
        *) [ "$(field "$TX/queue/$ID.md" State)" != RETURNED ] || break
           rm_coord_update lock || return 3; RM_HELD=yes; members=$(rm_train_pick); continue;;
      esac
    fi
    if [ "$RM_TRAIN_GREEN" -gt 0 ]; then
      [ -z "$members" ] || RM_TRAIN_MORE=yes
      RM_TRAIN_CHANGED=
      if ! rm_train_land "$RM_TRAIN_GREEN"; then
        rc=3; RM_TRAIN_MORE=no
        [ -n "$RM_TRAIN_CHANGED" ] || break
        # Nothing landed; the candidate is built again without what changed (it waits for a review of its new tip).
        say "TRAIN: nothing landed: $RM_REASON. A new candidate is built without it."
        RM_REASON=; members=$(rm_train_pick); continue
      fi
      landed=yes; RM_TRAIN_CULPRIT=
      [ "$RM_TRAIN_MORE" = yes ] || RM_HELD=no
      RM_TRAIN_MORE=no
    elif [ -n "$RM_TRAIN_CULPRIT" ]; then
      rm_coord_update train_return || :
    fi
    # Who goes on: the tasks after the culprit, still approved and allowed (rm_train_pick decides again).
    # shellcheck disable=SC2086
    [ -z "$members" ] || members=$(rm_train_pick_only $members)
  done
  ID=$head
  if [ "$RM_HELD" = yes ]; then rm_coord_update unlock || :; RM_HELD=no; fi
  RM_FINISHED=yes
  [ "$(field "$(task_file)" State)" != INTEGRATED ] || return 0
  [ "$rc" -eq 0 ] || [ -z "${RM_REASON:-}" ] || say "MERGE_WAIT $ID | ${RM_REASON}. Nothing was lost: run uak merge $ID again."
  return 3
}
# One task under Merge-Engine: ci: the merge built and checked as today, then the forge tests that exact commit on its own
# branch before the base moves to it (the protected check of the forge is met by the candidate's own runs).
rm_train_single_ci() {
  local rc=
  RM_TRAIN_UNSTABLE= RM_TRAIN_CULPRIT= RM_TRAIN_SRC= RM_TRAIN_SRCREF= RM_TRAIN_RESUMED= RM_TRAIN_DELREFS= RM_TRAIN_MORE=no
  RM_TRAIN_IDS=$ID RM_TRAIN_COMMITS=$RM_CANDIDATE RM_TRAIN_BASE=$RM_BASE_TIP RM_TRAIN_GREEN=1 RM_TRAIN_SMOKE=${RM_SMOKE_NOTE:-full}
  RM_TRAIN_LAND=$ID RM_TRAIN_LAND_COMMIT=$RM_CANDIDATE
  rm -rf "$TXROOT/train"; rm_train_save_vals
  rm_train_ci; rc=$?
  case "$rc" in
    0) rm_coord_update lock || { say "MERGE_BUSY $ID | another merge holds the lock; nothing was lost. Run uak merge $ID again."; return 3; }
       RM_HELD=yes; RM_TRAIN_DELREFS=":refs/heads/$RM_TRAIN_BRANCH"
       rm_train_land 1 || { say "MERGE_WAIT $ID | ${RM_REASON:-Atomic publish failed}. Nothing was lost: run uak merge $ID again."; rm_coord_update unlock || :; RM_HELD=no; return 3; }
       RM_HELD=no; RM_FINISHED=yes; return 0;;
  esac
  if [ "$RM_HELD" = yes ]; then rm_coord_update unlock || :; RM_HELD=no; fi
  RM_FINISHED=yes; return 3
}
# Of the IDs given (the tasks after a culprit, in their order), those that may still join a candidate.
rm_train_pick_only() {
  local t= who= out=
  for t in "$@"; do
    who=$AGENT; [ "$(field "$TX/queue/$t.md" State)" != WAITING ] || who=$(field "$TX/queue/$t.md" Owner)
    rm_train_ok "$t" "${who:-$AGENT}" && out="$out $t"
  done
  printf '%s' "${out# }"
}
# merge is not a claims transaction (it pushes the queue and the base itself): the read cache is forgotten before and after.
merge_run() { [ "${MERGE_WAIT_FLAG:-no}" != yes ] || { merge_wait_run; return "$?"; }; local rc=0; rc_drop; merge_run_gate || rc=$?; rc_drop; return "$rc"; }
# `uak merge ID --wait` (UAK-274). With Merge-Engine: ci the first merge pushes the candidate and answers MERGE_WAIT while
# the forge runs it (about 40 min, hours with a long queue), and a person or an agent had to run merge again by hand
# (2026-12-01 to 03). This runs today's merge and, while its answer is a wait on the forge (MERGE_WAIT ID | TRAIN: … or
# MERGE_WAIT ID | Merge-Engine ci: waiting …), sleeps and runs it again; any other answer is printed with its exit code.
# Each round is a new `uak merge ID` process in the foreground, so every check and record is the gate's own: between
# rounds no lock, lease or temp folder is held, nor any process but a sleep with no stdio. A signal reaches a round as
# it reaches a merge today (Ctrl-C: the whole group; a TERM to this process alone lets the round end, then exits).
# Bounded by Merge-Train-Wait-Seconds (the base's PROJECT.md, read by rm_train_bound) plus one round, and by that many
# seconds over the interval plus two rounds, whatever the forge says. The interval: 60 s (UAK_MERGE_WAIT_EVERY, for
# tests). The clock: date +%s, as the lock wait of merge_run_gate.
merge_wait_run() {
  local every=${UAK_MERGE_WAIT_EVERY:-60} engine= bound= max= round=0 rc= start= now= said= last= ans= stop= sp= on= open=
  case "$every" in ''|0*|*[!0-9]*|???????*) die "UAK_MERGE_WAIT_EVERY takes whole seconds from 1 to 999999.";; esac
  # The policy of the base, as the gate reads it: Merge-Engine and Merge-Train-Wait-Seconds of its PROJECT.md. Not read:
  # the defaults (the rounds read it themselves and say why they cannot).
  RM_TRAIN_BOUND_SAID=yes; : > "$TXROOT/coord-source"
  if git init -q "$TXROOT/wait" >/dev/null 2>&1 && git -C "$TXROOT/wait" fetch -q --depth 1 "$REMOTE_URL" "refs/heads/$BASE" >/dev/null 2>&1 &&
     git -C "$TXROOT/wait" show FETCH_HEAD:.uak/PROJECT.md > "$TXROOT/coord-source" 2>/dev/null; then
    engine=$(rm_base_config Merge-Engine human)
  fi
  rm_train_bound; bound=$RM_TRAIN_BOUND; max=$((bound / every + 2))
  case "$TXROOT" in "$TMP_BASE"/hack.??????) rm -rf "$TXROOT";; esac; TXROOT=
  start=$(date +%s); said=$start
  while :; do
    round=$((round + 1))
    TXROOT=$(mktemp -d "$TMP_BASE/hack.XXXXXX") || gitfail "Cannot create temp dir."
    rc=0; bash "$UAK_BIN/uak" merge "$ID" > "$TXROOT/out" 2> "$TXROOT/err" < /dev/null || rc=$?
    now=$(date +%s)
    ans=$(grep -E "^(OK merge|MERGE_[A-Z]+) $ID [|]" "$TXROOT/out" | tail -n 1)
    stop=answer
    # The lock can clear between rounds, under the same time and round limits as a pending CI run.
    case "$rc:$ans" in
      "3:MERGE_BUSY $ID | "*|"3:MERGE_WAIT $ID | TRAIN: "*|"3:MERGE_WAIT $ID | Merge-Engine ci: waiting"*) stop=;;
    esac
    on='the forge' open='no final answer from the forge'
    case "$ans" in "MERGE_BUSY $ID | "*) on='the merge lock' open='the merge lock still taken at the last one';; esac
    [ -n "$stop" ] || { [ $((now - start)) -lt "$bound" ] && [ "$round" -lt "$max" ]; } || stop=bound
    # The first answer, an answer that changed and the last one are printed whole; a wait that did not change, not.
    if [ -n "$stop" ] || [ "$round" -eq 1 ] || [ "$ans" != "$last" ]; then
      cat "$TXROOT/out"; cat "$TXROOT/err" >&2; said=$now
    elif [ $((now - said)) -ge 300 ]; then
      say "MERGE_WAIT $ID | still waiting for $on: $(((now - start) / 60)) of $(((bound + 59) / 60)) min"; said=$now
    fi
    last=$ans
    case "$TXROOT" in "$TMP_BASE"/hack.??????) rm -rf "$TXROOT";; esac; TXROOT=
    case "$stop" in
      answer) [ "$engine" != human ] || [ "$round" -ne 1 ] || say "NOTE $ID: Merge-Engine is human on $BASE, so --wait has nothing to wait for: this was one merge, as without --wait."
              return "$rc";;
      bound) say "MERGE_WAIT $ID | --wait stopped after $round round(s) in $((now - start)) s with $open (bound: Merge-Train-Wait-Seconds, $bound s, plus one round; at most $max rounds). Run uak merge $ID again, with or without --wait."
             return 3;;
    esac
    sleep "$every" < /dev/null > /dev/null 2>&1 &
    sp=$!
    trap 'kill "$sp" 2>/dev/null; exit 130' INT TERM
    wait "$sp" 2>/dev/null
    trap 'exit 130' INT TERM
  done
}
merge_run_gate() {
  local waited=0 rc= wait_started=
  # No approval on the current SHA yet is a "wait", not a human-queue entry.
  # Why (Reap buildathon): HACK-008 and HACK-010 ran merge before any review; both landed in the human queue
  # ("Missing verifiable approval") and a human had to read them.
  ATTEMPT=precheck; fresh_state; RECORD=$(task_file)
  [ "$(field "$RECORD" State)" != INTEGRATED ] || { rm_already_integrated; return 0; }
  # A branch that is not pushed is the owner's to fix, not a human's. Why (audit, Oct 2026): "Local and remote HEAD
  # differ; push the branch" became a human-queue entry with a message to the human.
  local tip_ok=no
  if [ -f "$RECORD" ] && [ "$(field "$RECORD" State)" = REVIEW ]; then
    if resolve_task_tip; then tip_ok=yes
    else case "$RM_REASON" in 'Local and remote HEAD differ'*) say "MERGE_WAIT $ID | $RM_REASON. Nothing was queued."; return 3;; esac; fi
  fi
  if [ "$tip_ok" = yes ] && ! approval_check "$RM_TIP" "$(field "$RECORD" PR)"; then
    # The gh reason carries a hint after the sentence: match its start. Why (audit): since v5.2.1 the exact text
    # never matched, and every early merge in gh mode went to the human queue.
    case "$RM_REASON" in 'Missing verifiable approval on claims'|'Approval missing, rejected, self-made or stale for the current SHA'|'GitHub shows no current independent approval on this SHA'*)
      local rv="$TX/reviews/$ID.md" last=
      [ ! -f "$rv" ] || last=" Last review: $(field "$rv" Verdict) by $(field "$rv" Reviewer) on ${RM_TIP:+$(field "$rv" SHA | cut -c 1-7)}."
      say "MERGE_WAIT $ID | $RM_REASON (current SHA $(printf '%s' "$RM_TIP" | cut -c 1-7)).$last Wait for an approve message on this SHA (or fix a reject and push); nothing was queued."
      return 3;;
    esac
  fi
  RM_TOKEN="$(basename "$TXROOT")-$AGENT-$ID"; RM_HELD=no; RM_FINISHED=no
  rm_coord_update enqueue_lock; rc=$?
  [ "$rc" -ne 5 ] || { rm_already_integrated; return 0; }
  # A push whose answer was lost may have landed with the lock in it: given back (nothing is written when it did not).
  [ "$RM_ACTION:$rc" != enqueue_lock:3 ] || case "$RM_REASON" in 'Queue/base push '*) (rm_coord_update unlock) >/dev/null 2>&1 || :;; esac
  [ "$rc" -eq 0 ] || { say "MERGE_HUMAN $ID | $RM_REASON"; return 3; }
  RM_LOCK_LEASE=$(rm_config Merge-Lease-Seconds 1800); RM_WAIT=$(rm_config Merge-Wait-Seconds 180)
  case "$RM_LOCK_LEASE:$RM_WAIT" in *[!0-9:]*|0:*|*:0) die 'Merge lease/wait must be positive seconds.';; esac
  wait_started=$(date +%s)
  while :; do
    clock_now
    # The queue was free: the lock came with the entry (UAK-445).
    if [ "$RM_ACTION" = enqueue_lock ]; then rc=0; else rm_coord_update lock; rc=$?; fi
    if [ "$rc" -eq 0 ]; then RM_HELD=yes; break; fi
    [ "$rc" -ne 5 ] || { rm_already_integrated; return 0; }
    waited=$(($(date +%s) - wait_started))
    # A busy queue is a wait, not a human problem (MLB: "Queue busy" landed in the human queue).
    if [ "$rc" -eq 4 ] && [ "$waited" -ge "$RM_WAIT" ]; then
      say "MERGE_BUSY $ID | $(field "$TX/queue/merge-lock.md" Task) is merging; nothing was lost. Run uak merge $ID again in a few minutes."
      return 3
    fi
    [ "$rc" -eq 4 ] || {
      RM_QUEUE_REASON=${RM_REASON:-'Queue wait exhausted'}; rm_coord_update human || true
      say "MERGE_HUMAN $ID | $RM_QUEUE_REASON"; rm_human_hint; return 3;
    }
    sleep 1
  done
  trap 'rm_exit_cleanup $?' EXIT
  trap 'exit 130' INT; trap 'exit 143' TERM
  # Lease renewal in the background while the candidate is built and verified. Why (audit and Hacktoberfest): a gate
  # longer than Merge-Lease-Seconds always ended "Lock expired" in the human queue, and another merger could take
  # the lock and run its gate at the same time.
  # Its own temp dir: coord_init rewrites the backlog and config files there, which the gate is reading. No stdio of
  # ours (an orphaned sleep holding the caller's pipe made a harness wait 240 s on macOS), and sleeps of 5 s, so a
  # TERM ends it at once (the trap kills the sleep it waits on) and nothing outlives the merge for long.
  # The parent pid is captured before the subshell ($$ is the merge, $BASHPID is not portable to Bash 3.2); each round
  # asks `kill -0` whether the merge still lives, so a SIGKILL (no EXIT trap) leaves no renewer behind (audit #6).
  rm_parent=$$
  ( RM_ATTEMPT_PREFIX=renew; TXROOT=$(mktemp -d "$TMP_BASE/hack.XXXXXX") || exit 0; trap 'rm -rf "$TXROOT"' EXIT
    COORD_INITIALIZED_TX=; COORD_BASE_FROM=; rm_sleep_pid=; rm_slept=0
    trap '[ -z "$rm_sleep_pid" ] || kill "$rm_sleep_pid" 2>/dev/null; exit 0' TERM INT
    rm_every=$(( RM_LOCK_LEASE / 3 > 5 ? RM_LOCK_LEASE / 3 : 5 ))
    while :; do
      sleep 5 & rm_sleep_pid=$!; wait "$rm_sleep_pid"; rm_sleep_pid=
      kill -0 "$rm_parent" 2>/dev/null || exit 0
      rm_slept=$((rm_slept + 5)); [ "$rm_slept" -ge "$rm_every" ] || continue; rm_slept=0
      NOW=${UAK_NOW:-$(date +%s)}; RM_ACTION=renew
      rm_coord_update renew || break
    done ) </dev/null >/dev/null 2>&1 &
  RM_RENEWER=$!
  # The merge train (UAK-228): a candidate the forge is testing is read back first; other approved tasks waiting go in one
  # candidate with this one. Alone (or Merge-Train-Max: 1), the merge below is the single merge of before.
  RM_TRAIN_FIRST=
  if [ -f "$TX/queue/train.md" ] || { RM_TRAIN_FIRST=$(rm_train_pick); [ "$(rm_count $RM_TRAIN_FIRST)" -gt 1 ]; }; then
    rm_train_run; rc=$?
    kill "$RM_RENEWER" 2>/dev/null; wait "$RM_RENEWER" 2>/dev/null
    rm_train_say_left
    return "$rc"
  fi
  rm_train_say_left
  if ! rm_prepare_candidate; then
    kill "$RM_RENEWER" 2>/dev/null; wait "$RM_RENEWER" 2>/dev/null
    # A check of the tip still running (Merge-Engine: ci) is a wait, not a human's problem: nothing is queued.
    case "$RM_REASON" in 'Merge-Engine ci: waiting'*)
      if rm_coord_update unlock; then RM_HELD=no; fi
      say "MERGE_WAIT $ID | $RM_REASON. Nothing was queued: run uak merge $ID again when it has finished."
      return 3;;
    esac
    RM_QUEUE_REASON=${RM_REASON:-'Candidate validation failed'}
    if rm_coord_update human; then RM_HELD=no; fi
    [ "$(field "$(task_file)" State)" != INTEGRATED ] || { rm_already_integrated; return 0; }
    say "MERGE_HUMAN $ID | $RM_QUEUE_REASON"; rm_human_hint; return 3
  fi
  kill "$RM_RENEWER" 2>/dev/null; wait "$RM_RENEWER" 2>/dev/null
  rm_reads_check
  # Merge-Engine: ci: the base moves only to a commit whose own runs on the forge are green (UAK-228).
  if [ "$RM_ENGINE" = ci ]; then rm_train_single_ci; return $?; fi
  clock_now
  rm_coord_update finalize; rc=$?
  if [ "$rc" -ne 0 ]; then
    # The base moved or the owner pushed while the gate ran: run it again, it is nobody's fault. Why (Hacktoberfest):
    # an owner's push during a merge sent the task to the human queue.
    case "$RM_REASON" in 'Merge-Engine ci: waiting'*)
      if rm_coord_update unlock; then RM_HELD=no; fi
      say "MERGE_WAIT $ID | $RM_REASON. Nothing was queued: run uak merge $ID again when it has finished."
      return 3;;
    esac
    case "$RM_REASON" in 'Base moved; revalidate the candidate'|'Task SHA changed during validation')
      if rm_coord_update unlock; then RM_HELD=no; fi
      say "MERGE_WAIT $ID | $RM_REASON. Nothing was lost: run uak merge $ID again (the gate re-checks the new commits)."
      return 3;;
    esac
    RM_QUEUE_REASON=${RM_REASON:-'Atomic publish failed'}
    if rm_coord_update human; then RM_HELD=no; fi
    [ "$rc" -ne 5 ] || { rm_already_integrated; return 0; }
    say "MERGE_HUMAN $ID | $RM_QUEUE_REASON"; rm_human_hint; return 3
  fi
  RM_FINISHED=yes; RM_HELD=no
  say "OK merge $ID | INTEGRATED | $RM_CANDIDATE | review $APPROVED_BY | atomic claims+$BASE"
  [ -z "${RM_REGEN_CONFLICT:-}" ] || say "NOTE $ID: the gate regenerated $RM_REGEN_CONFLICT after a conflict with $BASE, so the forge may still show the pull request as conflicting although the merge is in $BASE."
  [ -z "${RM_ROWS_JOINED:-}" ] || say "NOTE $ID: the gate joined the rows of $RM_ROWS_JOINED after a conflict with $BASE, so the forge may still show the pull request as conflicting although the merge is in $BASE."
}
# land ID --reason TEXT (UAK-276): the human's merge in one command. Why (2026-12-01 to 03): after MERGE_HUMAN the person
# checked that the pull request was mergeable and green, merged it on the forge, updated the main checkout and ran
# `UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --reason TEXT` from memory, ten times in three days.
# land_ready REPO N: reads pull request N (GH_Q_PR, bounded and whole: gh_whole; mergeable null is read again twice, 2 s
# apart, while the forge computes it). 2: merged (LAND_MERGE, its merge commit). 0: open and ready to merge at LAND_HEAD:
# the base and branch are the task's, the gate's approval_check passes for that head, the forge says it merges with no
# conflict, and rm_ci_commit finds every required check of that head green. 1: not (LAND_CODE land-not-ready, or
# forge-unread for a read that failed or was not whole: never a guess; LAND_WHY says what failed and what to do).
land_ready() {
  local repo=$1 n=$2 f="$TXROOT/land-pr" try=0 bad= v=
  LAND_CODE=land-not-ready LAND_WHY= LAND_MERGE=
  while :; do
    try=$((try + 1))
    if ! gh_whole "$f" api "repos/$repo/pulls/$n" --jq "$GH_Q_PR"; then
      LAND_CODE=forge-unread LAND_WHY="GitHub could not be read for pull request #$n ($GH_UNREAD)"; return 1
    fi
    IFS='|' read -r LAND_HEAD LAND_PR_BASE LAND_PR_REF LAND_PR_STATE LAND_PR_MERGED LAND_PR_MERGEABLE LAND_PR_MSTATE LAND_MC LAND_PR_N LAND_TITLE < "$f.rows"
    bad=
    [ "$(wc -l < "$f.rows" | tr -d ' ')" = 1 ] || bad="$(wc -l < "$f.rows" | tr -d ' ') rows for one pull request"
    for v in "$LAND_HEAD" "${LAND_MC:-0000000000000000000000000000000000000000}"; do
      [ -n "$bad" ] || { [ "${#v}" -eq 40 ] && case "$v" in *[!0-9a-f]*) false;; esac; } || bad="a commit that is not a SHA: $v"
    done
    [ -n "$bad" ] || case "$LAND_PR_STATE:$LAND_PR_MERGED" in open:false|closed:false|closed:true) ;; *) bad="an unknown state: $LAND_PR_STATE, merged $LAND_PR_MERGED";; esac
    [ -n "$bad" ] || case "$LAND_PR_MERGEABLE" in true|false|null) ;; *) bad="an unknown mergeable: $LAND_PR_MERGEABLE";; esac
    [ -n "$bad" ] || case "$LAND_PR_MSTATE" in clean|dirty|unstable|blocked|behind|unknown|has_hooks|draft) ;; *) bad="an unknown mergeable_state: $LAND_PR_MSTATE";; esac
    [ -n "$bad" ] || [ "$LAND_PR_N" = "$n" ] || bad="pull request number $LAND_PR_N, not $n"
    [ -n "$bad" ] || { [ -n "$LAND_PR_BASE" ] && [ -n "$LAND_PR_REF" ]; } || bad='no base or head branch'
    [ -z "$bad" ] || { LAND_CODE=forge-unread LAND_WHY="GitHub could not be read for pull request #$n ($(one_line "$bad" | cut -c 1-160))"; return 1; }
    if [ "$LAND_PR_MERGED" = true ]; then
      [ -n "$LAND_MC" ] || { LAND_CODE=forge-unread LAND_WHY="GitHub could not be read for pull request #$n (merged, with no merge commit)"; return 1; }
      LAND_MERGE=$LAND_MC; return 2
    fi
    [ "$LAND_PR_STATE" = open ] || { LAND_WHY="pull request #$n was closed without a merge: reopen it on the forge, or hand in another (bash .uak/bin/uak done $ID --pr URL)"; return 1; }
    [ "$LAND_PR_MERGEABLE" = null ] && [ "$try" -lt 3 ] || break
    sleep 2
  done
  [ "$LAND_PR_REF" = "$(field "$RECORD" Branch)" ] && [ "$LAND_PR_BASE" = "$BASE" ] || {
    LAND_WHY="pull request #$n merges $LAND_PR_REF into $LAND_PR_BASE, not $ID's branch $(field "$RECORD" Branch) into $BASE"; return 1; }
  # approval_check reads the forge itself in Review-Mode gh (the pull request, then its reviews) with a bare `gh`: while it
  # runs, `gh` is this function, which sends each call through gh_read (UAK_FORGE_READ_SECONDS); gh_read's own background
  # call, marked by LAND_GH_BOUND, execs the real gh, so a call stopped at the bound is the gh process itself.
  gh() {
    [ -z "${LAND_GH_BOUND:-}" ] || exec gh "$@"
    local LAND_GH_BOUND=1 rc=0
    gh_read "$TXROOT/land-gh" "$@" || rc=$?
    cat "$TXROOT/land-gh"; [ "$rc" = 0 ] || { cat "$TXROOT/land-gh.err" >&2; cat "$TXROOT/land-gh.err" >> "$TXROOT/land-gh.why"; }
    return "$rc"
  }
  rm -f "$TXROOT/land-gh.why"
  v=0; approval_check "$LAND_HEAD" "$PR_URL" || v=$?
  unset -f gh
  if [ "$v" != 0 ]; then
    case "$RM_REASON" in 'GitHub API could not verify'*) LAND_CODE=forge-unread LAND_WHY="GitHub could not be read for the approval of head ${LAND_HEAD:0:7} ($RM_REASON$([ ! -s "$TXROOT/land-gh.why" ] || printf ': %s' "$(one_line "$(head -n 1 "$TXROOT/land-gh.why")" | cut -c 1-120)"))"; return 1;; esac
    LAND_WHY="no approval of the head ${LAND_HEAD:0:7} by a reviewer who is not the author ($RM_REASON). Another identity reviews that commit: bash .uak/bin/uak review $ID --sha $LAND_HEAD --verdict approve"; return 1
  fi
  case "$LAND_PR_MERGEABLE:$LAND_PR_MSTATE" in
    *:draft) LAND_WHY="pull request #$n is a draft: mark it ready for review on the forge"; return 1;;
    false:*|*:dirty) LAND_WHY="pull request #$n conflicts with $BASE (mergeable $LAND_PR_MERGEABLE, $LAND_PR_MSTATE): its owner merges $BASE into the branch, and the new head needs its review"; return 1;;
    null:*) LAND_WHY="GitHub says its mergeability is not computed yet for pull request #$n (read 3 times): run land again in a minute"; return 1;;
  esac
  uak_cfg_var "$TXROOT/coord-source" Merge-Engine-Checks ''; RM_ENGINE_CHECKS=$CFG
  rm_ci_commit "$repo" "$LAND_HEAD" || { [ "$RM_CI_UNREAD" != yes ] || LAND_CODE=forge-unread; LAND_WHY=${RM_REASON#Merge-Engine ci: }; return 1; }
  return 0
}
# land_run: who (a human, by integrate_human_only, from the main checkout with no tracked change), the task (REVIEW, a pull
# request of this GitHub remote), land_ready, then `gh pr merge --merge --match-head-commit HEAD` with its own message,
# a fetch of the base (and a fast-forward of the main checkout when it is on the base), and the record by
# `integrate ID --integrated MERGE --reason TEXT` run as that human. One line a step. Run again after the forge merged, it
# skips the checks and the merge and only records. Without gh, or off GitHub, it prints the two steps by hand.
# `land_run --args ARGS` (bin/uak, block land-args, before its generic parser): reads ID and --reason into LAND_ID and
# LAND_REASON, so the dispatcher stays small.
land_run() {
  local gd= common= main= st= repo= n= rc=0 out= m= line= why= ch= q= who= ow= raw= LAND_ASKED= LAND_SECRET=
  # land_clean MAX TEXT [joins]: the one cleaner of what land takes from a person or the forge and prints or sends (the
  # reason, the title, the approver, check names, the forge's answers). An allow-list walked by bytes (an awk reads bytes
  # under LC_ALL=C; u8 as mem_select's in memory.sh): printable ASCII and whole UTF-8 characters (accents, CJK, emoji) are
  # kept; tab, CR and LF become a space; any other C0 control, DEL, a C1 control (U+0080-U+009F: U+009B is a CSI on VTE
  # and xterm), each byte that starts no valid UTF-8 character (a lone continuation, a lead cut short, an overlong C0/C1
  # lead, a surrogate, F5-FF), and the invisible characters (zero-width, bidi, fillers, soft hyphen, tags: hide() below)
  # become `?`, one each, so a cut is never a join. LAND_NCH: its characters, not bytes (200 x "é" is 200); LAND_CLEAN:
  # its first MAX characters (0: all), so a cut falls between two characters and is valid UTF-8. hide() only decides what
  # is shown; it is not what the secret scan joins by.
  # LAND_STRIP: the text a key split by anything a key cannot hold reads as once it is joined, built from what a key CAN
  # hold: the whole text with every byte that is not printable ASCII (0x20 to 0x7E) deleted. One byte rule, no Unicode
  # table: every character that is not ASCII (an invisible one, a Unicode space, a combining mark, a code point assigned
  # after this was written), every control byte and every byte that is not UTF-8 goes. With `joins`, also, one a line,
  # the same text from after each run of deleted bytes (the first 160 runs, 512 bytes each: a reason of 300 characters or
  # a GitHub title of 256 never reaches either), so a key whose prefix needs a boundary before it (`rk_live_`, `npm_`,
  # `eyJ`) still has one where a character that is not ASCII stood before it: "año→rk_li" U+200B "ve_…" joins as
  # "aork_live_…" on the first line and as "rk_live_…" on the line after "→". Why (UAK-276 rounds 3 and 4): the scan of
  # the cleaned text let `AKIAZ7` U+200B `Q2X9…` land as `AKIAZ7?Q2X9…`; then a list of hidden characters to delete
  # missed U+2065, U+FFF0, the tags past U+E007F and U+1BCA1. A list of what hides fails at the next character it lacks,
  # so the joined text keeps only what a key is made of. A plain space stays: a key split by one is the person's own
  # visible text. An awk that fails or answers in another shape stops land in a sentence (round 3: it said "land ID: .
  # Nothing changed." and "integer expression expected"). A slow awk has no time bound (a follow-up).
  land_clean() {
    local out= sep=$'\001'
    out=$(printf '%s.' "$2" | LC_ALL=C awk -v max="$1" -v joins="${3:+1}" '
      # land_clean (review-merge.sh): the sentinel "." ends the text, so a final newline is a character too.
      function u8(s, i,   k, b, c, need, lo, hi) {
        CP = index(BYTES, substr(s, i, 1)); if (CP < 128) return 1
        lo = 128; hi = 191
        if (CP >= 194 && CP <= 223) { need = 1; c = CP - 192 }
        else if (CP >= 224 && CP <= 239) { need = 2; c = CP - 224; if (CP == 224) lo = 160; if (CP == 237) hi = 159 }
        else if (CP >= 240 && CP <= 244) { need = 3; c = CP - 240; if (CP == 240) lo = 144; if (CP == 244) hi = 143 }
        else return 0
        for (k = 1; k <= need; k++) { b = (i + k <= length(s)) ? index(BYTES, substr(s, i + k, 1)) : 0
          if (b < lo || b > hi) return 0
          c = c * 64 + b - 128; lo = 128; hi = 191 }
        CP = c; return need + 1 }
      function hide(c) { return c < 32 || c == 127 || (c >= 128 && c <= 159) || c == 173 || c == 847 || c == 1564 ||
        c == 4447 || c == 4448 || c == 6068 || c == 6069 || (c >= 6155 && c <= 6159) || (c >= 8203 && c <= 8207) ||
        (c >= 8232 && c <= 8238) || (c >= 8288 && c <= 8292) || (c >= 8294 && c <= 8303) || c == 12644 || c == 65279 ||
        c == 65440 || (c >= 65529 && c <= 65531) || (c >= 119155 && c <= 119162) || (c >= 917504 && c <= 917631) }
      BEGIN { BYTES = ""; for (i = 1; i < 256; i++) BYTES = BYTES sprintf("%c", i) }
      { s = (NR > 1) ? s "\n" $0 : $0 }
      END { n = length(s) - 1; o = ""; d = ""; nch = 0; np = 0; gap = 0
        for (i = 1; i <= n; i += w) { w = u8(s, i); nch++; k = ""
          if (!w) { t = "?"; w = 1 }
          else if (CP == 9 || CP == 10 || CP == 13) t = " "
          else if (hide(CP)) t = "?"
          else { t = substr(s, i, w); if (CP >= 32 && CP <= 126) k = t }
          if (max == 0 || nch <= max) o = o t
          if (k == "") gap = 1
          else { if (gap && joins && d != "" && np < 160) P[++np] = length(d); gap = 0; d = d k } }
        j = d; for (p = 1; p <= np; p++) j = j "\n" substr(d, P[p] + 1, 512)
        printf "%d\001%s\001%s", nch, o, j }' 2>&1) && case $out in [0-9]*"$sep"*"$sep"*) ;; *) false;; esac || {
      out=$(printf '%s' "$out" | head -n 3 | LC_ALL=C tr -c ' -~' ' ' | cut -c 1-160)
      if [ "${LAND_ASKED:-}" = yes ]; then
        UAK_CODE=land-not-ready conflict "land $LAND_ID: its text cleaner (awk) failed${out:+ ($out)} after the merge was asked of the forge. Nothing was recorded: run land $LAND_ID again once awk works (if the forge merged it, land only records it)."
      fi
      UAK_CODE=land-not-ready conflict "land $LAND_ID: its text cleaner (awk) failed${out:+ ($out)}, so nothing it would send to the forge could be judged. Nothing was merged or recorded."
    }
    LAND_NCH=${out%%"$sep"*}; out=${out#*"$sep"}; LAND_CLEAN=${out%%"$sep"*}; LAND_STRIP=${out#*"$sep"}
  }
  # land_scan TEXT: true when TEXT looks like a secret (its kind in LAND_SECRET), for the reason and the title alike. It
  # reads three texts, each holding a key the other two miss: the raw one (a database URL whose password is letters that
  # are not ASCII around a tab: the cleaned text has a space there, the joined one no password), LAND_CLEAN (a private key
  # header whose space is a tab: the raw text has no space there, the joined one nothing) and LAND_STRIP with its joins (a
  # key split by anything that is not printable ASCII).
  land_scan() {
    land_clean 0 "$1" joins
    LAND_SECRET=$(printf '%s\n%s\n%s\n' "$1" "$LAND_CLEAN" "$LAND_STRIP" | secret_like)
  }
  if [ "${1:-}" = --args ]; then
    shift; LAND_ID= LAND_REASON=
    while [ "$#" -gt 0 ]; do
      case "$1" in
        --reason) [ "$#" -gt 1 ] || die "Missing value for --reason."; LAND_REASON=$2; shift;;
        -*) opt=$1; bad_opt;;
        *) [ -z "$LAND_ID" ] || { opt=$1; unexpected_arg; }; LAND_ID=$1;;
      esac
      shift
    done
    [ -n "$LAND_ID" ] && [ -n "$LAND_REASON" ] || die "Usage: $(usage | grep -E '^land( |$)' | head -n 1)"
    # The reason goes into the merge commit on the base (public, pushed): cleaned (land_clean), 300 characters at most
    # (counted as characters), and never a secret (secret_like, the claims scan), all checked here, before anything is
    # read or written.
    raw=$LAND_REASON; land_clean 301 "$raw"; LAND_REASON=$LAND_CLEAN
    [ "$LAND_NCH" -le 300 ] || die "land $LAND_ID: the reason has $LAND_NCH characters; say it in 300 at most (it is the body of the merge commit). Nothing changed."
    land_scan "$raw" &&
      UAK_CODE=secret-refused conflict "land $LAND_ID: the reason holds something that looks like a secret ($LAND_SECRET); it would be pushed in the merge commit, which every clone can read. Say it without the value (rotate it if it was real). Nothing was merged or recorded."
    return 0
  fi
  gd=$(cd "$(git -C "$ROOT" rev-parse --absolute-git-dir)" 2>/dev/null && pwd -P) || gd=
  common=$(cd "$ROOT" && cd "$(git rev-parse --git-common-dir)" 2>/dev/null && pwd -P) || common=
  main=${common%/.git}
  [ "$gd" = "$common" ] || UAK_CODE=human-only conflict "land runs from the main checkout, never a task worktree${UAK_AGENT:+ (here UAK_AGENT is $UAK_AGENT)}: cd \"$main\" && UAK_HUMAN=${HUMAN:-NAME} UAK_AGENT= bash .uak/bin/uak land $ID --reason \"…\""
  why=
  [ -n "$HUMAN" ] || why="no UAK_HUMAN in the shell"
  [ -n "$why" ] || [ -z "${UAK_AGENT:-}" ] || why="UAK_AGENT is $UAK_AGENT"
  [ -n "$why" ] || integrate_human_only || why="$AGENT is not $HUMAN"
  ATTEMPT=land; fresh_state; coord_init; RECORD=$(task_file)
  [ -n "$why" ] || integrate_human_only || why="$HUMAN works on claims as an agent"
  [ -z "$why" ] || UAK_CODE=human-only conflict "land is a human's command ($why): the person runs UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak land $ID --reason \"…\" in their own shell, from the main checkout. An agent asks: bash .uak/bin/uak msg human \"$ID: please land it\""
  st=$(field "$RECORD" State 2>/dev/null)
  if [ "$st" = INTEGRATED ]; then say "OK land $ID | already INTEGRATED ($(field "$RECORD" Merge-Commit | cut -c 1-7)); nothing to do"; return 0; fi
  [ "$st" = REVIEW ] || UAK_CODE=land-not-ready conflict "land $ID: it is ${st:-AVAILABLE}, not REVIEW: land merges a task handed in for review (bash .uak/bin/uak done $ID --pr URL)"
  PR_URL=$(field "$RECORD" PR)
  repo=$(printf '%s\n' "$REMOTE_URL" | sed 's@^git\@github.com:@@;s@^ssh://git\@github.com/@@;s@^https://github.com/@@;s@\.git$@@')
  why=
  case "$REMOTE_URL" in *github.com[:/]*) ;; *) why="the remote is not on GitHub";; esac
  [ -n "$why" ] || command -v gh >/dev/null 2>&1 || why="gh is not on PATH"
  if [ -n "$why" ]; then
    q=$(printf '%s' "$(one_line "$LAND_REASON")" | sed 's/[\\"$`]/\\&/g')
    say "LAND $ID | $why: nothing changed. The two steps by hand:"
    say "  1. merge ${PR_URL:-the pull request} on the forge with a merge commit (not squash or rebase), once it is approved at its head and its required checks are green"
    say "  2. UAK_HUMAN=$HUMAN UAK_AGENT= bash .uak/bin/uak integrate $ID --integrated SHA --reason \"$q\"   (SHA: that merge commit)"
    UAK_CODE=land-not-ready conflict "land $ID: $why, so it merges nothing; the two steps above do it by hand."
  fi
  printf '%s\n' "$PR_URL" | grep -Eq '^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9][0-9]*$' &&
    [ "$(printf '%s' "${PR_URL#https://github.com/}" | sed 's@/pull/.*@@' | tr '[:upper:]' '[:lower:]')" = "$(printf '%s' "$repo" | tr '[:upper:]' '[:lower:]')" ] ||
    UAK_CODE=land-not-ready conflict "land $ID: its PR (${PR_URL:-none}) is not a pull request of $repo on GitHub: hand it in with that URL (bash .uak/bin/uak done $ID --pr URL)"
  n=${PR_URL##*/}
  ch=$(git -C "$ROOT" status --porcelain --untracked-files=no 2>/dev/null | head -n 3 | cut -c 4- | tr '\n' ' ')
  [ -z "$ch" ] || UAK_CODE=land-not-ready conflict "land $ID: the main checkout has changes to tracked files (${ch% }): land fast-forwards it after the merge; commit or stash them first. Nothing changed."
  land_ready "$repo" "$n" || rc=$?
  case $rc in
    0) # The title is the author's text, read from the forge: cleaned, no secret in the whole of it, cut at 256 characters
       # (GitHub's own cap). The approver and the check names are the forge's text too.
       land_scan "$LAND_TITLE" &&
         UAK_CODE=secret-refused conflict "land $ID: the title of pull request #$n holds something that looks like a secret ($LAND_SECRET); it would be the subject of the merge commit. Its author renames it on the forge (rotate it if it was real). Nothing was merged or recorded."
       land_clean 256 "$LAND_TITLE"; q=$LAND_CLEAN
       land_clean 0 "$APPROVED_BY"; who=$LAND_CLEAN; land_clean 0 "$(field "$RECORD" Owner)"; ow=$LAND_CLEAN; land_clean 0 "$RM_CI_CHECKS"
       say "LAND $ID | checked: head ${LAND_HEAD:0:7} approved by $who (author $ow), mergeable ($LAND_PR_MSTATE), required checks green: $LAND_CLEAN"
       LAND_ASKED=yes
       if ! gh_read "$TXROOT/land-merge" pr merge "$n" -R "$repo" --merge --match-head-commit "$LAND_HEAD" \
            --subject "Merge pull request #$n: $q" --body "Landed $ID by $HUMAN: $LAND_REASON"; then
         land_clean 240 "$(cat "$TXROOT/land-merge.err" "$TXROOT/land-merge" 2>/dev/null | tr '\r\n' '  ' | sed 's/  */ /g;s/ $//')"
         UAK_CODE=land-not-ready conflict "land $ID: gh pr merge at head ${LAND_HEAD:0:7} did not succeed ($LAND_CLEAN). Nothing was recorded. Run it again: bash .uak/bin/uak land $ID --reason \"…\"; if the forge merged it, land only records it; if the head moved, the new head needs its review first."
       fi
       rc=0; land_ready "$repo" "$n" || rc=$?
       land_clean 0 "$LAND_WHY"; LAND_WHY=$LAND_CLEAN
       [ "$rc" = 2 ] || UAK_CODE=${LAND_CODE:-land-not-ready} conflict "land $ID: the forge took the merge, but pull request #$n does not read as merged${LAND_WHY:+ ($LAND_WHY)} (a merge queue or auto-merge?). Nothing was recorded: run land $ID again once it is merged."
       m=$LAND_MERGE
       say "LAND $ID | merged: #$n at head ${LAND_HEAD:0:7}, merge commit ${m:0:7} (Merge pull request #$n: $q)";;
    2) m=$LAND_MERGE
       say "LAND $ID | merged already: #$n at merge commit ${m:0:7} (merged on the forge before this run); the checks and the merge are skipped";;
    *) land_clean 0 "$LAND_WHY"; UAK_CODE=$LAND_CODE conflict "land $ID: $LAND_CLEAN. Nothing changed.";;
  esac
  git -C "$ROOT" fetch -q "$REMOTE" "+refs/heads/$BASE:refs/remotes/$REMOTE/$BASE" 2> "$TXROOT/land-fetch" ||
    gitfail "land $ID: the fetch of $BASE failed ($(head -n 1 "$TXROOT/land-fetch")). Pull request #$n is merged on the forge (${m:0:7}): run land $ID again to record it."
  git -C "$ROOT" merge-base --is-ancestor "$m" "refs/remotes/$REMOTE/$BASE" 2>/dev/null ||
    UAK_CODE=land-not-ready conflict "land $ID: the merge commit ${m:0:7} is not on $REMOTE/$BASE yet: run land $ID again in a minute (it only records)."
  line="the main checkout is on $(git -C "$ROOT" symbolic-ref -q --short HEAD 2>/dev/null || printf 'a detached HEAD'); left as it was"
  if [ "$(git -C "$ROOT" symbolic-ref -q --short HEAD 2>/dev/null)" = "$BASE" ]; then
    if git -C "$ROOT" merge -q --ff-only "refs/remotes/$REMOTE/$BASE" > "$TXROOT/land-ff" 2>&1; then line="the main checkout is at $(git -C "$ROOT" rev-parse --short HEAD)"
    else line="the main checkout did not fast-forward ($(one_line "$(head -n 2 "$TXROOT/land-ff")" | cut -c 1-160)); left as it was"; fi
  fi
  say "LAND $ID | fetched: $REMOTE/$BASE at $(git -C "$ROOT" rev-parse --short "refs/remotes/$REMOTE/$BASE"); $line"
  rc=0
  out=$(cd "$ROOT" && unset UAK_JSON UAK_JSON_META && UAK_HUMAN=$HUMAN UAK_AGENT= bash "$UAK_BIN/uak" integrate "$ID" --integrated "$m" --reason "$LAND_REASON" 2>&1) || rc=$?
  [ -z "$out" ] || printf '%s\n' "$out"
  [ "$rc" = 0 ] || UAK_CODE=land-not-ready conflict "land $ID: integrate did not record it (above). Pull request #$n is merged on the forge (${m:0:7}): fix what integrate says, then run land $ID again (it only records)."
  say "LAND $ID | recorded: INTEGRATED with merge commit ${m:0:7} (integrate, as $HUMAN)"
}
