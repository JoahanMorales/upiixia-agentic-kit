# The claims transaction: a fresh shallow clone of the claims branch, one mutation, a secret check, a commit, a push;
# a rejected push retries on the new tip. Record and worklog helpers every mutation uses.
# Sourced by .uak/bin/uak (docs/ARCHITECTURE.md: where to change what). Bash 3.2+, POSIX tools.

init_temp() {
  TMP_BASE=$(cd "${TMPDIR:-/tmp}" && pwd -P) || gitfail "Cannot open TMPDIR."
  TXROOT=$(mktemp -d "$TMP_BASE/hack.XXXXXX") || gitfail "Cannot create temp dir."
}
remote_setup() {
  REMOTE_URL=$(git -C "$ROOT" config --get "remote.$REMOTE.url") ||
    UAK_CODE=no-remote gitfail "Missing remote $REMOTE in $ROOT$(r=$(git -C "$ROOT" remote 2>/dev/null | tr '\n' ' '); [ -z "$r" ] || printf ' (its remotes: %s)' "${r% }"). Run uak from the team checkout or one of its worktrees (a copy or a fresh clone without origin has no claims), or set UAK_REMOTE. Offline claims are not allowed."
  # A relative remote is relative to the main checkout, not to this worktree.
  case "$REMOTE_URL" in /*|[A-Za-z]:*|*://*|*@*:*) ;; *)
    main_dir=$(cd "$ROOT" && cd "$(git rev-parse --git-common-dir)/.." 2>/dev/null && pwd -P) || main_dir=$ROOT
    REMOTE_URL="$main_dir/$REMOTE_URL";; esac
  USER_NAME=$(git -C "$ROOT" config user.name 2>/dev/null || true)
  USER_EMAIL=$(git -C "$ROOT" config user.email 2>/dev/null || true)
  [ -n "$USER_NAME" ] || USER_NAME=${AGENT:-uak}
  [ -n "$USER_EMAIL" ] || USER_EMAIL=uak@localhost
}
tx_plain_tree() {
  # tx_plain_tree DIR COMMIT: 0 when every entry of the commit is a plain file in plain folders (100644, 100755; a folder is
  # walked, never listed). 1: TX_ODD is the first other entry as git ls-tree prints it (MODE TYPE SHA<tab>NAME, a name with
  # a control character, a quote, a backslash or a byte over 127 in C quotes: always one printable line), TX_ODD_N how many
  # there are. 2: git could not list the commit. One git process and no other on a plain branch, whatever its size: no name
  # holds a newline there, so what follows one is a mode, and the patterns are every way not to begin 100644 or 100755.
  local pt_out= nl=$'\n'
  TX_ODD= TX_ODD_N=0
  pt_out=$(git -C "$1" -c core.quotePath=true ls-tree -r "$2" 2>/dev/null) || return 2
  case "$nl$pt_out" in
    *"$nl"[!1]*|*"$nl"1[!0]*|*"$nl"10[!0]*|*"$nl"100[!67]*|*"$nl"1006[!4]*|*"$nl"10064[!4]*|*"$nl"1007[!5]*|*"$nl"10075[!5]*) ;;
    *) return 0;;
  esac
  pt_out=$(printf '%s\n' "$pt_out" | awk '$1 != "100644" && $1 != "100755" { if (!n++) first = $0 } END { print n + 0 " " first }')
  TX_ODD_N=${pt_out%% *}; TX_ODD=${pt_out#* }
  return 1
}
fresh_state() {
  TX="$TXROOT/try-$ATTEMPT"
  mkdir "$TX" || gitfail "Cannot create transaction."
  # Windows (antivirus, OneDrive, indexers) can lock a just-created directory for a moment: 3 tries, and the
  # real cause in the message. Why (MLB hackathon): 6 "git init failed." from Cursor on Windows, cause unknown.
  init_try=0
  until git -C "$TX" init -q 2> "$TXROOT/init-error"; do
    init_try=$((init_try + 1))
    # A sandbox that forbids git in the system temp dir (Codex on macOS: "Operation not permitted" in /var/folders)
    # gets a temp dir inside the repo's own .git. Why (MLB hackathon): 12 tick/next/status/inbox calls failed this way.
    if [ "$init_try" -ge 2 ] && [ -z "${UAK_TMP_FALLBACK:-}" ] && grep -Eqi 'not permitted|permission denied|read-only' "$TXROOT/init-error"; then
      UAK_TMP_FALLBACK="$(git -C "$ROOT" rev-parse --absolute-git-dir 2>/dev/null)/uak-tmp"
      if mkdir -p "$UAK_TMP_FALLBACK" 2>/dev/null && fb_root=$(mktemp -d "$UAK_TMP_FALLBACK/hack.XXXXXX" 2>/dev/null); then
        case "$TXROOT" in "$TMP_BASE"/hack.??????) rm -rf "$TXROOT";; esac
        TMP_BASE=$(cd "$UAK_TMP_FALLBACK" && pwd -P); TXROOT=$(cd "$fb_root" && pwd -P); TX="$TXROOT/try-$ATTEMPT"
        mkdir "$TX" || gitfail "Cannot create transaction."; init_try=0; continue
      fi
    fi
    [ "$init_try" -lt 3 ] || gitfail "git init failed in $TX: $(head -n 1 "$TXROOT/init-error"). Check TMPDIR (now ${TMPDIR:-/tmp}) is writable, or set TMPDIR to another folder."
    sleep "$init_try"; rm -rf "$TX"; mkdir "$TX" || gitfail "Cannot create transaction."
  done
  git -C "$TX" config user.name "$USER_NAME"
  git -C "$TX" config user.email "$USER_EMAIL"
  # Claims files are data read line by line: never CRLF. Git for Windows defaults to core.autocrlf=true, and every
  # field then ended in \r ("Presence-Seconds must be an integer" on the second command).
  git -C "$TX" config core.autocrlf false; git -C "$TX" config core.eol lf
  # No tags (UAK-495), whatever the person's git config asks for: --no-tags at each fetch here, and for the later fetch of
  # the base (coord_init) the clone's own config, by this option. One case keeps git's rule for that later fetch:
  # --integrated COMMIT (done, integrate) may name a tag of the base, which comes with it.
  local tags=--no-tags
  [ -z "${MERGE_COMMIT:-}" ] || tags=
  git -C "$TX" remote add $tags origin "$REMOTE_URL" 2> "$TXROOT/remote-error" || gitfail "Invalid remote $REMOTE ($REMOTE_URL): $(head -n 1 "$TXROOT/remote-error")"
  # One fetch brings claims and the base's config (PROJECT.md, TASKS.md) together: one network round trip instead
  # of three (ls-remote, fetch claims, fetch config). done/integrate/merge prove ancestry on the base, so they
  # fetch it whole later (coord_init). Wi-Fi at events drops for seconds: 3 tries (Reap: 8 "Remote unreachable").
  local refs="+refs/heads/claims:refs/uak/claims"
  local odd= odd_name= odd_what= odd_more= odd_fix=
  case "$CMD" in done|integrate|merge) ;; *) refs="$refs +refs/heads/$BASE:refs/uak/config";; esac
  net_try=0 HAS_REMOTE=yes
  until LC_ALL=C git -C "$TX" fetch -q --no-tags --depth 2 origin $refs 2> "$TXROOT/git-error"; do
    if grep -qi "couldn't find remote ref refs/heads/claims" "$TXROOT/git-error"; then
      HAS_REMOTE=no
      case "$CMD" in done|integrate|merge) break;; esac
      LC_ALL=C git -C "$TX" fetch -q --no-tags --depth 2 origin "+refs/heads/$BASE:refs/uak/config" 2> "$TXROOT/git-error" && break
    fi
    net_try=$((net_try + 1)); [ "$net_try" -lt 3 ] || {
      # What git said decides the extra lines (lib/net.sh); words it does not know leave the message as it was.
      net_hint=; ! type net_unreachable_hint >/dev/null 2>&1 || net_hint=$(net_unreachable_hint "$TXROOT/git-error" "$REMOTE_URL")
      UAK_CODE=remote-unreachable gitfail "Remote unreachable (3 tries). $(head -n 1 "$TXROOT/git-error")${net_hint:+$'\n'$net_hint}"
    }
    sleep $((net_try * 2))
  done
  if [ "$HAS_REMOTE" = yes ]; then
    # HEAD^ (depth 2) is enough for the append-only lint; the full claims history (600+ commits at Reap) is not.
    # UAK-495: a writer stops here when claims holds a link or a submodule: what it writes, moves and removes in $TX would
    # go through it. The commit looked at is the one checked out, and every retry looks again. A command that only reads
    # goes on (the branch stays readable while a person repairs it). core.symlinks=false: no link of the branch is ever
    # made on this disk, it is a text file with the name it points at, so a reader reads nothing behind it either.
    # A link with a name git checks out nowhere (.git, .gitmodules, ..) stops a reader's checkout too: then it is told the same.
    case "$CMD:$ATTEMPT" in
      status:*|next:*|digest:*|lint:*|wait:*|recall:*|inbox:read)
        git -C "$TX" -c core.symlinks=false checkout -q -b claims refs/uak/claims 2> "$TXROOT/checkout-error" && odd=read;;
    esac
    if [ "$odd" != read ]; then
      tx_plain_tree "$TX" refs/uak/claims || odd=$?
      [ "$odd" != 2 ] || gitfail "Could not list the files of the claims branch in $TX. Nothing was written there; run the command again."
      if [ "$odd" = 1 ]; then
        odd_name=${TX_ODD#*$'\t'}
        case "$TX_ODD" in 120000*) odd_what='a symbolic link';; 160000*) odd_what='a submodule';; *) odd_what="an entry of mode ${TX_ODD%% *}";; esac
        # git's C quotes are what $'…' reads in bash and zsh; only the single quote needs its backslash.
        case "$odd_name" in
          *[!A-Za-z0-9._/-]*) odd_name=${odd_name#\"}; odd_name=${odd_name%\"}; odd_name="\$'$(printf '%s' "$odd_name" | sed "s/'/\\\\'/g")'";;
        esac
        # The same text for every branch: it lists the entries itself, by mode, so no name of the branch is ever shell text.
        # ls-tree quotes a name as fast-import reads it, one per line; fast-import takes names no index does (.git, ..). With no
        # such entry awk writes nothing, so there is no commit and the push has nothing to send. Never a forced push.
        odd_fix="git fetch -q --no-tags $REMOTE +refs/heads/claims:refs/uak/repair && git ls-tree -r --full-tree refs/uak/repair | WHO=\"\$(git var GIT_COMMITTER_IDENT)\" awk '"
        odd_fix="$odd_fix"'$1 != "100644" && $1 != "100755" { if (n++ == 0) printf "commit refs/uak/repair\ncommitter %s\ndata <<.\nclaims: keep plain files only\n.\nfrom refs/uak/repair^0\n", ENVIRON["WHO"]; sub(/^[^\t]*\t/, "D "); print }'
        odd_fix="$odd_fix' | git fast-import --quiet && UAK_DIRECT_MAIN=1 git push $REMOTE refs/uak/repair:refs/heads/claims"
        [ "$TX_ODD_N" -eq 1 ] || odd_more=" (and $((TX_ODD_N - 1)) more)"
        conflict "the claims branch holds $odd_what at $odd_name$odd_more: uak writes only through plain files and folders, so nothing was written there. A person, not an agent, looks at the branch and then takes every such entry off it, in one commit, with this line in a checkout: $odd_fix"
      fi
      git -C "$TX" -c core.symlinks=false checkout -q -b claims refs/uak/claims || gitfail "checkout claims failed."
    fi
  else
    git -C "$TX" checkout -q --orphan claims || gitfail "Cannot initialize claims."
  fi
  mkdir -p "$TX/tasks" "$TX/claims" "$TX/worklog"
}
is_reserved() { case "$1" in CLAIMED|BLOCKED|REVIEW) return 0;; *) return 1;; esac; }
task_file() { printf '%s/tasks/%s.md\n' "$TX" "$ID"; }
claim_file() { printf '%s/claims/%s.md\n' "$TX" "$ID"; }
require_owner() {
  RECORD=$(task_file); CLAIM=$(claim_file)
  if [ ! -f "$CLAIM" ] || [ ! -f "$RECORD" ]; then
    # What the record knows: the claim is gone, this identity is the record's owner, and another identity released it
    # (only possible once the lease ended: release --expired). Anything else says nothing about a lease.
    local rq_by= rq_t= rq_wl= rq_cmd=
    if [ -f "$RECORD" ] && [ "$(field "$RECORD" Owner)" = "$AGENT" ] && [ "$(field "$RECORD" State)" = AVAILABLE ]; then
      rq_by=$(field "$RECORD" Released-By)
      [ "$rq_by" != "$AGENT" ] || rq_by=
    fi
    if [ -n "$rq_by" ]; then
      rq_wl=$(field "$RECORD" Worklog)
      valid_worklog "$rq_wl" && [ -f "$TX/$rq_wl" ] &&
        rq_t=$(grep -F "| release; claim released by $rq_by;" "$TX/$rq_wl" | tail -n 1 | sed -n 's/^- \([0-9][0-9]*\) |.*/\1/p')
      case "$rq_t" in ''|*[!0-9]*) rq_t=;; *) [ "$NOW" -ge "$rq_t" ] || rq_t=;; esac
      rq_cmd="UAK_AGENT=$AGENT bash .uak/bin/uak claim $ID --branch $(printf '%q' "$(field "$RECORD" Branch)") --worktree $(printf '%q' "$(field "$RECORD" Worktree)")"
      UAK_CODE=no-claim conflict "$ID has no active claim; do not modify someone else's work. $rq_by released it${rq_t:+ $(( (NOW - rq_t) / 60 )) min ago}, after your lease ended. To take it again: $rq_cmd"
    fi
    UAK_CODE=no-claim conflict "$ID has no active claim; do not modify someone else's work."
  fi
  [ "$(field "$CLAIM" Owner)" = "$AGENT" ] || UAK_CODE=not-owner conflict "$ID belongs to $(field "$CLAIM" Owner)."
  WL=$(field "$RECORD" Worklog)
  valid_worklog "$WL" || die "Invalid worklog path."
  [ -f "$TX/$WL" ] || die "Missing worklog $WL."
}
valid_worklog() { printf '%s\n' "$1" | grep -Eq '^worklog/WL-[A-Za-z0-9_.-]+\.md$'; }
put() {
  file=$1 key=$2 value=$(one_line "$3")
  UAK_AWK_VALUE="$value" awk -v key="$key" '
    BEGIN {value=ENVIRON["UAK_AWK_VALUE"]}
    index($0,key ": ")==1 {$0=key ": " value; seen=1} {print}
    END {if(!seen) print key ": " value}' "$file" > "$TXROOT/edit"
  mv "$TXROOT/edit" "$file"
}
summary_text() {
  valid_worklog "$WL" || die "Invalid worklog path."
  awk '/^## Live summary$/ {on=1;next} /^## History$/ {on=0} on && NF {print}' "$TX/$WL"
}
read_token() { { cat "$(claim_file)"; summary_text; } | cksum | awk '{print $1 "-" $2}'; }
set_summary() {
  {
    printf '# %s · %s\n\n## Live summary\n' "$WL" "$ID"
    printf '%s\n' "- Done: $(one_line "$DONE_TEXT")" "- Decision: $(one_line "$DECISION_TEXT")" \
      "- Why: $(one_line "$WHY_TEXT")" "- Failing: $(one_line "$FAILS_TEXT")" \
      "- Commands: $(one_line "$COMMANDS_TEXT")" "- Next: $(one_line "$NEXT_TEXT")"
    printf '\n## History\n'
    [ ! -f "$TX/$WL" ] || awk 'on {print} /^## History$/ {on=1}' "$TX/$WL"
  } > "$TXROOT/summary"
  mv "$TXROOT/summary" "$TX/$WL"
}
# The tail `| Harness: H | Model: M` (UAK-118) comes after the four columns every reader takes; they ignore it.
event() { coord_who; printf '%s\n' "- $NOW | $STATE | $AGENT | $(one_line "$1") | Harness: $coord_harness | Model: $coord_model" >> "$TX/$WL"; coord_event; }
update_summary_field() {
  label=$1 text=$(one_line "$2")
  UAK_AWK_TEXT="$text" awk -v label="$label" '
    BEGIN {text=ENVIRON["UAK_AWK_TEXT"]}
    /^## Live summary$/ {on=1} /^## History$/ {on=0}
    on && index($0,"- " label ": ")==1 {$0="- " label ": " text}
    {print}' "$TX/$WL" > "$TXROOT/summary"
  mv "$TXROOT/summary" "$TX/$WL"
}
# One identity = one live task also when renewing: an expired claim on this task cannot be renewed once the identity
# holds another live one (a damaged Lease-Until counts as live). Why (audit of v6.5.0 #1 and #10; a TLA+ model of
# claims found: claim t1, lease expires, claim t2, heartbeat t1).
check_renewable() {
  [ "${UAK_MULTI_CLAIM:-}" != 1 ] || return 0
  local until= c= cu=
  until=$(field "$CLAIM" Lease-Until)
  case "$until" in ''|*[!0-9]*) return 0;; esac
  [ "$NOW" -ge "$until" ] || return 0
  case "$(field "$CLAIM" State)" in CLAIMED|BLOCKED) ;; *) return 0;; esac
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] && [ "$c" != "$CLAIM" ] && [ "$(field "$c" Owner)" = "$AGENT" ] || continue
    case "$(field "$c" State)" in CLAIMED|BLOCKED) ;; *) continue;; esac
    cu=$(field "$c" Lease-Until)
    case "$cu" in ''|*[!0-9]*) ;; *) [ "$NOW" -lt "$cu" ] || continue;; esac
    UAK_CODE=one-live-task conflict "The lease of $ID expired and $AGENT now holds $(field "$c" ID) ($(field "$c" State)): one identity = one live task, so $ID cannot be renewed. Give $ID up: uak release $ID; or take it back: release $(field "$c" ID) first, then renew."
  done
}
refresh_lease() {
  UNTIL=$((NOW + LEASE))
  [ "$(field "$RECORD" State)" != REVIEW ] || UNTIL=$((NOW + ${REVIEW_LEASE:-$LEASE}))
  put "$RECORD" Lease-Until "$UNTIL"; put "$RECORD" Updated "$NOW"
  put "$CLAIM" Lease-Until "$UNTIL"; put "$CLAIM" Updated "$NOW"
}
# STATE.md after every mutation. One awk pass reads the records (lib/state.awk's rule: the first "KEY: " line, one
# trailing \r dropped); the shell only formats. Why (UAK-016): `$(field ...)` per record and per state was about 90 of
# heartbeat's 152 processes and grew with every task ever claimed. The output is byte-identical to that version
# (tests/test_snapshot.py runs both); values are printed as text, never evaluated.
snapshot() {
  [ -f "$TX/DECISIONS.md" ] || {
    printf '# DECISIONS\n\nCoordination decisions on the claims branch.\nWhy: a reversible option after 15 min keeps work moving.\n' > "$TX/DECISIONS.md"
  }
  local coord_v= phase= freeze= state= ids= n_ids= snap_f= snap_l= snap_k= snap_nt=0 snap_nc=0 snap_hb=0 snap_x= lu=
  local -a snap_files=() snap_st=() snap_bl=() snap_c=()
  snap_files=(); snap_st=(); snap_bl=(); snap_c=()
  for snap_f in "$TX"/tasks/*.md; do [ -f "$snap_f" ] || continue; snap_files[${#snap_files[@]}]=$snap_f; snap_nt=$((snap_nt + 1)); done
  for snap_f in "$TX"/claims/*.md; do [ -f "$snap_f" ] || continue; snap_files[${#snap_files[@]}]=$snap_f; snap_nc=$((snap_nc + 1)); done
  if [ -f "$BACKLOG" ]; then snap_files[${#snap_files[@]}]=$BACKLOG; snap_hb=1; fi
  # /dev/null last: with no record and no backlog awk would read stdin.
  awk -v nt="$snap_nt" -v nc="$snap_nc" -v hb="$snap_hb" '
    BEGIN { split("ID State Owner Lease-Until", K, " "); split("AVAILABLE CLAIMED BLOCKED REVIEW INTEGRATED CANCELLED", ST, " ")
            for (i = 1; i <= nt + nc + hb; i++) pos[ARGV[i]] = i }
    { i = pos[FILENAME] }
    i > nt + nc { if (hb && i == nt + nc + 1 && /^## [A-Z][A-Z0-9]*-[0-9]/) bl[++nb] = $2; next }
    { line = $0; sub(/\r$/, "", line)
      for (k = 1; k <= 4; k++) if (!((i, K[k]) in v) && index(line, K[k] ": ") == 1) v[i, K[k]] = substr(line, length(K[k]) + 3) }
    END { for (s = 1; s <= 6; s++) { ids = ""
            for (j = 1; j <= nt; j++) if (((j, "State") in v) && v[j, "State"] == ST[s] && ((j, "ID") in v)) ids = ids v[j, "ID"] " "
            print "S" ids }
          for (b = 1; b <= nb; b++) print "B" bl[b]
          for (j = nt + 1; j <= nt + nc; j++) for (k = 1; k <= 4; k++) print "C" (((j, K[k]) in v) ? v[j, K[k]] : "") }
  ' ${snap_files[@]+"${snap_files[@]}"} /dev/null > "$TXROOT/snapshot-records" || return 1
  while IFS= read -r snap_l || [ -n "$snap_l" ]; do
    case $snap_l in
      S*) snap_st[${#snap_st[@]}]=${snap_l#S};;
      B*) snap_bl[${#snap_bl[@]}]=${snap_l#B};;
      C*) snap_c[${#snap_c[@]}]=${snap_l#C};;
    esac
  done < "$TXROOT/snapshot-records"
  {
    phase='execution'
    coord_cfg Freeze-Epoch 0; freeze=$coord_v
    if [ "$freeze" -gt 0 ] && [ "$NOW" -ge "$freeze" ]; then phase='feature freeze; authorized fixes, rehearsal and submission only'; fi
    printf '# STATE\n\nPhase: %s\nUpdated: %s\n' "$phase" "$NOW"
    snap_k=0
    for state in AVAILABLE CLAIMED BLOCKED REVIEW INTEGRATED CANCELLED; do
      ids=${snap_st[$snap_k]}; snap_k=$((snap_k + 1))
      # AVAILABLE: the backlog's IDs with no record, then the records released back to AVAILABLE.
      if [ "$state" = AVAILABLE ] && [ "$snap_hb" = 1 ]; then
        snap_x=
        for snap_f in ${snap_bl[@]+"${snap_bl[@]}"}; do [ -f "$TX/tasks/$snap_f.md" ] || snap_x="$snap_x$snap_f "; done
        ids=$snap_x$ids
      fi
      # Why (UpiixSol): a silent cut at 120 chars made INTEGRATED look stuck at UPS-015 with 26 done.
      if [ "${#ids}" -gt 120 ]; then
        n_ids=$(printf '%s' "$ids" | wc -w | tr -d ' ')
        ids="($n_ids; last 12) ... $(printf '%s' "$ids" | awk '{for(i=(NF>12?NF-11:1);i<=NF;i++) printf "%s ", $i}')"
      fi
      printf '%s: %s\n' "$state" "${ids:--}"
    done
    printf '\nClaims (first 24; status --task ID shows detail):\n'
    snap_k=0
    while [ "$snap_k" -lt "${#snap_c[@]}" ] && [ "$snap_k" -lt 96 ]; do
      # An expired lease says so (Hacktoberfest: STATE.md showed a stale Lease-Until as if the claim were live).
      lu=${snap_c[$((snap_k + 3))]}
      # tick reports a damaged lease (it counts as live for one-live-task); STATE.md keeps its format.
      case "$lu" in ''|*[!0-9]*) lu=0; [ "${CMD:-}" != tick ] || printf "%s\n" "DAMAGED LEASE ${snap_c[$snap_k]} (${snap_c[$((snap_k + 2))]}): Lease-Until is not a number; it counts as live. Fix the claim file or release it." >&2;; esac
      snap_x=
      [ "${snap_c[$((snap_k + 1))]}" = REVIEW ] || [ "$lu" -eq 0 ] || [ "$NOW" -lt "$lu" ] || snap_x=' (EXPIRED: release --expired --read-summary TOKEN)'
      printf '%s | %s | %s | until %s%s\n' "${snap_c[$snap_k]}" "${snap_c[$((snap_k + 1))]}" "${snap_c[$((snap_k + 2))]}" "$lu" "$snap_x"
      snap_k=$((snap_k + 4))
    done
    printf '\nBlockers: BLOCKED tasks; use status --task ID --summary.\nCurrent decisions (last 5):\n'
    grep '^-' "$TX/DECISIONS.md" | tail -n 5 | cut -c 1-180
    printf '\nGlobal next step: available P0; else review PRs, tests, demo, rehearsal.\nWhy: bounded snapshot to resume without rereading history.\n'
  } > "$TX/STATE.md"
}
# Identities that differ only in case collide on macOS and Windows disks (meta/agents/Ana-1.md opens ana-1.md), and
# git add then commits one over the other. The name already on claims wins. Why (portability audit, Oct 2026).
identity_case_check() {
  # UAK-456: one agent name runs on one machine at a time. coord_event writes `Machine:` (the number tokens and bb
  # publish: cksum of the host name modulo 100000) and `Machine-Seen:` in meta/agents/NAME.md; a write as that name from
  # another number while Machine-Seen is within Presence-Seconds is refused here, before the command's mutation. Why
  # (autopsy of 2026-12-16): one reviewer name worked from two machines in the same hours, a merge included. Never
  # refused: a human's own name, a stamp a whole window in the future, this checkout under an earlier host name, a CI
  # runner (`CI` or `GITHUB_ACTIONS` exactly `true`: each run is a new host name; it writes no Machine either) and the
  # writes the kit itself makes as `scheduler` (`tick`, also with no identity, and `pr-sync` with none) or `github`
  # (`pr-sync` in the tick workflow). Any other command under those two names (a claim, a done, a review), and a near
  # name (`scheduler-2`), is an agent's write like any other.
  # `identity_case_check machine` only sets id_machine and id_machines (the numbers this checkout ran as), from
  # <common git dir>/uak-machine ("NUMBER HOSTNAME" per line, local, never on claims): hostname and cksum run once per
  # checkout and host name, not once per transaction, and a renamed machine (a laptop named by the network it joins, a
  # container started again over the same checkout) is still this machine.
  local other= l= n= gd= seen= win= age= wait=
  if [ "${1:-}" = machine ]; then
    [ -z "${id_machine:-}" ] || return 0
    id_machine= id_machines=' '
    git_dir_var "$ROOT"; gd=$GD
    if [ -n "$gd" ] && [ -f "$gd/commondir" ]; then
      { IFS= read -r l < "$gd/commondir"; } 2> /dev/null || :; l=${l%$'\r'}
      case "$l" in '') ;; /*|[A-Za-z]:[\\/]*) gd=$l;; *) gd=$gd/$l;; esac
    fi
    if [ -n "$gd" ] && [ -f "$gd/uak-machine" ]; then
      while IFS= read -r l || [ -n "$l" ]; do
        l=${l%$'\r'}; n=${l%% *}
        case "$n" in ''|*[!0-9]*|??????*) continue;; esac
        id_machines="$id_machines$n "
        [ -z "${HOSTNAME:-}" ] || [ "$l" != "$n $HOSTNAME" ] || id_machine=$n
      done < "$gd/uak-machine" 2> /dev/null
    fi
    [ -z "$id_machine" ] || return 0
    n=$( { hostname 2>/dev/null || uname -n; } | cksum 2>/dev/null) || n=
    n=${n%%[!0-9]*}
    case "$n" in ''|????????????*) return 0;; esac
    id_machine=$((10#$n % 100000))
    case "$id_machines" in *" $id_machine "*) ;; *) id_machines="$id_machines$id_machine ";; esac
    # Kept for the next command; a file past 64 lines (a new host name per container start) starts again.
    if [ -n "${HOSTNAME:-}" ] && [ -n "$gd" ] && [ -d "$gd" ]; then
      l=${id_machines// /}
      if [ "${#l}" -gt 320 ]; then printf '%s\n' "$id_machine $HOSTNAME" > "$gd/uak-machine"
      else printf '%s\n' "$id_machine $HOSTNAME" >> "$gd/uak-machine"; fi
    fi 2> /dev/null || :
    return 0
  fi
  # A human's name is matched case-blind already (v5.5: the Mac folded Victor.md into victor.md).
  [ -n "$AGENT" ] && [ "$AGENT" != "$HUMAN" ] || return 0
  other=$(git -C "$TX" ls-tree --name-only HEAD meta/agents/ 2>/dev/null | sed 's#^meta/agents/##; s#\.md$##' |
    awk -v me="$AGENT" 'tolower($0) == tolower(me) && $0 != me { print; exit }')
  [ -z "$other" ] || conflict "Identity $AGENT differs from $other only in case; on macOS and Windows they are one file. Use $other (UAK_AGENT=$other)."
  case "$AGENT:$CMD" in scheduler:tick|scheduler:pr-sync|github:pr-sync) return 0;; esac
  [ "${GITHUB_ACTIONS:-}" != true ] && [ "${CI:-}" != true ] || return 0
  # Builtins only until a name is seen within the window: most writes compare nothing and ask no host name.
  coord_rv "$TX/meta/agents/$AGENT.md" Machine; other=$coord_r
  coord_rv "$TX/meta/agents/$AGENT.md" Machine-Seen; seen=$coord_r
  case "$other" in ''|*[!0-9]*|??????*) return 0;; esac
  case "$seen" in ''|*[!0-9]*|????????????*) return 0;; esac
  coord_cfg Presence-Seconds 1800; win=$coord_v
  case "$win" in ''|*[!0-9]*|??????????*) win=1800;; esac
  age=$((NOW - 10#$seen)); win=$((10#$win))
  # Another machine's clock can be ahead: a stamp less than a window ahead counts as seen now, one further is not "seen".
  [ "$age" -gt "-$win" ] && [ "$age" -lt "$win" ] || return 0
  # The wait a person can act on is the window plus the skew (a stamp 5 min ahead frees the name in 35 min, not 30).
  wait=$(((win - age + 59) / 60))
  [ "$age" -ge 0 ] || age=0
  identity_case_check machine
  [ -n "$id_machine" ] && [ "$id_machine" != "$((10#$other))" ] || return 0
  case "${id_machines:-}" in *" $((10#$other)) "*) return 0;; esac
  # The ways out named are the ones that work to the letter from where this ran (review of 2026-12-21: in a task
  # worktree .uak-env names the agent and wins over the shell, so the prefix printed there gave the same refusal, and
  # `git config uak.name` only sets the prefix of names `wt new` picks). The name offered is the first free on claims.
  n=2; while [ -e "$TX/meta/agents/$AGENT-$n.md" ] && [ "$n" -lt 99 ]; do n=$((n + 1)); done
  other="Machine $((10#$other)) wrote last; this one is $id_machine."
  if [ -f "$ROOT/.uak-env" ]; then
    while IFS= read -r l || [ -n "$l" ]; do
      case "${l%$'\r'}" in UAK_AGENT=*[!A-Za-z0-9_.-]*|UAK_AGENT=) ;; UAK_AGENT=*) gd=named;; esac
    done < "$ROOT/.uak-env"
  fi
  [ "$gd" != named ] || conflict "$AGENT is active on another machine (seen $((age / 60)) min ago): wait $wait min (longer if that machine writes again). This worktree's .uak-env names its agent, and UAK_AGENT= in front of a command does not replace it; for new work under a name of your own: bash .uak/bin/wt new ID --agent $AGENT-$n (ID: a free task). $other"
  conflict "$AGENT is active on another machine (seen $((age / 60)) min ago): wait $wait min (longer if that machine writes again), or, for new work under a name of your own, put UAK_AGENT=$AGENT-$n in front of the command. $other"
}
mutate() {
  coord_init
  identity_case_check
  coord_mark_human
  RECORD=$(task_file); CLAIM=$(claim_file)
  # The command's mutation, named in lib/commands.tsv (in claim.sh, done.sh, plan.sh, messages.sh…). MUTATE_NOOP: an
  # idempotent call that already printed its OK (heartbeat of a closed task, integrate of an INTEGRATED one).
  reg_find "$CMD" && [ "$REG_MUTATE" != - ] || die "internal: $CMD has no mutation in lib/commands.tsv."
  # UAK-442: the inbox read mark this machine keeps (lib/messages.sh, msg_mark_local) rides in the commit of a
  # command that writes anyway: never a commit of its own, so a command that changes nothing still pushes nothing.
  MUTATE_NOOP=no; "$REG_MUTATE"; [ "$MUTATE_NOOP" = no ] || return 0
  # An idempotent read changes no STATE and creates no empty commit.
  if [ -n "$(git -C "$TX" status --porcelain)" ]; then msg_ack_mutate carry; snapshot; fi
}
transaction() {
  ATTEMPT=0
  # UAK-441: a time budget, read only between attempts (an attempt that started always finishes). Why (autopsy of
  # 2026-12-16, 31 agents on one claims branch): 25 commands were killed by their harness's time limit in the middle of
  # a transaction and 11 gave up after 30 attempts and 650 to 2,559 s each. SECONDS: since this command began (bash).
  # `[ -gt ]` reads the budget as decimal (0300 is 300; `$(( ))` would read it as octal).
  local tx_budget=${UAK_TX_SECONDS:-} tx_t0=0 tx_last=0 tx_q= tx_again= tx_shown=
  if [ -z "$tx_budget" ]; then
    tx_budget=0
    [ -z "${CLAUDECODE:-}${CODEX_SESSION_ID:-}${CODEX_VERSION:-}${CODEX_SANDBOX:-}${CODEX_THREAD_ID:-}${CODEX_HOME:-}${UAK_HARNESS:-}" ] || tx_budget=100
  fi
  case "$tx_budget" in *[!0-9]*|??????????*) die "UAK_TX_SECONDS takes whole seconds, 0 to 999999999 (0: no budget).";; esac
  while :; do
    ATTEMPT=$((ATTEMPT + 1)); HANDOVER_ENV_WT= tx_t0=$SECONDS
    # A retry runs on a fresh clock too. Why (Hacktoberfest, slow Wi-Fi): a lock committed after 36 min of retries
    # carried the first attempt's time, already expired, and a second reviewer took the same SHA.
    [ "$ATTEMPT" -eq 1 ] || clock_now
    # A writer starts by forgetting the read cache (a merge pushes more than once); a clean push refreshes it below.
    [ "$ATTEMPT" -ne 1 ] || case "$CMD" in tick|heartbeat) ;; *) rc_drop;; esac
    fresh_state; mutate
    git -C "$TX" add -A || gitfail "git add failed."
    # Nothing that looks like a key reaches claims: every clone of the repository reads it (public repo = public).
    # Why (audit, Oct 2026): a key pasted into uak msg, a checkpoint or a review note was committed to claims.
    secret_kind=$(git -C "$TX" diff --cached -U0 --no-color 2>/dev/null | sed -n 's/^+//p' | grep -v '^++ ' | secret_like) &&
      UAK_CODE=secret-refused conflict "Refused: this would write something that looks like a secret ($secret_kind) to the claims branch, which every clone of the repository can read. Keep it in .env and name the variable instead (rotate it if it was real)."
    if git -C "$TX" diff --cached --quiet; then
      [ "$CMD" != allow ] || say "OK allow (already allowed) | nothing to record"
      [ "$CMD" != learn ] || say "OK learn $MEM_DONE | nothing to record"
      return 0
    fi
    git -C "$TX" commit -q -m "uak: $CMD $ID ($AGENT)" || gitfail "git commit failed."
    if git -C "$TX" push --porcelain origin HEAD:refs/heads/claims > "$TXROOT/push" 2>&1; then
      [ -z "$HANDOVER_ENV_WT" ] || handover_env_apply
      # Read-your-writes (UAK-130): the clone just pushed is what the next read in the window sees. done, integrate and
      # merge hold the whole base, a heavier clone than a read keeps: they forget again and leave no entry, the next read fetches. A heartbeat
      # only moves a lease (and is not a read's concern, UAK-130): it leaves the cache as it is.
      case "$CMD" in tick|heartbeat) ;; done|integrate|merge) rc_drop;; *) rc_put "$TX" write || :;; esac
      if [ "${QUIET:-no}" != yes ]; then
        if [ "$SESSION_ONLY" = yes ]; then say "OK checkpoint --session | budget reset | attempt $ATTEMPT"
        elif [ "$CMD" = tick ]; then say "OK tick | deadlines reconciled | attempt $ATTEMPT"
        elif [ "$CMD" = plan ] && [ "$PLAN_AMEND" = yes ]; then say "OK plan --amend$(printf ' %s' $plan_ids) | new Paths/Verify/criteria on claims; their owners got one message | attempt $ATTEMPT"
        elif [ "$CMD" = plan ]; then say "OK plan | tasks published on claims | attempt $ATTEMPT"
        elif [ "$CMD" = allow ] && [ "$ALLOW_TESTS" = yes ]; then say "OK allow --tests${ALLOW_DONE:- (already allowed)} | done accepts changes to its existing tests | attempt $ATTEMPT"
        elif [ "$CMD" = allow ]; then say "OK allow${ALLOW_DONE:- (already allowed)} | claim and merge allowed after the freeze | attempt $ATTEMPT"
        elif [ "$CMD" = register-reviewer ]; then say "OK register-reviewer $REGISTER_REVIEWER | attempt $ATTEMPT"
        elif [ "$CMD" = handover ]; then say "OK handover $ID → $DONE_TO | lease renewed; $DONE_TO continues from the live summary"
        elif [ "$CMD" = learn ]; then say "OK learn $MEM_DONE | uak next shows it to whoever works there"
        elif [ "$CMD" = away ]; then say "OK away $AGENT | out of the reviewer rotation; messages to you reach your tasks; ${AWAY_TASKS:-0} claim(s) keep their leases. Any uak command brings you back."
        elif [ "$CMD" = retire ]; then say "OK retire$RETIRE_NAMES | out of the reviewer rotation; a new claim brings an identity back"
        elif [ "$CMD" = followup ]; then say "OK followup $NEW_ID (after $ID, same Paths) | take it: bash .uak/bin/wt new $NEW_ID --agent ${AGENT}"
        elif [ "$REVIEW_DECLINE" = yes ]; then say "OK review --decline $ID | offered to another agent now"
        elif [ "$REVIEW_STARTED" = yes ]; then say "OK review --start $ID | yours for $(( ${UAK_REVIEW_LOCK_SECONDS:-1200} / 60 )) min; finish with --verdict"
        else say "OK $CMD $ID | $(field "$RECORD" State) | attempt $ATTEMPT"
          # The next step in the output itself: it reaches every harness, Cursor included (no post-tool hook there).
          case "$CMD" in
            done) [ "$(field "$RECORD" State)" != REVIEW ] ||
                    say "Next: bash .uak/bin/uak wait $ID --for approve (one call; returns on approve or reject). Meanwhile: uak next for other work; do not poll status.";;
            # The task's slice of the code map, not a pointer to it (MLB, v5 week: 9 map calls in 67 tasks).
            claim) brief=$(bash "$UAK_BIN/map" brief "$ID" --paths "$PATHS" --backlog "$BACKLOG" 2>/dev/null | head -n 10)
                   [ -z "$brief" ] || say "$brief"
                   say "Query, do not open whole files: uak map find NAME · callers NAME · users FILE · recall $ID (lessons)."
                   mem_for_task "$ID"
                   ui_brief; test_brief;;
          esac
        fi
      fi
      if [ "$CMD" = handoff ]; then print_task; fi
      [ -z "$REVIEW_HINT" ] || say "$REVIEW_HINT"
      [ -z "$DONE_HINT" ] || say "$DONE_HINT"
      return 0
    fi
    if grep -Eqi 'pre-receive hook declined|hook declined|protected branch|permission denied|authentication failed|remote rejected.*(policy|prohibited)' "$TXROOT/push" ||
       ! grep -Eqi 'fetch first|non-fast-forward|cannot lock ref|already exists|failed to update ref|incorrect old value provided' "$TXROOT/push"; then
      # Why (Chilangatón): a laptop with an https remote and no stored credentials failed its first claim 3 times
      # ("could not read Username ... terminal prompts disabled"), and the agent gave up on wt new.
      push_hint=
      grep -Eqi 'could not read Username|terminal prompts disabled|Authentication failed|Permission denied \(publickey\)|Invalid username or (password|token)' "$TXROOT/push" &&
        push_hint=" This machine has no Git credentials for $REMOTE: gh auth login && gh auth setup-git (https remote) or an SSH key, then retry; bash .uak/bin/uak start checks push before the first claim."
      UAK_CODE=push-failed gitfail "push failed; the claim was not confirmed. $(tail -n 2 "$TXROOT/push")$push_hint"
    fi
    # Why: another valid push means redo from the new remote and revalidate, not give up.
    tx_last=$((SECONDS - tx_t0))
    [ "${QUIET:-no}" = yes ] || say "RETRY $CMD${ID:+ $ID} | attempt $ATTEMPT, $SECONDS s | remote contention; refetch and revalidate" >&2
    previous_tip=$(git -C "$TX" rev-parse HEAD^ 2>/dev/null || true)
    remote_tip=$(git -C "$TX" ls-remote origin refs/heads/claims 2>/dev/null | awk '{print $1; exit}')
    [ -z "$remote_tip" ] || [ "$remote_tip" != "$previous_tip" ] || gitfail "push rejected without remote progress; check permissions/protection."
    [ "$ATTEMPT" -lt "${UAK_MAX_ATTEMPTS:-30}" ] || UAK_CODE=contention gitfail "claims contention: $ATTEMPT attempts. Wait a minute and retry."
    # Jittered exponential backoff (0.25 s .. 4 s). Why (Reap): 12 agents retried in lockstep; an approval
    # needed 14 attempts and a checkpoint 8, because everybody refetched and pushed at the same instant.
    backoff_cap=$((250 * (1 << (ATTEMPT > 4 ? 4 : ATTEMPT - 1)))); backoff=$((RANDOM % backoff_cap + 50))
    sleep "$((backoff / 1000)).$(printf '%03d' $((backoff % 1000)))" 2>/dev/null || sleep 1
    # The next attempt would end past the budget if it lasts as long as this one: stop before it. Nothing was pushed;
    # the clones go with the temp dir (cleanup, on exit). The command as given (UAK_GIVEN_ARGS, kept where uak starts):
    # each argument the one cleaner leaves as it is, then as `printf %q` writes it under LC_ALL=C (printable ASCII,
    # any other byte as $'\NNN'), so it runs again byte for byte; else the command is not printed at all.
    if [ "$tx_budget" -gt 0 ] && [ "$((SECONDS + tx_last))" -gt "$tx_budget" ]; then
      tx_again= tx_shown=no
      [ -z "${UAK_GIVEN_ARGS[0]+x}" ] || ! . "$UAK_BIN/lib/untrusted.sh" 2>/dev/null || tx_shown=yes
      for tx_q in ${UAK_GIVEN_ARGS[@]+"${UAK_GIVEN_ARGS[@]}"}; do
        [ "$tx_shown" = yes ] || break
        [ "$(printf '%s' "$tx_q" | uak_clean 0 2>/dev/null)" = "$tx_q" ] || { tx_shown=hidden; break; }
        printf -v tx_q '%q' "$tx_q"; tx_again="$tx_again $tx_q"
      done
      case $tx_shown in
        yes) tx_shown="again: bash .uak/bin/uak$tx_again";;
        hidden) tx_shown="again, as you typed it (not printed here: an argument holds a character a terminal hides).";;
        *) tx_shown="again, as you typed it.";;
      esac
      tx_q=attempts; [ "$ATTEMPT" -ne 1 ] || tx_q=attempt
      result_code contention
      say "RETRY-LATER $CMD${ID:+ $ID} | $ATTEMPT $tx_q in $SECONDS s, the claims branch moved under each one; nothing was written. Run the same command $tx_shown" >&2
      exit 75
    fi
    # The next loop starts from a fresh clone of the new remote: IDs, leases and overlaps are revalidated.
  done
}
# tick: the deadline reconcile as its own call (a scheduler, the uak-tick Action).
tick_run() { AGENT=${AGENT:-scheduler}; transaction; }
