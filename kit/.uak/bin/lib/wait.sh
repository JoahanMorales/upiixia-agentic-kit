# wait: one call that returns when something happens on claims, instead of polling.
# Sourced by .uak/bin/uak (docs/ARCHITECTURE.md: where to change what). Bash 3.2+, POSIX tools.

# One call that blocks until something happens on claims, instead of an agent polling status/inbox.
# A cheap `git ls-remote` every WAIT_EVERY s (0.4 s with SSH reuse); claims are read only when their tip moves.
# Why (MLB hackathon): 225 `status` and 172 `inbox` calls, most of them an agent checking whether its review,
# a dependency or a reply had arrived; every call re-sends its output into the agent's context.
#   approve     your REVIEW task (or ID): exit 0 on approve or INTEGRATED, 3 on reject
#   integrated  ID becomes INTEGRATED (a dependency): exit 0
#   message     a new unread message for you: printed, exit 0
#   free PATH#NAME  no live claim of another identity holds that region (or path) any more: exit 0 (UAK-204); the holder
#               is told once that you wait for it
# Timeout (default 540 s, under a 10-min tool limit): WAIT_TIMEOUT, exit 4. Rerun to keep waiting.
# Live claims of other identities that overlap $TXROOT/wait-free: none = free (return 0). Each holder gets one message
# that this identity waits for that region, never a second one for the same wait (the log is read first).
wait_free_holders() {
  local c owner hid free=0
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] || continue
    owner=$(field "$c" Owner); [ "$owner" != "$AGENT" ] || continue
    normalize_paths "$(field "$c" Paths)" > "$TXROOT/wait-held" 2>/dev/null || continue
    overlaps "$TXROOT/wait-free" "$TXROOT/wait-held" || continue
    free=1; hid=$(field "$c" ID)
    say "HELD $WAIT_REGION by $hid ($owner)"
    if ! awk -F' [|] ' -v me="$AGENT" -v to="$owner" -v t="waits for $WAIT_REGION" '$3 == me && ($4 == to || $4 == "agent:" to) && index($7, t) { f = 1 } END { exit !f }' "$TX/$MSG_LOG" 2>/dev/null; then
      # Its own transaction directories (try-1, try-2; the wait reads try-wait-N): a second holder in the same wait must not find the first one's.
      ( rm -rf "$TXROOT"/try-[0-9]* 2>/dev/null; CMD=msg MSG_TO=$owner MSG_KIND=info MSG_TASK=$hid MSG_TEXT="$AGENT waits for $WAIT_REGION, which $hid holds; it claims as soon as you release or merge. Nothing to answer."
        QUIET=yes; transaction ) > /dev/null 2>&1 || say "NOTE: $owner could not be told that you wait (the claims branch was busy); the wait goes on."
    fi
  done
  return "$free"
}
wait_run() {
  local deadline last= tip n=0 rv st c left
  deadline=$(( $(date +%s) + WAIT_TIMEOUT ))
  # A word after the ID is what --for free waits for (the parser keeps it); with any other --for it is the old error.
  [ -z "$WAIT_REGION" ] || [ "$WAIT_FOR" = free ] || { opt=$WAIT_REGION; unexpected_arg; }
  if [ "$WAIT_FOR" = approve ] && [ -z "$ID" ]; then
    ATTEMPT=wait-0; fresh_state
    for c in "$TX"/claims/*.md; do
      [ -f "$c" ] && [ "$(field "$c" Owner)" = "$AGENT" ] && [ "$(field "$c" State)" = REVIEW ] && { ID=$(field "$c" ID); break; }
    done
    [ -n "$ID" ] || die "wait --for approve: you have no task in REVIEW; name one: uak wait ID --for approve"
  fi
  [ "$WAIT_FOR" = message ] || [ "$WAIT_FOR" = free ] || [ -n "$ID" ] || die "wait --for $WAIT_FOR needs an ID."
  if [ "$WAIT_FOR" = free ]; then
    [ -n "$WAIT_REGION" ] || die "wait --for free needs what to wait for: uak wait [ID] --for free PATH#NAME"
    normalize_paths "$WAIT_REGION" > "$TXROOT/wait-free" && [ -s "$TXROOT/wait-free" ] || die "wait --for free: $WAIT_REGION is not a path or a region (PATH#NAME)."
  fi
  say "WAITING ${ID:+$ID }for $WAIT_FOR${WAIT_REGION:+ $WAIT_REGION} (up to $WAIT_TIMEOUT s; checks every $WAIT_EVERY s)"
  local wait_base= wait_rc0= wait_new
  # Unread messages from before the wait are answered now, not by waiting.
  if [ "$WAIT_FOR" = message ]; then
    ATTEMPT=wait-0; fresh_state
    wait_base=$(awk '/^- [0-9]/ { n = $2 + 0; if (n > m) m = n } END { print m + 0 }' "$TX/$MSG_LOG" 2>/dev/null || echo 0)
    # The reviewable work already waiting is not news: only a task that enters REVIEW after this point wakes the wait.
    wait_rc0=; [ ! -f "$TX/roles/reviewers/$AGENT.md" ] || { coord_review_candidate; wait_rc0=$coord_rc; }
    c=$(msg_select unread | grep -c '^#' || true)
    [ "${c:-0}" -eq 0 ] || say "($c unread from before this wait: uak inbox shows them; the wait returns only for new ones.)"
  fi
  while :; do
    tip=$(git -C "$ROOT" ls-remote "$REMOTE" refs/heads/claims 2>/dev/null | awk '{print $1; exit}')
    if [ -n "$tip" ] && [ "$tip" != "$last" ]; then
      last=$tip; n=$((n + 1)); ATTEMPT="wait-$n"; [ -n "${UAK_NOW:-}" ] || NOW=$(date +%s)
      fresh_state
      case "$WAIT_FOR" in
        approve)
          st=$(field "$TX/tasks/$ID.md" State); rv="$TX/reviews/$ID.md"
          if [ "$st" = INTEGRATED ]; then say "INTEGRATED $ID ($(field "$TX/tasks/$ID.md" Merge-Commit | cut -c 1-7))"; return 0; fi
          if [ -f "$rv" ] && [ "$(field "$rv" SHA)" = "$(field "$TX/tasks/$ID.md" Task-Tip)" ]; then
            case "$(field "$rv" Verdict)" in
              approve) say "APPROVED $ID by $(field "$rv" Reviewer) on $(field "$rv" SHA | cut -c 1-7). Next: bash .uak/bin/uak merge $ID"; return 0;;
              reject) say "REJECTED $ID by $(field "$rv" Reviewer) on $(field "$rv" SHA | cut -c 1-7). Read it: bash .uak/bin/uak inbox --task $ID"; return 3;;
            esac
          fi;;
        free)
          if wait_free_holders; then say "FREE $WAIT_REGION: no live claim holds it now. Claim your task again (uak claim ID ...)."; return 0; fi;;
        integrated)
          st=$(field "$TX/tasks/$ID.md" State)
          if [ "$st" = INTEGRATED ]; then say "INTEGRATED $ID ($(field "$TX/tasks/$ID.md" Merge-Commit | cut -c 1-7)). git fetch origin && git merge --no-edit origin/$BASE"; return 0; fi;;
        message)
          # Only what arrives after the wait started. Why (audit, Oct 2026): 15 unread messages already shown made
          # every wait return in a second, and the agent polled.
          [ -n "$wait_base" ] || wait_base=$(awk '/^- [0-9]/ { n = $2 + 0; if (n > m) m = n } END { print m + 0 }' "$TX/$MSG_LOG" 2>/dev/null || echo 0)
          c=$(msg_select unread | awk -v b="${wait_base:-0}" '/^#[0-9]/ { n = substr($1, 2) + 0; keep = n > b } keep')
          if [ -n "$c" ]; then say "NEW for $AGENT:"; say "$c"; say "Handle them, then uak inbox --ack."; return 0; fi
          # A registered reviewer also wakes when a task it may review enters REVIEW, whoever was asked (UAK-038, DevDay).
          if [ -f "$TX/roles/reviewers/$AGENT.md" ] && [ ! -f "$TX/meta/retired/$AGENT.md" ]; then
            coord_review_candidate
            if [ -n "$coord_rc" ] && [ "$coord_rc" != "$wait_rc0" ]; then
              say "REVIEW waiting: ${coord_rc#* } of ${coord_rc%% *}: /uak-review ${coord_rc%% *}"; return 0
            fi
          fi;;
      esac
    fi
    left=$((deadline - $(date +%s)))
    [ "$left" -gt 0 ] || { say "WAIT_TIMEOUT ${ID:+$ID }$WAIT_FOR after $WAIT_TIMEOUT s: nothing yet. Do other work, or run the same wait again."; return 4; }
    # Never past the deadline: --timeout 3 used to sleep the whole 15 s check interval.
    [ "$left" -ge "$WAIT_EVERY" ] || { sleep "$left"; continue; }
    sleep "$WAIT_EVERY"
  done
}
