# Async agent messaging on the claims branch; Bash 3.2+.
# Why: related tasks must notify each other without a human relay,
# and Git is the only channel shared by Claude Code, Cursor and Codex across machines.
# inbox/log.md is append-only: "- N | epoch | from | to | kind | task | text".
# Targets: agent:NAME, task:ID (reaches whoever holds it, now or later), all, human.
# One message to several targets is ONE line with a comma list (task:A,task:B).
# Why (Reap buildathon): 63 of 365 lines were the same contract copied once per related task.
MSG_LOG=inbox/log.md
MSG_TO= MSG_KIND=info MSG_TASK= MSG_TEXT= MSG_SENT= MSG_ACK=no MSG_MODE=unread MSG_ACK_UPTO=0
msg_valid_kind() {
  case "$1" in info|request|contract|blocker|reply|review|approve|reject|integrated|human) return 0;; *) return 1;; esac
}
# IDs related to $1 both ways: Depends on, Uses contract, Related, Contracts.
msg_related() {
  [ -f "$BACKLOG" ] || return 0
  awk -v id="$1" '
    function ids(s,   out) { out=""; while (match(s, /[A-Z][A-Z0-9]*-[0-9][0-9][0-9]+/)) { out=out " " substr(s, RSTART, RLENGTH); s=substr(s, RSTART+RLENGTH) } return out }
    /^## / { cur=($2 ~ /^[A-Z][A-Z0-9]*-[0-9]+$/) ? $2 : ""; next }
    cur != "" {
      s=$0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s)
      if (s ~ /^(Depends on|Uses contract|Related|Contracts)[[:space:]]*:/) {
        n=split(ids(s), a, " ")
        for (i=1; i<=n; i++) { if (cur==id) rel[a[i]]=1; else if (a[i]==id) rel[cur]=1 }
      }
    }
    END { for (k in rel) if (k != id) print k }' "$BACKLOG" | sort -u
}
msg_append() {
  # $1 to, $2 kind, $3 task, $4 text
  local n= body=$4
  . "${UAK_BIN:-${BASH_SOURCE[0]%/lib/*}}/lib/untrusted.sh" || return 1
  body=$(one_line "${body//|//}" | uak_clean 0) || return 1
  mkdir -p "$TX/inbox"
  [ -f "$TX/$MSG_LOG" ] || printf '%s\n' '# Agent messages' '' \
    'Append-only; use bash .uak/bin/uak msg / inbox. Format: - N | epoch | from | to | kind | task | text' '' > "$TX/$MSG_LOG"
  n=$(grep -c '^- [0-9]' "$TX/$MSG_LOG" || true); n=$((n + 1))
  printf -- '- %s | %s | %s | %s | %s | %s | %s\n' "$n" "$NOW" "${AGENT:-scheduler}" "$1" "$2" "${3:--}" \
    "$body" >> "$TX/$MSG_LOG"
  MSG_SENT="${MSG_SENT}${MSG_SENT:+, }#$n→$1"
}
# The same, from a given sender (the scheduler re-offers reviews in someone else's tick).
msg_append_as() { local AGENT=$1; shift; msg_append "$@"; }
msg_notify_related() {
  # $1 source task, $2 kind, $3 text.
  # integrated: one message per owner of currently claimed related tasks; free tasks start from main.
  # Why: at Hack-Nation 2026, 194 of 717 messages were duplicate per-task integrated notices.
  local r= owner= owners='' tasks=
  if [ "$2" != integrated ]; then
    tasks=$(msg_related "$1" | sed 's/^/task:/' | tr '\n' ',' | sed 's/,$//')
    [ -z "$tasks" ] || msg_append "$tasks" "$2" "$1" "$3"
    return 0
  fi
  for r in $(msg_related "$1"); do
    [ -f "$TX/claims/$r.md" ] || continue
    [ "$(field "$TX/claims/$r.md" Owner)" != "$AGENT" ] || continue
    owner=$(field "$TX/claims/$r.md" Owner)
    case " $owners " in *" $owner "*) ;; *) owners="$owners $owner";; esac
  done
  # One line for every owner: "affects: HACK-003 ana-1, HACK-004 ana-2" (MLB: 3 lines per integration).
  [ -n "$owners" ] || return 0
  tasks=$(for r in $(msg_related "$1"); do
    [ -f "$TX/claims/$r.md" ] || continue; owner=$(field "$TX/claims/$r.md" Owner)
    [ "$owner" != "$AGENT" ] && printf '%s %s, ' "$r" "$owner"
  done)
  msg_append "$(printf 'agent:%s,' $owners | sed 's/,$//')" integrated "$1" "$3 (affects: ${tasks%, })"
}
# Presence: the last time each identity did anything visible on claims (an event, an inbox read, a message).
# Online = within Presence-Seconds (default 30 min); recent = within 3 h. Prints "S NAME EPOCH" per identity and
# "H NAME" for names that are humans (a meta/agents Human field, or a bare name like "ana" next to "ana-1").
# Why (MLB hackathon, v5 week): 67 review requests went to one named reviewer; that reviewer gave the verdict for
# 14. "Active" meant any message in 3 h, so closed sessions and even a human's own name got picked.
msg_presence() { local v=; v=$(coord_config Presence-Seconds 1800 2>/dev/null); case "$v" in ''|*[!0-9]*) v=1800;; esac; printf '%s' "$v"; }
msg_seen_all() {
  local f=
  # Cached for one re-offer pass (msg_reoffer_reviews): it was computed up to 5 times per REVIEW task.
  if [ -n "${MSG_SEEN_CACHE:-}" ] && [ -f "$MSG_SEEN_CACHE" ]; then cat "$MSG_SEEN_CACHE"; return 0; fi
  set --   # file arguments, safe with spaces in the temp path (Windows profiles)
  for f in "$TX"/meta/agents/*.md "$TX"/inbox/read/*.md "$TX/$MSG_LOG"; do [ -f "$f" ] && set -- "$@" "$f"; done
  [ "$#" -gt 0 ] || return 0
  awk -F' [|] ' '
    FNR == 1 { name = FILENAME; sub(/.*\//, "", name); sub(/\.md$/, "", name); log_ = (FILENAME ~ /inbox\/log\.md$/) }
    log_ { if ($0 ~ /^- [0-9]/ && $3 != "" && $2 + 0 > seen[$3]) seen[$3] = $2 + 0; next }
    /^Role: human/ { human[name] = 1 }
    /^Updated: / { v = substr($0, 10) + 0; if (v > seen[name]) seen[name] = v }
    /^Human: / { h = substr($0, 8); if (h != "" && h != name) human[h] = 1 }
    /^Last: / { last[name] = substr($0, 7) + 0 }
    /^Session-Ended: / { ended[name] = substr($0, 16) + 0 }
    END {
      for (n in ended) if (ended[n] >= seen[n]) print "A", n
      # "ana" next to "ana-1", and "juan-pablo" next to "juan-pablo-1": the agent suffix is a number. Why (audit, Oct
      # 2026): a human with a dash in the name was taken for an agent and could be picked as reviewer.
      for (n in seen) { p = n; if (sub(/-[0-9]+$/, "", p) && p !~ /-[0-9]+$/ && (p in seen)) human[p] = 1 }
      # Case-blind: on macOS meta/agents/Ana.md opens the ana.md already there, so the Role lands on "ana"
      # while the human signs "Ana". Why (Hacktoberfest): 22 review offers went to the name of a human, 15+ min each.
      for (h in human) lh[tolower(h)] = 1
      for (n in seen) if (tolower(n) in lh) human[n] = 1
      for (n in seen) print "S", n, seen[n]
      for (n in human) print "H", n
      for (n in last) print "L", n, last[n]
    }' "$@" 2>/dev/null
}
# Last time NAME was seen (0 if never).
msg_seen() { msg_seen_all | awk -v n="$1" '$1 == "S" && $2 == n { print $3; f = 1 } END { if (!f) print 0 }'; }
# NAME closed its session with `uak away` and did nothing since.
msg_away() { msg_seen_all | awk -v n="$1" '$1 == "A" && $2 == n { f = 1 } END { exit !f }'; }
# Suggested reviewer: an online agent first (seen within Presence-Seconds), else a recent one (3 h); never the owner,
# a retired identity, a human, or a name in MSG_PICK_EXCLUDE (already offered this SHA). Within a tier: whoever
# rejected the previous SHA (they know the diff), then another human's agent, then idle agents (no CLAIMED/BLOCKED
# task), then the fewest verdicts.
# Why: Hack-Nation (2 agents gave 51 of 70 verdicts), Reap (busy agents answered "I can't review now"), MLB
# (15 rotations went to identities without a session; the author's own human got its review twice; every
# re-review needed an extra message to the rejecter).
MSG_PICK_REJECTER= MSG_PICK_EXCLUDE=
# Who rejected the current review of task $2 (not owner $1, not retired); empty otherwise.
msg_last_rejecter() {
  local rv="$TX/reviews/$2.md" who=
  [ -f "$rv" ] && [ "$(field "$rv" Verdict)" = reject ] || return 0
  who=$(field "$rv" Reviewer)
  [ -n "$who" ] && [ "$who" != "$1" ] && [ ! -f "$TX/meta/retired/$who.md" ] && printf '%s' "$who"
  return 0
}
msg_retired() { local f=; for f in "$TX"/meta/retired/*.md; do [ -f "$f" ] && basename "$f" .md; done | tr '\n' ' '; }
msg_pick_reviewer() {
  local c= busy=' ' retired=
  MSG_PICK_REJECTER=
  [ -f "$TX/$MSG_LOG" ] || return 0
  retired=" $(msg_retired) "
  # Only identities the gate lets review (review_identity_eligible): a live claim, the reviewer role, or a task
  # integrated within a day. Why (audit, Oct 2026): offers went to identities with no claim, whose --start was
  # refused, and each one cost a 15-min re-offer window.
  local elig=' ' st= until= r= win=
  win=${REVIEW_LEASE:-86400}; case "$win" in ''|*[!0-9]*) win=86400;; esac; [ "$win" -ge 86400 ] || win=86400
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] || continue
    st=$(field "$c" State)
    case "$st" in CLAIMED|BLOCKED) busy="$busy$(field "$c" Owner) ";; esac
    until=$(field "$c" Lease-Until); case "$until" in ''|*[!0-9]*) until=0;; esac
    case "$st" in CLAIMED|BLOCKED|REVIEW) [ "$NOW" -ge "$until" ] || elig="$elig$(field "$c" Owner) ";; esac
  done
  for r in "$TX"/roles/reviewers/*.md; do
    [ -f "$r" ] && [ -n "$(field "$r" Registered-By)" ] && elig="$elig$(field "$r" Reviewer) "
  done
  for r in "$TX"/tasks/*.md; do
    [ -f "$r" ] && [ "$(field "$r" State)" = INTEGRATED ] || continue
    until=$(field "$r" Updated); case "$until" in ''|*[!0-9]*) continue;; esac
    [ $((NOW - until)) -gt "$win" ] || elig="$elig$(field "$r" Owner) "
  done
  MSG_PICK_REJECTER=$(msg_last_rejecter "$1" "${2:-none}")
  msg_seen_all > "$TXROOT/seen"
  awk -F' [|] ' -v owner="$1" -v now="$NOW" -v busy="$busy" -v retired="$retired" -v rej="$MSG_PICK_REJECTER" -v elig="$elig" \
      -v excl=" $MSG_PICK_EXCLUDE " -v online="$(msg_presence)" -v sf="$TXROOT/seen" '
    function human(n) { if (n ~ /-[A-Za-z0-9]+$/) sub(/-[A-Za-z0-9]+$/, "", n); return n }
    BEGIN { while ((getline l < sf) > 0) { split(l, fl, " "); if (fl[1] == "H") ishuman[fl[2]] = 1; else if (fl[1] == "S") seen[fl[2]] = fl[3] + 0; else if (fl[1] == "A") away[fl[2]] = 1 } }
    /^- [0-9]/ { if ($5 == "approve" || $5 == "reject") load[$3]++ }
    function better(a, b) {
      if (tier[a] != tier[b]) return tier[a] > tier[b]
      if ((a == rej) != (b == rej)) return a == rej
      oa = human(a) != human(owner); ob = human(b) != human(owner)
      if (oa != ob) return oa
      ia = index(busy, " " a " ") == 0; ib = index(busy, " " b " ") == 0
      if (ia != ib) return ia
      return load[a]+0 < load[b]+0 || (load[a]+0 == load[b]+0 && a < b)
    }
    END {
      for (n in seen) {
        # Never "github" (the sender of pr-sync messages) nor a human (Role: human). Why (Chilangatón): 14 of 48 review
        # offers went to "github" (idle, no verdicts, so always the best pick) and 3 to the UAK_HUMAN name of a human;
        # each waited 15 min for the re-offer.
        if (n == owner || n == "scheduler" || n == "github" || n == "" || (n in ishuman) || (n in away) || index(retired, " " n " ") || index(excl, " " n " ") || !index(elig, " " n " ")) continue
        age = now - seen[n]; if (age > 10800) continue
        tier[n] = (age <= online) ? 2 : 1
      }
      best = ""; for (a in tier) if (best == "" || better(a, best)) best = a; print best }' "$TX/$MSG_LOG"
}
# A review offer to one agent lapses after Review-Offer-Seconds (default 15 min) without `review --start` or a
# verdict on that SHA: the next status/next of any agent re-offers it to another agent, and after two lapses to
# all. The message says why, so nothing waits on a closed session. Run from the tick (status/next).
# Why (MLB hackathon, v5 week): median 55 min and p90 11 h from the review request to the verdict; 22 messages
# were humans or agents asking around "who can review X?".
msg_reoffer_reviews() {
  local c= id= tip= owner= last= offer= lt= lto= who= n= offered= pr= lk= lu= age= note= seen_t= reviewer= live= window=
  offer=$(coord_config Review-Offer-Seconds 900 2>/dev/null); case "$offer" in ''|*[!0-9]*) offer=900;; esac
  [ "$offer" -gt 0 ] && [ -f "$TX/$MSG_LOG" ] || return 0
  # UAK-454: keep reviewers seen within 2.5 offer intervals (2,250 s by default).
  # Only the activity cutoff changes. An unanswered offer still lapses after one interval.
  window=$((10#$offer * 5 / 2))
  # One pass over the log for every task's review offers, and presence computed once. Why (audit, Oct 2026): 30 REVIEW
  # tasks on a 5,000-line log took 2 s per tick and 19 s when offers lapsed, inside the push transaction.
  awk -F' [|] ' '/^- [0-9]/ && $5 == "review" { print $6 "|" substr($1, 3) "|" $2 "|" $4 "|" $7 }' "$TX/$MSG_LOG" > "$TXROOT/review-offers"
  MSG_SEEN_CACHE= ; msg_seen_all > "$TXROOT/seen-cache"; MSG_SEEN_CACHE="$TXROOT/seen-cache"
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] && [ "$(field "$c" State)" = REVIEW ] || continue
    id=$(field "$c" ID); owner=$(field "$c" Owner); tip=$(field "$TX/tasks/$id.md" Task-Tip); pr=$(field "$c" PR)
    [ -n "$tip" ] || continue
    [ "$(field "$TX/reviews/$id.md" SHA)" != "$tip" ] || continue          # a verdict on this SHA exists
    lk="$TX/reviews/$id.reviewing"
    if [ -f "$lk" ] && [ "$(field "$lk" SHA)" = "$tip" ]; then
      lu=$(field "$lk" Until | tr -cd '0-9'); [ "$NOW" -ge "${lu:-0}" ] || continue   # someone is on it
    fi
    # The offers for this SHA: "N|epoch|to" of every review message on this task that names the SHA.
    awk -F'|' -v id="$id" -v tip="$tip" '$1 == id && index(substr($0, length($1 $2 $3 $4) + 5), tip) { print $2 "|" $3 "|" $4 }' \
      "$TXROOT/review-offers" > "$TXROOT/offers"
    last=$(tail -n 1 "$TXROOT/offers"); [ -n "$last" ] || continue
    lt=${last#*|}; lt=${lt%%|*}; lto=${last##*|}
    case "$lto" in agent:*) ;; *) continue;; esac                     # already offered to all
    age=$((NOW - lt)); who=${lto#agent:}; who=${who%%,*}
    [ "$age" -ge "$offer" ] || [ "${MSG_DECLINED:-}" = "$id $who" ] || continue
    offered=$(cut -d'|' -f3 "$TXROOT/offers" | sed -n 's/^agent://p' | tr ',' ' ' | tr '\n' ' ')
    n=$(wc -l < "$TXROOT/offers" | tr -d ' ')
    seen_t=$(msg_seen "$who")
    if [ "${MSG_DECLINED:-}" = "$id $who" ]; then note="$who declined it"
    elif msg_away "$who"; then note="$who closed its session"
    elif [ "$seen_t" -le "$lt" ]; then note="$who has not been seen since the offer $((age / 60)) min ago"
    else note="$who did not start it in $((age / 60)) min"; fi
    if [ "$n" -ge 3 ]; then
      reviewer=; note="nobody started it"
    else
      # UAK-454: a stale reviewer cost another whole window. Filter the picker's presence once per pass,
      # keeping the full history for the note above and the usual eligibility and ranking in msg_pick_reviewer.
      if [ -z "$live" ]; then
        live="$TXROOT/seen-live"
        awk -v now="$NOW" -v window="$window" '$1 != "S" || now - $3 <= window' "$MSG_SEEN_CACHE" > "$live"
      fi
      reviewer=$(MSG_SEEN_CACHE="$live" MSG_PICK_EXCLUDE="$offered" msg_pick_reviewer "$owner" "$id")
      # A recent agent may already have had the offer or be ineligible. Keep an explicit decline,
      # and report inactivity only when no other agent appeared in the filtered presence data.
      if [ -z "$reviewer" ] && [ "${MSG_DECLINED:-}" != "$id $who" ]; then
        if awk -v owner="$owner" '
          $1 == "H" { human[$2] = 1 }
          $1 == "S" && $2 != owner && $2 != "scheduler" && $2 != "github" { seen[$2] = 1 }
          END { for (agent in seen) if (!(agent in human)) exit 0; exit 1 }
        ' "$live"; then
          note="nobody started it"
        else
          note="no agent seen in $((window / 60)) min"
          [ "$((window % 60))" -eq 0 ] || note="$note $((window % 60)) s"
        fi
      fi
    fi
    if [ -n "$reviewer" ]; then
      msg_append_as scheduler "agent:$reviewer" review "$id" "$id ready for review (reassigned: $note): $pr (SHA $tip). /uak-review $id. Not free? Leave it: it moves to another agent in $((offer / 60)) min."
    else
      msg_append_as scheduler all review "$id" "$id ready for review (offered to ${offered% }; $note): $pr (SHA $tip). First free agent: /uak-review $id"
    fi
  done
  MSG_SEEN_CACHE=
  return 0
}
# Unread messages that need an answer, addressed to another identity of the same human that went offline.
# `next` shows them so the human's live identity can answer or take over. Why (MLB hackathon): one human ran 8
# identities; reviews and requests kept reaching the ones whose sessions had closed, and nobody saw them.
msg_orphans() {
  [ -n "$AGENT" ] && [ -f "$TX/$MSG_LOG" ] || return 0
  msg_seen_all > "$TXROOT/seen"
  awk -F' [|] ' -v me="$AGENT" -v now="$NOW" -v online="$(msg_presence)" -v sf="$TXROOT/seen" '
    function human(n) { if (n ~ /-[A-Za-z0-9]+$/) sub(/-[A-Za-z0-9]+$/, "", n); return n }
    BEGIN { while ((getline l < sf) > 0) { split(l, fl, " "); if (fl[1] == "S") seen[fl[2]] = fl[3] + 0; else if (fl[1] == "L") last[fl[2]] = fl[3] + 0; else if (fl[1] == "A") away[fl[2]] = 1 } }
    /^- [0-9]/ {
      n = substr($1, 3) + 0
      if (now - $2 > 86400 || $5 !~ /^(review|request|reject|contract|approve)$/) next
      k = split($4, t, ",")
      for (i = 1; i <= k; i++) {
        if (t[i] !~ /^agent:/) continue
        x = substr(t[i], 7)
        if (x == me || human(x) != human(me) || (now - seen[x] <= online && !(x in away)) || n <= last[x] + 0) continue
        if (seen[x] > $2 && !(x in away)) continue      # it was seen after the message: it had its chance
        line[++c] = sprintf("  #%d · for %s (offline %d min) · %s %s · %s", n, x, (now - seen[x]) / 60, $5, $6, substr($7, 1, 110))
      }
    }
    END {
      if (!c) exit
      print "For your offline identities (" c "; nobody else will see them):"
      for (i = (c > 4 ? c - 3 : 1); i <= c; i++) print line[i]
      print "  Answer the sender (uak msg NAME --kind reply) or take the task over: uak handover ID --to " me " (allowed after 1 h"
      print "  offline). An identity you will not use again: UAK_HUMAN=NAME uak retire NAME (its reviews go to others)."
    }' "$TX/$MSG_LOG"
}
msg_owned() {
  local c=
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] || continue
    [ "$(field "$c" Owner)" != "$AGENT" ] || field "$c" ID
  done | tr '\n' ' '
}
# msg_mark_local (UAK-442): the read mark this machine keeps for $AGENT, <common git dir>/uak-inbox-read/$AGENT, shared
# by the clone's worktrees, never in a work tree and never pushed as a file. `uak inbox --ack` writes it
# (msg_inbox_run); the identity's next write to claims publishes it (msg_ack_mutate carry, from mutate). Lines:
# "Agent: NAME", "Last: N", "Updated: EPOCH" and one "Thread: ID N" per claim whose thread was read up to N; any
# other line is skipped. Sets MSG_MARK_FILE (empty: no place for a mark), MSG_MARK_LAST (0: none), MSG_MARK_AT,
# MSG_MARK_THREADS (" ID:N ID:N ") and MSG_MARK_BAD=yes for a file whose numbers cannot be true. A mark is believed
# only whole: a number beyond the newest message of the log in $TX, another identity's name (two names that differ
# in case are one file on macOS and Windows) or a number that is not one leave no mark at all, so a damaged file
# shows messages again and never hides one. Fails only when there is no place for a mark.
# Bounds (amend 2026-12-22, point 3; a 1 MB file took 19 s to read and a folder at the path got one stray file per
# ack): a folder at the path, a file over 64 KB or a line over 200 characters is no mark either, said in one line on
# stderr, once per command (a marker in the command's temp folder: msg_select runs in subshells). The size is asked
# before the file is opened and no more than 201 characters of a line are ever read.
# Why (2026-12-16, 31 agents on one claims branch): 70 of 1,309 claims commits were `uak: inbox`.
msg_mark_local() {
  local line= v= id= top= who= why=
  [ "${MSG_MARK_HOLD:-}" != yes ] || return 0   # msg_select read it already for this call
  MSG_MARK_FILE= MSG_MARK_LAST=0 MSG_MARK_AT=0 MSG_MARK_THREADS=' ' MSG_MARK_BAD=no
  case "${AGENT:-}" in ''|.*|*[!A-Za-z0-9_.-]*) return 1;; esac
  cache_dir 2>/dev/null || return 1
  MSG_MARK_FILE=${CACHE_DIR%/*}/uak-inbox-read/$AGENT
  if [ -d "$MSG_MARK_FILE" ]; then why='is a folder'
  elif [ ! -f "$MSG_MARK_FILE" ]; then return 0
  else
    { v=$(wc -c < "$MSG_MARK_FILE"); } 2>/dev/null || v=
    case "$v" in *[!0-9\ ]*|'') v=;; *) v=$((v + 0));; esac   # BSD wc pads its number with spaces
    case "$v" in '') why='cannot be read';; ????????*) why='is over 64 KB';; *) [ "$v" -le 65536 ] || why='is over 64 KB';; esac
  fi
  [ -n "$why" ] || { while IFS= read -r -n 201 line || [ -n "$line" ]; do
    [ "${#line}" -le 200 ] || { why='has a line over 200 characters'; break; }
    line=${line%$'\r'}
    case "$line" in
      "Agent: "*) who=${line#Agent: };;
      "Last: "*|"Updated: "*)
        v=${line#*: }
        case "$v" in ''|*[!0-9]*|????????????*) MSG_MARK_BAD=yes;; esac
        [ "$MSG_MARK_BAD" = yes ] || case "$line" in L*) MSG_MARK_LAST=$((10#$v));; *) MSG_MARK_AT=$((10#$v));; esac;;
      "Thread: "*)
        v=${line#Thread: }; id=${v%% *}; v=${v#* }
        case "$id:$v" in *[!A-Za-z0-9-]*:*|:*|*:|*:*[!0-9]*|*:????????????*) MSG_MARK_BAD=yes;; *) MSG_MARK_THREADS="$MSG_MARK_THREADS$id:$((10#$v)) ";; esac;;
    esac
  done < "$MSG_MARK_FILE"; } 2>/dev/null
  if [ -n "$why" ]; then
    MSG_MARK_BAD=yes MSG_MARK_LAST=0 MSG_MARK_AT=0 MSG_MARK_THREADS=' '
    if [ -d "${TXROOT:-}" ] && [ ! -f "$TXROOT/mark-said" ]; then
      { : > "$TXROOT/mark-said"; } 2>/dev/null || :
      say "NOTE: the inbox read mark of this machine, $MSG_MARK_FILE, $why: it counts as no mark (messages already read may be shown again)." >&2
    fi
    return 0
  fi
  [ "$who" = "$AGENT" ] && [ "$MSG_MARK_LAST" -gt 0 ] || MSG_MARK_BAD=yes
  if [ "$MSG_MARK_BAD" = no ]; then
    # No mark is ahead of the log it was read from: the highest number it names against the newest message.
    top=0; [ ! -f "${TX:-}/$MSG_LOG" ] || top=$(awk -F' [|] ' '/^- [0-9]/ { n = substr($1, 3) + 0; if (n > m) m = n } END { print m + 0 }' "$TX/$MSG_LOG" 2>/dev/null)
    case "$top" in ''|*[!0-9]*) top=0;; esac
    [ "$MSG_MARK_LAST" -le "$top" ] || MSG_MARK_BAD=yes
    for v in $MSG_MARK_THREADS; do [ "${v##*:}" -le "$top" ] || MSG_MARK_BAD=yes; done
  fi
  [ "$MSG_MARK_BAD" = no ] || { MSG_MARK_LAST=0 MSG_MARK_AT=0 MSG_MARK_THREADS=' '; }
  return 0
}
# The newer of the mark on claims and the mark of this machine.
msg_last_read() {
  local v=
  v=$(field "$TX/inbox/read/$AGENT.md" Last)
  case "$v" in ''|*[!0-9]*) v=0;; esac
  msg_mark_local || :
  [ "${MSG_MARK_LAST:-0}" -le "$v" ] || v=$MSG_MARK_LAST
  printf '%s' "$v"
}
msg_select() {
  # $1: unread | all | task:ID | human
  [ -f "$TX/$MSG_LOG" ] || return 0
  # A newer contract from the same sender about the same task, to the same targets, supersedes the older one (a
  # contract to another consumer is not replaced: audit, Oct 2026, the first of two contracts to two tasks vanished
  # from its recipient's inbox). The inbox shows only
  # the current one, the task thread marks the old one. Why (Reap buildathon): two contracts for the same
  # endpoint (#127, #129) arrived minutes apart and a consumer had to ask which shape was final.
  # A new identity (no read pointer yet) starts with the last 6 h, plus anything addressed to it by name.
  # Why (MLB hackathon): 5 identities joined mid-event and each got up to 22 unread "all" messages, 60 h old.
  # UAK-442: the mark kept on this machine is read once here (msg_last_read below reuses it).
  local MSG_MARK_HOLD=no; msg_mark_local || :; MSG_MARK_HOLD=yes
  local since=0; [ -f "$TX/inbox/read/$AGENT.md" ] || since=$((NOW - ${UAK_INBOX_FRESH_SECONDS:-21600}))
  # The thread of a task an identity just took (claim, handover): its messages since the claim's Thread-Read, even
  # older than the inbox pointer, for one day. Why (audit, Oct 2026): a request "sent to its task, so whoever takes
  # it over reads it" never reached the next owner, whose pointer was already past it.
  local tread=' ' c= tr= lt=
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] && [ "$(field "$c" Owner)" = "$AGENT" ] || continue
    tr=$(field "$c" Thread-Read); case "$tr" in ''|*[!0-9]*) continue;; esac
    c=$(field "$c" ID)
    # The thread mark this machine keeps for that claim, when newer (the ack that is not on claims yet).
    case "${MSG_MARK_THREADS:- }" in *" $c:"*) lt=${MSG_MARK_THREADS##*" $c:"}; lt=${lt%% *}; [ "$lt" -le "$tr" ] || tr=$lt;; esac
    tread="$tread$c:$tr "
  done
  awk -F' [|] ' -v me="$AGENT" -v owned=" $(msg_owned) " -v last="$(msg_last_read)" -v mode="$1" -v now="$NOW" -v since="$since" -v tread="$tread" '
    FNR == NR { if ($0 ~ /^- [0-9]/ && $5 == "contract" && $6 != "-") latest[$3 "|" $6 "|" $4] = substr($1, 3) + 0; next }
    /^- [0-9]/ {
      n=substr($1, 3) + 0; from=$3; to=$4; sup=""
      if ($5 == "contract" && $6 != "-" && latest[from "|" $6 "|" to] > n) {
        if (mode !~ /^task:/) next
        sup=" · superseded by #" latest[from "|" $6 "|" to]
      }
      nt=split(to, t, ",")
      if (mode ~ /^task:/) { hit=0; for (i=1; i<=nt; i++) if (t[i] == mode) hit=1; if (!hit) next }
      else if (mode == "human") { hit=0; for (i=1; i<=nt; i++) if (t[i] == "human") hit=1; if (!hit) next }
      else {
        mine=0; direct=0; thread=0
        for (i=1; i<=nt; i++) {
          d = (t[i] == "agent:" me) || (t[i] ~ /^task:/ && index(owned, " " substr(t[i], 6) " "))
          direct = direct || d; mine = mine || d || (t[i] == "all" && from != me)
          if (t[i] ~ /^task:/ && (p = index(tread, " " substr(t[i], 6) ":"))) {
            tr = substr(tread, p + length(t[i]) - 3); sub(/ .*/, "", tr)
            if (n > tr + 0 && now - $2 <= 86400 && from != me) thread = 1
          }
        }
        if (!mine || (mode == "unread" && n <= last && !thread)) next
        # The 6-h window is for broadcasts only: what names this identity or its tasks is never too old.
        if (mode == "unread" && $2 < since && !direct) next
      }
      age=int((now - $2) / 60)
      printf "#%d · %dm ago · %s → %s · %s · %s%s\n  %s\n", n, age, from, to, $5, $6, sup, $7
    }' "$TX/$MSG_LOG" "$TX/$MSG_LOG"
}
msg_resolve_targets() {
  # Expands MSG_TO into canonical targets, one per line. "A,B" is a list; impact:ID asks the code map which tasks
  # import the files of ID (uak map impact). Why: related:ID only knows the Depends/Uses edges people wrote; at MLB
  # 27 tasks imported HACK-001's files and a contract change reached them by hand-picked messages.
  case "$MSG_TO" in
    *,*)
      local one= all=$MSG_TO
      for one in $(printf '%s' "$all" | tr ',' ' '); do MSG_TO=$one; msg_resolve_targets; done
      MSG_TO=$all; return 0;;
    impact:*)
      valid_id "${MSG_TO#impact:}" || die "Invalid target: $MSG_TO"
      local imp=
      imp=$(bash "$UAK_BIN/map" impact --tasks --backlog "$BACKLOG" "${MSG_TO#impact:}" 2>&1) ||
        die "impact:${MSG_TO#impact:}: $(printf '%s' "$imp" | sed 's/^map: //' | head -n 1)"
      printf '%s\n' "$imp" | grep -E '^[A-Z][A-Z0-9]*-[0-9]+$' | grep -vx "${MSG_TO#impact:}" | sed 's/^/task:/'
      return 0;;
    all|human) printf '%s\n' "$MSG_TO";;
    related:*)
      valid_id "${MSG_TO#related:}" || die "Invalid target: $MSG_TO"
      msg_related "${MSG_TO#related:}" | sed 's/^/task:/';;
    task:*) valid_id "${MSG_TO#task:}" || die "Invalid ID: $MSG_TO"; printf '%s\n' "$MSG_TO";;
    # A task ID only if it is one; "Ana-1" is an agent (Reap: 4 messages to Ana-N refused as "Invalid ID").
    *) if valid_id "$MSG_TO"; then printf 'task:%s\n' "$MSG_TO"; return 0; fi
      # hack-002 is HACK-002 when that task exists. Why (audit, Oct 2026): it went to a never-seen agent "hack-002".
      local up=; up=$(printf '%s' "$MSG_TO" | tr '[:lower:]' '[:upper:]')
      if valid_id "$up" && { [ -f "$TX/tasks/$up.md" ] || { [ -f "${BACKLOG:-}" ] && grep -Eq "^## $up([[:space:]]|\$)" "$BACKLOG"; }; }; then
        printf 'task:%s\n' "$up"; return 0
      fi
      local name=${MSG_TO#agent:}
      case "$name" in ''|*[!A-Za-z0-9_.-]*) die "Invalid target: use NAME, ID, related:ID, all or human.";; esac
      [ "$name" != "$AGENT" ] || die "Do not message yourself."
      # A human by name reads the human digest, not an agent inbox. Why (audit, Oct 2026): "uak msg victor" went to
      # agent:victor, which victor's digest never shows.
      if msg_seen_all | awk -v n="$name" '$1 == "H" && tolower($2) == tolower(n) { f = 1 } END { exit !f }'; then
        printf 'human\n'
        printf '%s\n' "$name is a human: sent to human (their uak digest)." >> "$TXROOT/msg-note"
        return 0
      fi
      [ ! -f "$TX/meta/retired/$name.md" ] || die "$name is retired (no session). Message its task (ID), its human (human) or all."
      printf 'agent:%s\n' "$name"
      # Offline recipient: the message also goes to its live tasks (whoever takes them over reads it), and the sender
      # is told. Why (MLB hackathon): 26 requests and review offers went to identities that never came back.
      local seen= c= held=
      seen=$(msg_seen "$name")
      if [ $((NOW - seen)) -gt "$(msg_presence)" ] || msg_away "$name"; then
        for c in "$TX"/claims/*.md; do
          [ -f "$c" ] && [ "$(field "$c" Owner)" = "$name" ] || continue
          printf 'task:%s\n' "$(field "$c" ID)"; held="$held $(field "$c" ID)"
        done
        if [ "$seen" -eq 0 ]; then
          # The names that exist, same human first, so a typo or a gone identity (joahan-5) is fixed at once.
          # Never a retired name: messaging it is refused (audit, Oct 2026).
          local known=; known=$(msg_seen_all | awk -v n="$name" -v now="$NOW" -v ret=" $(msg_retired) " 'function h(x) { sub(/-[A-Za-z0-9]+$/, "", x); return x }
            $1 == "H" { hu[$2] = 1 } $1 == "S" { s[$2] = $3 }
            END { for (x in s) if (!(x in hu) && x != "scheduler" && x != "github" && !index(ret, " " x " ")) print (h(x) == h(n) ? 0 : 1), now - s[x], x }' | sort -k1,1n -k2,2n | head -n 6 | awk '{printf "%s%s", (NR > 1 ? ", " : ""), $3}')
          printf '%s\n' "$name has never been seen on claims (a typo?).${known:+ Known: $known.} It waits in its inbox until $name runs." >> "$TXROOT/msg-note"
        elif [ -n "$held" ]; then printf '%s\n' "$name $(msg_away "$name" && printf 'closed its session' || printf 'was last seen %s min ago' $(( (NOW - seen) / 60 ))): also sent to its task$held, so whoever takes it over reads it." >> "$TXROOT/msg-note"
        else printf '%s\n' "$name $(msg_away "$name" && printf 'closed its session' || printf 'was last seen %s min ago' $(( (NOW - seen) / 60 ))) and holds no task: it waits in its inbox. To reach someone working now: uak msg all, a task ID, or human." >> "$TXROOT/msg-note"; fi
      fi;;
  esac
}
msg_mutate() {
  local targets= words= name= rest=
  # An acknowledgment is `uak inbox --ack`, not a message every reader must load (Reap: 11 "Recibido" replies).
  words=$(printf '%s\n' "$MSG_TEXT" | wc -w | tr -d ' ')
  # Refused: a reply that starts like an ack, is short, and carries no SHA, number or path.
  if [ "$MSG_KIND" = reply ] && [ "$words" -le 12 ] && ! printf '%s\n' "$MSG_TEXT" | grep -q '[0-9/]' &&
     printf '%s\n' "$MSG_TEXT" | tr '[:upper:]' '[:lower:]' | grep -Eq '^[[:space:]]*(recibido|recibida|received|ok|okay|entendido|understood|gracias|thanks|thank you|ack|noted|copy|confirmado|confirmed|de acuerdo)([[:space:][:punct:]]|$)'; then
    die "An acknowledgment is not a message: run uak inbox --ack. Reply only with new information (SHA, file, decision)."
  fi
  [ "${#MSG_TEXT}" -le 1200 ] || die "Message over 1200 characters: keep 3 lines; put detail in the PR or a file and send its path."
  # A review asked of NAME about work merged without a review (INTEGRATED, `Unreviewed: yes`): never of its author (the
  # record's Owner) nor of the sender itself, whose ask would end in a verdict review_after_merge refuses (UAK-289).
  # Asking is not reviewing: the verdict keeps UAK-288's own check. Any other kind or task is sent as before.
  if [ "$MSG_KIND" = review ] && [ -n "$MSG_TASK" ]; then
    fv "$TX/tasks/$MSG_TASK.md" State
    if [ "$FV" = INTEGRATED ] && { fv "$TX/tasks/$MSG_TASK.md" Unreviewed; [ "$FV" = yes ]; }; then
      fv "$TX/tasks/$MSG_TASK.md" Owner
      rest="$MSG_TO,"
      while [ -n "$rest" ]; do
        name=${rest%%,*} rest=${rest#*,}; name=${name#agent:}
        if [ "$name" = "$AGENT" ]; then
          UAK_CODE=own-review conflict "$AGENT asks itself to review $MSG_TASK, merged without a review: the reviewer must be another identity than the author and than the one who asks. Ask another reviewer: uak msg NAME --kind review --task $MSG_TASK \"…\""
        fi
        [ "$name" != "$FV" ] || UAK_CODE=own-review conflict "$name is the author of $MSG_TASK (its Owner), merged without a review: the reviewer must be another identity than the author. Ask another reviewer: uak msg NAME --kind review --task $MSG_TASK \"…\""
      done
    fi
  fi
  rm -f "$TXROOT/msg-note"
  targets=$(msg_resolve_targets) || exit $?
  # impact:ID with no importers is an answer, not an error: nobody to tell. Why (MLB hackathon): 3 exit-2 errors
  # for contracts on files no other task imports, and the agent then wondered whether the message went out.
  if [ -z "$targets" ]; then
    case "$MSG_TO" in impact:*) say "OK msg | no live task imports the files of ${MSG_TO#impact:}: no contract needed, nothing sent"; exit 0;; esac
  fi
  [ -n "$targets" ] || die "$MSG_TO has no related tasks (related:ID reads Depends on / Uses contract / Related in TASKS.md; impact:ID reads the code map)."
  targets=$(printf '%s\n' "$targets" | awk '!seen[$0]++')
  MSG_SENT=
  msg_append "$(printf '%s\n' "$targets" | tr '\n' ',' | sed 's/,$//')" "$MSG_KIND" "$MSG_TASK" "$MSG_TEXT"
}
# The one offer of a review after the merge (UAK-289), from integrate_mutate when it records `Unreviewed: yes`: one `review`
# message about $ID to one reviewer, chosen as done chooses one (msg_pick_reviewer: online first, never the record's Owner,
# a human, a retired or an ineligible identity; nor here the identity that records it, which an agent recording work with
# an older approval would be), naming the commit that landed ($1, the record's Task-Tip) and the command that starts the
# review after the merge (UAK-288). Nothing when nobody can be picked (`uak next` offers the task to the
# registered reviewers and to agents waiting on their own review), and nothing when the log already holds this offer for
# $ID (one per task). Every value of the text is checked (an ID, a hex SHA, an identity, a branch name checked by
# integrate): no free text of a record reaches it. Why (decision of 2026-12-03): after UAK-288 a reviewer could review
# work merged without a review, and nobody was told it waits.
msg_offer_after_merge() { # TIP
  local tip=$1 who=
  case "$tip" in ????????????????????????????????????????*) case "$tip" in *[!0-9a-f]*) return 0;; esac;; *) return 0;; esac
  if [ -f "$TX/$MSG_LOG" ] && awk -F' [|] ' -v p="The work of $ID was merged without a review at " \
       '/^- [0-9]/ && $5 == "review" && index($7, p) == 1 { f = 1 } END { exit !f }' "$TX/$MSG_LOG"; then return 0; fi
  who=$(MSG_PICK_EXCLUDE=$AGENT msg_pick_reviewer "$(field "$RECORD" Owner)" "$ID")
  [ -n "$who" ] || return 0
  tip=${tip%"${tip#???????}"}
  msg_append "agent:$who" review "$ID" "The work of $ID was merged without a review at $tip (recorded by $AGENT on $BASE). Review it after the merge: bash .uak/bin/uak review $ID --start prints the diff, then --sha $tip --verdict approve or reject (nothing moves back). /uak-review $ID"
}
# msg_ack_mutate: the only writer of the read mark on claims, inbox/read/NAME.md (UAK-442). Two callers:
#   (no argument)  `uak inbox --ack` when the mark must reach claims now (msg_inbox_run: none of this identity there
#                  yet, the one there written more than 20 minutes ago, this identity away there, or no place for a
#                  mark on this machine): MSG_ACK_UPTO, now. An ack that moves no number writes nothing.
#   carry          from mutate, after a mutation that changed the clone: the mark of this machine goes into this
#                  commit. A thread mark goes to the claim it names while this identity owns it (it was the owner when
#                  it read that thread). The file stays (the push may be refused) until a later write finds nothing
#                  newer in it; a mark that cannot be true is removed before it can come true.
# The mark only goes forward, field by field: the higher Last and the later Updated of the two. Why (the fourth review):
# two clones of one name read in turns; the carry of the first wrote its higher Last with its older Updated over the
# second's, the owner looked offline and a sibling took its live claim 6 minutes after an ack. An Updated more than 5
# minutes ahead of this command's clock is no time (not taken from this machine; on claims it is replaced, as main
# does); one less ahead on this machine counts as now, so `uak away` in the same commit still ends the session.
msg_ack_mutate() {
  local mark="$TX/inbox/read/$AGENT.md" last= at= old= was= c= tr= t= moved=no
  if [ "${1:-}" = carry ]; then
    msg_mark_local && [ -n "$MSG_MARK_FILE" ] && [ -f "$MSG_MARK_FILE" ] || return 0
    if [ "$MSG_MARK_BAD" = yes ]; then
      # Unreadable lines are left for the next ack to rewrite; numbers ahead of the log go now.
      ! grep -q '^Last: [0-9][0-9]*$' "$MSG_MARK_FILE" 2>/dev/null || rm -f "$MSG_MARK_FILE" 2>/dev/null || :
      return 0
    fi
    last=$MSG_MARK_LAST at=$MSG_MARK_AT
    [ "$at" -le $((NOW + 300)) ] || at=0
    [ "$at" -le "$NOW" ] || at=$NOW
    for t in $MSG_MARK_THREADS; do
      c="$TX/claims/${t%%:*}.md"
      [ -f "$c" ] && [ "$(field "$c" Owner)" = "$AGENT" ] || continue
      tr=$(field "$c" Thread-Read); case "$tr" in ''|*[!0-9]*) continue;; esac
      [ "$tr" -ge "${t##*:}" ] || { put "$c" Thread-Read "${t##*:}"; moved=yes; }
    done
  else
    last=$MSG_ACK_UPTO at=$NOW
    for c in "$TX"/claims/*.md; do
      [ -f "$c" ] && [ "$(field "$c" Owner)" = "$AGENT" ] || continue
      tr=$(field "$c" Thread-Read); case "$tr" in ''|*[!0-9]*) continue;; esac
      [ "$tr" -ge "$last" ] || { put "$c" Thread-Read "$last"; moved=yes; }
    done
  fi
  old=$(field "$mark" Last); case "$old" in ''|*[!0-9]*|????????????*) old=0;; *) old=$((10#$old));; esac
  was=$(field "$mark" Updated); case "$was" in ''|*[!0-9]*|????????????*) was=0;; *) was=$((10#$was));; esac
  [ "$was" -le $((NOW + 300)) ] || was=0
  # An ack compares with the number on claims, not this machine's: --all with nothing unread publishes a newer mark
  # kept here, and writes nothing when claims has it.
  [ "${1:-}" = carry ] || [ "$last" -gt "$old" ] || [ "$moved" = yes ] || return 0
  [ "$last" -ge "$old" ] || last=$old
  [ "$at" -ge "$was" ] || at=$was
  [ "$at" -gt 0 ] || at=$NOW
  # A carry never brings back an identity that said `uak away` (the clone as this command left it: one that records
  # presence, such as heartbeat, did bring it back): Updated stays as claims has it. Why (the fifth review): two
  # machines of one name, clocks 45 s apart; a kept mark went past Session-Ended and held the claim for an hour.
  [ "${1:-}" != carry ] || [ "$at" -eq "$was" ] || ! msg_away "$AGENT" || at=$was
  if [ "$last" -ne "$old" ] || [ "$at" -ne "$was" ]; then
    mkdir -p "$TX/inbox/read"
    printf 'Agent: %s\nLast: %s\nUpdated: %s\n' "$AGENT" "$last" "$at" > "$mark"
    moved=yes
  fi
  [ "${1:-}" != carry ] || [ "$moved" = yes ] || rm -f "$MSG_MARK_FILE" 2>/dev/null || :   # a folder that cannot be written keeps it: older, never read first
}
msg_inbox_run() {
  local out= count= ref= age= c= tr= lt= new= threads= changed=no current= hb= root= ok= nl= at= line= publish=yes
  # Amend of 2026-12-22 (after the first review): the mark on claims is also how OTHERS see this identity (presence,
  # the handover of a claim after 1 h offline, the pointer another clone of the identity reads). An ack is written to
  # claims when the mark there is older than this many seconds; an agent that reads all day costs three commits an hour.
  # Also when claims says it is away (msg_away), whatever the age: a sibling takes the claim of an identity that is away
  # at once (handover_mutate), and an ack is how a session that comes back shows itself (after the second review).
  local MSG_MARK_PUBLISH_SECONDS=1200
  ATTEMPT=read   # "read" does not clash with a transaction's try-N
  # UAK-442: a read. The fetch runs where its failure can be caught (fresh_state exits on it): a silent probe in a
  # subshell (UAK_PROBE keeps its error out of the black box and of --json) that hands back, on one stream, what
  # fresh_state set; a probe that moved to the temp dir inside .git (a sandbox) and then failed removes that dir.
  # With no remote in reach the inbox is answered from the claims this clone fetched last, and says so; any other
  # failure is fresh_state's own, said by itself in a second run. An --ack acknowledges nothing there (amend after the
  # third review: a mark kept offline was never published by the next ack, which found nothing unread, and a sibling
  # took a live claim 210 s after it): it shows the messages and fails with fresh_state's words and exit code.
  root=${TXROOT:-}
  hb=$( ( UAK_PROBE=1; ok=no
          trap '[ "$ok" = yes ] || [ "${TXROOT:-}" = "$root" ] || rm -rf "${TXROOT:-}"' EXIT
          fresh_state; ok=yes
          printf 'UAK-INBOX-TX\n%s\n%s\n%s\n%s\n%s\nend\n' "${TX:-}" "${HAS_REMOTE:-}" "${TXROOT:-}" "${TMP_BASE:-}" "${UAK_TMP_FALLBACK:-}" ) 2>&1 )
  nl=$'\n'
  case "$hb" in
    *"UAK-INBOX-TX$nl"*"${nl}end")
      [ -z "${hb%%UAK-INBOX-TX*}" ] || printf '%s' "${hb%%UAK-INBOX-TX*}" >&2
      hb=${hb#*"UAK-INBOX-TX$nl"}
      TX=${hb%%"$nl"*}; hb=${hb#*"$nl"}; HAS_REMOTE=${hb%%"$nl"*}; hb=${hb#*"$nl"}
      TXROOT=${hb%%"$nl"*}; hb=${hb#*"$nl"}; TMP_BASE=${hb%%"$nl"*}; hb=${hb#*"$nl"}
      [ "$hb" = end ] || UAK_TMP_FALLBACK=${hb%"${nl}end"};;
    *)
      [ -d "${TXROOT:-}" ] || init_temp
      case "$hb" in *"Remote unreachable"*) ref=$(git -C "$ROOT" rev-parse -q --verify "refs/remotes/$REMOTE/claims^{commit}" 2>/dev/null) || ref=;; esac
      if [ -n "$ref" ] && rm -rf "$TXROOT/try-read" && mkdir -p "$TXROOT/try-read" &&
         git -C "$ROOT" archive --format=tar "$ref" 2>/dev/null | (cd "$TXROOT/try-read" && tar -xf -) 2>/dev/null &&
         [ -f "$TXROOT/try-read/$MSG_LOG" ]; then
        TX="$TXROOT/try-read"; HAS_REMOTE=yes
        age=$(git -C "$ROOT" log -1 --format=%ct "$ref" 2>/dev/null); case "$age" in ''|*[!0-9]*) age=$NOW;; esac
        age=$(( (NOW - age) / 60 )); [ "$age" -ge 0 ] || age=0
        say "NOTE: the remote is unreachable: this inbox is this clone's last fetch of claims (its newest commit is $age min old). Newer messages are not here; nothing was sent." >&2
        if [ "$MSG_ACK" = yes ]; then
          [ "$MSG_MODE" != peek ] || MSG_MODE=unread
          out=$(msg_select "$MSG_MODE"); say "INBOX, from the last fetch"; say "${out:-  no messages}"
          UAK_CODE=remote-unreachable gitfail "${hb#*GIT_ERROR: }${nl}These messages are NOT marked as read: run uak inbox --ack again when the remote answers."
        fi
      else
        rm -rf "$TXROOT/try-read"; fresh_state
      fi;;
  esac
  case "$MSG_MODE" in
    task:*) out=$(msg_select "$MSG_MODE"); say "INBOX ${MSG_MODE#task:} (full thread)"; say "${out:-  no messages}"; return 0;;
    human) out=$(msg_select human); say "INBOX humans"; say "${out:-  no messages}"; return 0;;
  esac
  out=$(msg_select "$MSG_MODE")
  count=$(printf '%s\n' "$out" | grep -c '^#' || true)
  if [ "$MSG_MODE" = peek ]; then
    out=$(msg_select unread); count=$(printf '%s\n' "$out" | grep -c '^#' || true)
    [ "$count" -gt 0 ] || return 0
  fi
  if [ "$count" -eq 0 ]; then say "INBOX $AGENT: no new messages"; return 0; fi
  # Unread but already shown to this session: one line, not the same messages again (Reap: 295 inbox calls).
  if [ "$MSG_MODE" = unread ] && [ "$MSG_ACK" = no ] && [ "${FULL:-no}" != yes ] && [ "${UAK_DEDUPE:-on}" != off ]; then
    local gp= gd= ids=
    gp=$(session_key); gd=$(git -C "$ROOT" rev-parse --absolute-git-dir 2>/dev/null) || gd=
    ids=$(printf '%s\n' "$out" | sed -n 's/^#\([0-9][0-9]*\) .*/\1/p' | tr '\n' ' ')
    case "$gp" in ''|*[!0-9]*) gp=;; esac
    if [ -n "$gp" ] && [ -n "$gd" ]; then
      if [ "$(cat "$gd/uak-seen.inbox" 2>/dev/null)" = "$gp $ids" ]; then
        say "INBOX $AGENT: $count unread already shown this session (#${ids%% *}..). Handle them, then uak inbox --ack. --full reprints."
        return 0
      fi
      printf '%s %s\n' "$gp" "$ids" > "$gd/uak-seen.inbox" 2>/dev/null || true
    fi
  fi
  # At most 15 messages per call, and --ack covers only those: the rest come with the next call. Why (audit, Oct
  # 2026): the output cap hides the middle of a long inbox, and --ack then acked messages nobody had seen.
  local more=0 cap=${UAK_INBOX_MAX:-15}
  if [ "$MSG_MODE" != all ] && [ "$count" -gt "$cap" ]; then
    more=$((count - cap))
    out=$(printf '%s\n' "$out" | awk -v cap="$cap" '/^#[0-9]/ { k++ } k <= cap')
  fi
  say "INBOX $AGENT: $count message(s)$([ "$MSG_MODE" = all ] || printf ' unread')$([ "$more" -eq 0 ] || printf '; the first %s here' "$cap")"
  say "$out"
  [ "$more" -eq 0 ] || say "(+$more more: handle these, uak inbox --ack, then uak inbox again)"
  if [ "$MSG_MODE" = peek ] || [ "$MSG_ACK" = no ]; then
    say "Handle request/reject/contract/approve first; reply with uak msg NAME --kind reply TEXT; then uak inbox --ack."
    return 0
  fi
  MSG_ACK_UPTO=$(printf '%s\n' "$out" | sed -n 's/^#\([0-9][0-9]*\) .*/\1/p' | sort -n | tail -n 1)
  # UAK-442: where the mark goes, the whole rule. It stays on this machine (msg_mark_local) and reaches claims with this
  # identity's next write, no commit and no push, only when claims, read in this same command, holds a mark of this
  # identity written at most MSG_MARK_PUBLISH_SECONDS ago by the kit's clock (an Updated that is no number, or ahead of
  # the clock, counts as old) and does not say the identity is away. Otherwise (or when no mark can be kept here) it
  # goes to claims as it used to, in one transaction. With no mark there, its other clones would take it for a new
  # identity.
  if [ -f "$TX/inbox/read/$AGENT.md" ]; then
    { while IFS= read -r -n 201 line || [ -n "$line" ]; do
      line=${line%$'\r'}
      case "$line" in "Updated: "*) at=${line#Updated: };; esac
    done < "$TX/inbox/read/$AGENT.md"; } 2>/dev/null
    case "$at" in ''|*[!0-9]*|????????????*) ;; *) at=$((10#$at)); [ "$at" -gt "$NOW" ] || [ $((NOW - at)) -gt "$MSG_MARK_PUBLISH_SECONDS" ] || msg_away "$AGENT" || publish=no;; esac
  fi
  # The local mark: per claim of this identity, its thread is read up to the same number. Written whole beside the file,
  # then one mv.
  if [ "$publish" = no ] && msg_mark_local && [ ! -d "$MSG_MARK_FILE" ] && mkdir -p "${MSG_MARK_FILE%/*}" 2>/dev/null; then
    new=$MSG_MARK_LAST threads=
    [ "$MSG_ACK_UPTO" -le "$new" ] || { new=$MSG_ACK_UPTO; changed=yes; }
    for c in "$TX"/claims/*.md; do
      [ -f "$c" ] && [ "$(field "$c" Owner)" = "$AGENT" ] || continue
      tr=$(field "$c" Thread-Read); case "$tr" in ''|*[!0-9]*) continue;; esac
      c=$(field "$c" ID); case "$c" in ''|*[!A-Za-z0-9-]*) continue;; esac
      lt=0; case "$MSG_MARK_THREADS" in *" $c:"*) lt=${MSG_MARK_THREADS##*" $c:"}; lt=${lt%% *};; esac
      [ "$lt" -gt "$tr" ] || lt=0
      [ "$lt" -ge "$MSG_ACK_UPTO" ] || [ "$tr" -ge "$MSG_ACK_UPTO" ] || { lt=$MSG_ACK_UPTO; changed=yes; }
      [ "$lt" -eq 0 ] || threads="${threads}Thread: $c $lt$nl"
    done
    current=$(field "$TX/inbox/read/$AGENT.md" Last); case "$current" in ''|*[!0-9]*) current=0;; esac
    [ "$new" -gt "$current" ] || [ -n "$threads" ] || changed=no
    if [ "$changed" = yes ]; then
      if { printf 'Agent: %s\nLast: %s\nUpdated: %s\n%s' "$AGENT" "$new" "$NOW" "$threads" > "$MSG_MARK_FILE.$$"; } 2>/dev/null &&
         mv -f "$MSG_MARK_FILE.$$" "$MSG_MARK_FILE" 2>/dev/null; then :
      else rm -f "$MSG_MARK_FILE.$$" 2>/dev/null; QUIET=yes; transaction; QUIET=no; fi
    fi
  else
    QUIET=yes; transaction; QUIET=no
  fi
  say "INBOX_ACK up to #$MSG_ACK_UPTO"
}
# msg_contract_where: a contract that cites a commit not yet on $REMOTE/$BASE gets where to read it, appended to
# MSG_TEXT: "SHA is on REMOTE/BRANCH: git show REMOTE/BRANCH:PATH" (PATH: the first path of the text in that commit).
# A SHA on no branch of the remote is a note to the sender. Read before the transaction (local refs, no fetch).
# Why (QA round C, 2026-11-14): "contract/ + docs/API.md at 21b950c" named a commit on an unmerged feature branch;
# the consumer searched main, found nothing and built against its own guess.
MSG_WHERE_NOTE=
msg_contract_where() {
  local w= full= br= p= path= add= bref=refs/remotes/$REMOTE/$BASE
  git -C "$ROOT" rev-parse -q --verify "$bref" >/dev/null 2>&1 || bref=refs/heads/$BASE
  for w in $(printf '%s\n' "$MSG_TEXT" | tr -c 'A-Za-z0-9\n' ' ' | tr ' ' '\n' | grep -E '^[0-9a-f]{7,40}$' | grep '[0-9]' | awk '!seen[$0]++' | head -n 3); do
    full=$(git -C "$ROOT" rev-parse -q --verify "$w^{commit}" 2>/dev/null) || continue
    ! git -C "$ROOT" merge-base --is-ancestor "$full" "$bref" 2>/dev/null || continue
    br=$(git -C "$ROOT" for-each-ref --contains "$full" --format='%(refname)' "refs/remotes/$REMOTE/" 2>/dev/null |
      sed "s#^refs/remotes/##" | grep -v -e '/HEAD$' -e "^$REMOTE/claims\$" | head -n 1)
    if [ -z "$br" ]; then
      MSG_WHERE_NOTE="$MSG_WHERE_NOTE$w is on no branch of $REMOTE: push it, or the consumer cannot read it.
"
      continue
    fi
    path=
    for p in $(printf '%s\n' "$MSG_TEXT" | tr -c 'A-Za-z0-9_./\n-' ' ' | tr ' ' '\n' | grep -E '[./]' | grep -E '^[A-Za-z0-9_.][A-Za-z0-9_./-]*$' | grep -v '^\.*$'); do
      git -C "$ROOT" cat-file -e "$full:${p%/}" 2>/dev/null || continue
      path=${p%/}; break
    done
    add="$add · $w is on $br (not on $BASE yet): git show $br:${path:-PATH}"
  done
  # The pointer never pushes a message over the 1200-character limit: then it is a note to the sender instead.
  if [ -n "$add" ] && [ $(( ${#MSG_TEXT} + ${#add} )) -gt 1200 ]; then
    MSG_WHERE_NOTE="${MSG_WHERE_NOTE}the message is too long to add where the commit is:${add# ·}
"
    return 0
  fi
  MSG_TEXT="$MSG_TEXT$add"
}
# msg: one transaction, then the sent line and its notes (an offline target, a likely typo).
msg_run() {
  [ "$MSG_KIND" != contract ] || msg_contract_where
  QUIET=yes; transaction; say "OK msg $MSG_SENT"
  [ ! -s "$TXROOT/msg-note" ] || sed 's/^/NOTE: /' "$TXROOT/msg-note" | awk '!seen[$0]++'
  [ -z "$MSG_WHERE_NOTE" ] || printf '%s' "$MSG_WHERE_NOTE" | sed 's/^/NOTE: /'
}
