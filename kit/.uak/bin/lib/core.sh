# Core of every uak command: output and exit codes, IDs, identity, the clock, the temp dir's cleanup.
# Sourced by .uak/bin/uak (docs/ARCHITECTURE.md: where to change what). Bash 3.2+, POSIX tools.

say() { printf '%s\n' "$*"; }
# Black box (.uak/docs/BLACKBOX.md): every error is also recorded locally; flushed later in one push.
# UAK_PROBE: next tests every candidate in a subshell; those expected refusals are not errors.
# Why (Reap buildathon): 153 of 290 black box lines were one FREEZE refusal per candidate of `uak next`.
bb_auto() {
  [ -z "${UAK_PROBE:-}" ] || return 0
  bash "$UAK_BIN/bb" auto "$1" "$CMD" "$2" >/dev/null 2>&1 || true
  loop_hint "$2"
}
# The same error 3 times in 10 min on this machine = a retry loop that burns tokens. Say so once per repeat.
loop_hint() {
  [ -n "${bb_common:-}" ] && [ -d "$bb_common" ] || return 0
  local f="$bb_common/uak-errors.recent" t= key= n=
  t=$(date +%s); key=$(printf '%s %s' "$CMD" "$1" | cksum | awk '{print $1}')
  printf '%s %s\n' "$t" "$key" >> "$f" 2>/dev/null || return 0
  n=$(awk -v now="$t" -v k="$key" '$1 >= now - 600 && $2 == k {n++} END {print n+0}' "$f")
  tail -n 200 "$f" > "$f.tmp" 2>/dev/null && mv "$f.tmp" "$f" 2>/dev/null
  [ "$n" -lt 3 ] || say "LOOP: the same error $n times in 10 min. Stop retrying: read the message above, do other work, or ask the human." >&2
}
# The three ways a command fails, each with its exit code. A stable short code for `uak --json` comes from UAK_CODE
# set on the call (UAK_CODE=lease-active conflict "…"; the list is in CLI.md, Result codes); the text stays as it is.
die() { result_code error; say "ERROR: $*" >&2; bb_auto 2 "ERROR: $*"; exit 2; }
conflict() { result_code conflict; say "CONFLICT: $*" >&2; bb_auto 3 "CONFLICT: $*"; exit 3; }
gitfail() { result_code git-error; say "GIT_ERROR: $*" >&2; bb_auto 1 "GIT_ERROR: $*"; exit 1; }
result_code() { LG_CODE=${UAK_CODE:-$1}; [ -z "${UAK_JSON_META:-}" ] || [ -n "${UAK_PROBE:-}" ] || printf 'code\t%s\n' "${UAK_CODE:-$1}" >> "$UAK_JSON_META" 2>/dev/null || true; }
valid_id() { printf '%s\n' "$1" | grep -Eq '^[A-Z][A-Z0-9]*-[0-9][0-9][0-9]+$'; }
# hack-021 means HACK-021. Why (MLB hackathon): 4 "Invalid ID." errors from Cursor with no hint of the value.
norm_id() { case "$1" in *[a-z]*-[0-9]*) printf '%s' "$1" | tr '[:lower:]' '[:upper:]';; *) printf '%s' "$1";; esac; }
bad_id() {
  # A flag where the ID goes ("checkpoint --summary", "status --task --summary" with an empty $UAK_TASK): say the usage.
  # UAK-387: the ID is text a file or an agent chose: shown cleaned (no control byte), cut at 40 characters.
  . "$UAK_BIN/lib/untrusted.sh"; local shown=; shown=$(printf '%s' "$1" | uak_clean 40)
  case "$1" in -*) UAK_CODE=invalid-id die "Invalid ID '$shown': $CMD takes the task ID first. Usage: $(usage | grep -E "^$CMD( |\$)" | head -n 1)";; esac
  UAK_CODE=invalid-id die "Invalid ID '$shown': use the task ID as in TASKS.md, e.g. HACK-012 (uak status lists them)."
}
# Why (Chilangatón): `done` failed with a bare "Invalid option." and the agent guessed again.
bad_opt() { UAK_CODE=invalid-option die "Invalid option $opt for $CMD. Usage: $(usage | grep -E "^$CMD( |\$)" | head -n 1)"; }
# Prints the kind of the first secret-looking token on stdin; fails when there is none. Shared by every claims
# write. The kinds the guard's prompt scan (check_prompt) and secret-scan's RULES also read are read as secret-scan
# reads them (test_secret_lists_agree.py runs one table through the three, and checks that nothing main refused on
# 2026-12-03 passes). Why (2026-12-03): the kit refused to publish its own plan, which quoted
# `sk-learn-<ten digits>-<ten letters>`: this function called it an API key, the other two did not.
secret_like() {
  local inp= t= tok= b= r= seg= rest= l= mode= num= ks=
  inp=$(cat)
  case "$inp" in *'-----BEGIN '*'PRIVATE KEY'*) printf 'a private key'; return 0;; esac
  # The same header with its words joined by other spaces: a tab, two or more spaces, the Unicode spaces trailers.sh's nz
  # maps (U+00A0, U+2000 to U+200A, U+202F, U+205F, U+3000) and U+200B to U+200D or U+2060, by their UTF-8 bytes (each
  # character one whole branch: secret-scan says why), in one grep only when the three words are there (secret-scan's
  # RULES, the guard's check_prompt and bb's SECRET_RE read the same characters; test_secret_key_header_spaces.py).
  # Why (2026-12-15, review r5 of UAK-276): U+00A0 in each space passed the four scans.
  case "$inp" in *-----BEGIN*PRIVATE*KEY*)
    ks=$'( |\t|\xc2\xa0|\xe2\x80\x80|\xe2\x80\x81|\xe2\x80\x82|\xe2\x80\x83|\xe2\x80\x84|\xe2\x80\x85|\xe2\x80\x86|\xe2\x80\x87|\xe2\x80\x88|\xe2\x80\x89|\xe2\x80\x8a|\xe2\x80\x8b|\xe2\x80\x8c|\xe2\x80\x8d|\xe2\x80\xaf|\xe2\x81\x9f|\xe2\x81\xa0|\xe3\x80\x80)'
    if LC_ALL=C grep -Eq -e "-----BEGIN$ks.*PRIVATE$ks+KEY" <<< "$inp"; then printf 'a private key'; return 0; fi;;
  esac
  # sk-, sk_live_, rk_test_: a key glued to what stands before it (`Bearer%20`, `\n`, `line12`) is still a key, so
  # sk-proj-, sk-svcacct-, sk-ant- and sk- + 20 letters and digits need no word boundary (secret-scan never had one);
  # the other prefixes, a UUID and Stripe do ("desk-admin-panel", "task-<uuid>"). Each match runs to the end of its
  # run of letters, digits, _ and - (so a key with text glued after it, `-prod`, is one match, read whole). Two rules
  # let a match through, and each reads only the match, never the text around it; text glued to the run only adds
  # characters and parts to it, which can only make it a key (second review of UAK-252: a Slack rule that let a part
  # of lower-case letters through passed a real token followed by `-prod`; it is gone, a Slack shape is a token):
  # - a placeholder: a match is let through only when EVERY character of its body (after sk-, sk-proj-, sk_live_…) is
  #   x, X, _ or - (`sk-proj-xxxx…`), and the body is at most 256 characters (a glob over a long string is quadratic
  #   in bash). One other character repeated is a key: the kit's tests use such keys.
  # - a name (an sk- run that no prefix above matched): let through only when it holds no digit, or when its FIRST part
  #   starts with 3 letters and EVERY part is a word, and it is at most 256 characters; a word is lower case,
  #   Capitalized, CAPITALS, a number under 16 digits (one number of 5 or more digits at most), or 1-3 letters and 1-4
  #   digits (V2, api03). "sk-learn-<digits>-<letters>", "sk-Learn-Model-V2-2024" and "sk-uak218-marker-do-not-send"
  #   are names; sk- and groups of digits, or a UUID without its last part, are not, and stay keys with words glued
  #   after them or before them in the run (`sk-learn-` + `sk-<digits>-<digits>`).
  case "$inp" in *sk-*|*sk_*|*rk_*)
    for mode in prefix runs; do
      if [ "$mode" = prefix ]; then
        t=$(printf '%s\n' "$inp" | grep -Eo 'sk-(proj|svcacct|ant)[-_][A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9]{20,}[A-Za-z0-9_-]*|(^|[^A-Za-z0-9])(sk-((live|test|admin|None|lf|or-v1)[-_][A-Za-z0-9_-]{16,}|([A-Za-z0-9]+-)?[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12})|[sr]k_(live|test)_[A-Za-z0-9]{16,})[A-Za-z0-9_-]*')
      else t=$(printf '%s\n' "$inp" | grep -Eo '(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}'); fi
      while IFS= read -r tok; do
        [ -n "$tok" ] || continue
        b=${tok#*k[-_]}
        case "$b" in proj[-_]*|svcacct[-_]*|ant[-_]*|live[-_]*|test[-_]*|admin[-_]*|None[-_]*|lf[-_]*) b=${b#*[-_]};;
          or-v1[-_]*) b=${b#or-v1?};; esac
        if [ "${#b}" -le 256 ]; then case "$b" in *[!xX_-]*) ;; *) continue;; esac; fi   # a placeholder: only x's
        [ "$mode" = runs ] || { printf 'an API key'; return 0; }
        b=${tok#*sk-}
        case "$b" in ant[-_]*) continue;; esac
        [ "${#b}" -le 256 ] || { printf 'an API key'; return 0; }
        case "$b" in *[[:digit:]]*) ;; *) continue;; esac
        case "$b" in [[:alpha:]][[:alpha:]][[:alpha:]]*) ;; *) printf 'an API key'; return 0;; esac   # the first part
        rest=$b num=
        while [ -n "$rest" ]; do
          seg=${rest%%[-_]*}; rest=${rest#"$seg"}; rest=${rest#[-_]}
          l=${seg%%[[:digit:]]*}; r=${seg#"$l"}   # the letters it starts with, and the rest
          if [ -z "$r" ]; then
            case "$l" in *[![:lower:]]*) case "$l" in *[![:upper:]]*) case "$l" in
              [[:upper:]]*) case "${l#?}" in *[![:lower:]]*) printf 'an API key'; return 0;; esac;;
              *) printf 'an API key'; return 0;; esac;; esac;; esac
          else
            case "$r" in *[![:digit:]]*) printf 'an API key'; return 0;; esac
            if [ -z "$l" ]; then [ "${#r}" -lt 16 ] || { printf 'an API key'; return 0; }
              [ "${#r}" -lt 5 ] || [ -z "$num" ] || { printf 'an API key'; return 0; }   # a second number of 5+
              [ "${#r}" -lt 5 ] || num=y
            else [ "${#l}" -le 3 ] && [ "${#r}" -le 4 ] || { printf 'an API key'; return 0; }; fi
          fi
        done
      done <<< "$t"
    done;;
  esac
  # GitHub, AWS (AKIA and ASIA), Google and Slack, with no word boundary. GitHub from 20 characters (secret-scan read
  # gh?_ from 20, this function github_pat_ from 20; the guard reads 30: a known difference). A Slack shape is a token,
  # whatever it holds or is glued to: a documentation placeholder (xoxb- and digits, then `-your-token`) is a known
  # false alarm (as on main).
  t=$(printf '%s\n' "$inp" | grep -Eo 'gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|(AKIA|ASIA)[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|xox[abprs]-[0-9][A-Za-z0-9-]{10,}' | head -n 1)
  # The kinds only this reader has: npm and Hugging Face tokens, JWTs, database URLs with a password.
  [ -n "$t" ] || t=$(printf '%s\n' "$inp" | grep -Eo '(^|[^A-Za-z0-9])(npm_[A-Za-z0-9]{36}|hf_[A-Za-z0-9]{30,}|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|(postgres(ql)?|mysql|mongodb(\+srv)?|redis|amqp)://[^ :/@]+:[^ @/]+@)' | grep -E '[0-9]|://' | head -n 1)
  [ -n "$t" ] || return 1
  case "$t" in [!A-Za-z0-9]*) t=${t#?};; esac   # the boundary character
  case "$t" in gh?_*|github_pat_*) printf 'a GitHub token';; AKIA*|ASIA*) printf 'an AWS key';;
    AIza*) printf 'a Google key';; xox*) printf 'a Slack token';; eyJ*) printf 'a JWT';; *://*) printf 'a database URL with a password';; *) printf 'a token';; esac
}
one_line() { local text=$1; text=${text//$'\r'/ }; text=${text//$'\n'/ }; printf '%s' "$text"; }
# A record's `Worktree:` as a path of this machine, into WT_PATH: `~/REST` is the folder REST of this home when it exists
# here (its physical path, what a claim compares); anything else, another person's `~/REST` too, stays as written. field,
# fv and sv call it for that key alone, so every reader takes both forms. Nothing writes `~/` yet (UAK-458, WHY.md).
wt_path_field() { # VALUE
  WT_PATH=$1
  case "$1" in '~/'?*) ;; *) return 0;; esac
  case "${HOME:-}" in /?*|[A-Za-z]:[\\/]?*) ;; *) return 0;; esac
  WT_PATH=$(cd "$HOME/${1#??}" 2>/dev/null && pwd -P) || WT_PATH=$1
}
field() {
  local line= prefix="$2: "
  [ -f "$1" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line=${line%$'\r'}
    case "$line" in "$prefix"*)
      line=${line#"$prefix"}
      [ "$2" != Worktree ] || { wt_path_field "$line"; line=$WT_PATH; }
      printf '%s\n' "$line"; return 0;; esac
  done < "$1"
}
# The read path without a subshell per field (UAK-003). `$(field F K)` is a fork: `next` paid about 100 of them.
#   fv FILE KEY       the first "KEY: value" of FILE into FV (empty when absent), like field, no process
#   state_load        every record on claims (tasks, claims, reviews, queue) and the backlog's IDs, one awk pass
#   sv KIND ID KEY    a field of that load into SV, no process (state_load first when TX changed)
#   git_dir_var DIR   the absolute git dir of a checkout into GD: .git read directly, git only when that fails
fv() {
  local line= prefix="$2: "
  FV=
  [ -f "$1" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line=${line%$'\r'}
    case "$line" in "$prefix"*)
      FV=${line#"$prefix"}
      [ "$2" != Worktree ] || { wt_path_field "$FV"; FV=$WT_PATH; }
      return 0;; esac
  done < "$1"
}
state_load() {
  local k= f=
  [ -z "${UAK_S_VARS:-}" ] || unset $UAK_S_VARS
  set --
  for k in tasks claims reviews queue; do
    for f in "$TX/$k"/*.md; do [ ! -f "$f" ] || set -- "$@" "$f"; done
  done
  for f in "$TX"/reviews/*.reviewing; do [ ! -f "$f" ] || set -- "$@" "$f"; done
  [ ! -f "${BACKLOG:-}" ] || set -- "$@" "$BACKLOG"
  UAK_S_tasks= UAK_S_claims= UAK_S_reviews= UAK_S_queue= UAK_S_reviewing= UAK_S_backlog= UAK_S_VARS=
  [ "$#" -eq 0 ] || eval "$(awk -v backlog="${BACKLOG:-}" -f "$UAK_BIN/lib/state.awk" "$@")"
  UAK_S_TX=$TX
}
sv() {
  SV=
  # Each part checked on its own: the name is UAK_S_<kind>_<ID>_<Key> and nothing else. An ID from a record with a
  # colon reached ${…:offset}, whose arithmetic ran PATH[$(cmd)] (kit-r1, UAK-003). IDs are task IDs (ABC-123).
  case "$1" in tasks|claims|reviews|queue|reviewing) ;; *) return 0;; esac
  case "$2" in [A-Z]*-[0-9]*) ;; *) return 0;; esac
  case "$2" in *[!A-Z0-9-]*|*-*-*|*-*[!0-9]*) return 0;; esac
  case "$3" in [A-Za-z]*) ;; *) return 0;; esac
  case "$3" in *[!A-Za-z0-9-]*) return 0;; esac
  [ "${UAK_S_TX:-}" = "$TX" ] || state_load
  eval "SV=\${UAK_S_$1_${2//-/_}_${3//-/_}-}"
  [ "$3" != Worktree ] || { wt_path_field "$SV"; SV=$WT_PATH; }
}
git_dir_var() {
  local line=
  GD=
  if [ -d "$1/.git" ]; then GD=$1/.git
  elif [ -f "$1/.git" ]; then
    IFS= read -r line < "$1/.git" || :
    line=${line%$'\r'}
    case "$line" in "gitdir: "?*) GD=${line#gitdir: };; esac
    case "$GD" in ''|/*|[A-Za-z]:[\\/]*) ;; *) GD=$1/$GD;; esac
  fi
  [ -n "$GD" ] && [ -d "$GD" ] || GD=$(git -C "$1" rev-parse --absolute-git-dir 2>/dev/null) || GD=
}
clock_now() {
  NOW=${UAK_NOW:-$(date +%s)}
  case "$NOW" in ''|*[!0-9]*) die "UAK_NOW must be epoch seconds.";; esac
  case "$LEASE" in ''|*[!0-9]*|0) die "UAK_LEASE_SECONDS must be positive.";; esac
}
identity() {
  local id_src=UAK_AGENT id_shown= id_l= id_where=
  [ -n "$AGENT" ] || { id_src="uak.agent of the git config"; AGENT=$(git config --get uak.agent 2>/dev/null || true); }
  [ -n "$AGENT" ] || { id_src=UAK_HUMAN; AGENT=$HUMAN; }
  # Why (MLB hackathon): 16 "No identity" errors, mostly reviews and inbox from the main checkout, where several
  # agents share one git config: a per-command prefix is the only identity that cannot leak to another agent.
  if [ -z "$AGENT" ]; then
    # UAK-275: the fix depends on where it ran (an error path: a process here costs nothing on the hot path). A .uak-env
    # value the engine did not take (a character outside the list) is shown cleaned, as below.
    if [ -f "$ROOT/.uak-env" ]; then
      # UAK-387: the loop keeps the last UAK_AGENT line and starts no process; it is cleaned once after it (three processes
      # for every such line made 8,000 lines a minute's wait).
      # A NUL is shown as ? on every bash (3.2 cut the line at it, later ones dropped it): the dispatcher found it.
      id_read() { while IFS= read -r id_l || [ -n "$id_l" ]; do
        case "$id_l" in UAK_AGENT=*) id_shown=$id_l;; esac
      done; }
      if [ "${UAK_ENV_NUL:-}" = 1 ]; then id_read < <(LC_ALL=C tr '\000' '\001' < "$ROOT/.uak-env"); else id_read < "$ROOT/.uak-env"; fi
      case "$id_shown" in '') id_shown="it has no UAK_AGENT line";;
        *) id_shown=$(printf '%s' "${id_shown#UAK_AGENT=}" | tr -d '\r' | LC_ALL=C tr -c 'A-Za-z0-9 ._-' '?')
          [ "${#id_shown}" -le 40 ] && id_shown="its UAK_AGENT is \"$id_shown\"" || id_shown="its UAK_AGENT is \"${id_shown:0:40}...\" (cut at 40)";; esac
      id_where=" This checkout's .uak-env names no usable agent ($id_shown; only letters, digits, dot, dash or underscore are taken, any other character is shown as ?): use the prefix, or fix that line."
    elif [ -d "$ROOT/.git" ]; then
      id_where=" This is the main checkout, which several agents may share: use the prefix, or run the same command from your task worktree, whose .uak-env names you."
    else
      git_dir_var "$ROOT"; id_l=; [ -z "$GD" ] || { IFS= read -r id_l < "$GD/HEAD"; } 2> /dev/null || :
      case "$id_l" in
        "ref: "*) id_where=" This worktree has no .uak-env: use the prefix. bash .uak/bin/wt new ID --agent NAME makes a task worktree and writes its .uak-env, so commands there need no UAK_AGENT.";;
        *) id_where=" This is a review checkout (detached, no .uak-env): use the prefix, or run the same command from your task worktree, whose .uak-env names you.";;
      esac
    fi
    UAK_CODE=no-identity die "No identity. Prefix the command with your agent name: UAK_AGENT=NAME bash .uak/bin/uak $CMD ...$id_where A human: UAK_HUMAN=NAME."
  fi
  case "$AGENT" in *[!A-Za-z0-9_.-]*) {
        # The value goes back to a person (and into --json): every byte outside this list is shown as ?, THEN it is cut,
        # so what is printed is plain ASCII whatever the bytes were (an accented letter shows as two ?).
        id_shown=$(printf '%s' "$AGENT" | LC_ALL=C tr -c 'A-Za-z0-9 ._-' '?')
        [ "${#id_shown}" -le 40 ] && id_shown="\"$id_shown\"" || id_shown="\"${id_shown:0:40}...\" (cut at 40)"
        die "Identity: use letters, digits, dot, dash or underscore. Refused: $id_shown, from $id_src. Every byte that is not a letter, digit, space, dot, dash or underscore is shown as one ? (an accented letter is two bytes: ??)."; };; esac
  # UAK-275: the harness and the model, read (and kept once in a task worktree) by every command that has an identity.
  ! declare -F coord_who > /dev/null || coord_who
}
cleanup() {
  ledger_end "$?"  # first: $? is the command's exit status
  # --json: what the envelope needs from this run, written before the temp dir goes.
  if [ -n "${UAK_JSON_META:-}" ]; then
    { printf 'id\t%s\n' "${ID:-}"
      [ -z "${ID:-}" ] || [ -z "${TX:-}" ] || [ ! -f "$TX/tasks/$ID.md" ] || printf 'state\t%s\n' "$(field "$TX/tasks/$ID.md" State)"
    } >> "$UAK_JSON_META" 2>/dev/null
  fi
  # Why: only the temp dir created by this invocation is removed.
  if [ -n "$TXROOT" ] && [ -n "${TMP_BASE:-}" ]; then
    case "$TXROOT" in "$TMP_BASE"/hack.??????)
      # Links into real node_modules go first, so the recursive delete can never follow one into its target.
      if [ -f "$TXROOT/gate-links" ]; then
        while IFS= read -r l; do
          case "$(uname -s 2>/dev/null)" in
            MINGW*|MSYS*|CYGWIN*) MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' cmd /c rmdir "$(cygpath -w "$l")" >/dev/null 2>&1 || rm -f "$l";;
            *) rm -f "$l";;
          esac
        done < "$TXROOT/gate-links"
      fi
      rm -rf "$TXROOT";;
    esac
  fi
}
# The command registry (lib/commands.tsv), read with builtins: every uak call reads it. Tab is IFS whitespace, so no
# field is ever empty (- stands for none); a CR from a CRLF checkout is dropped from the last field.
reg_find() { # NAME → REG_RUN REG_MUTATE REG_FILE REG_MCP (its first row); fails for an unknown command
  local n= r= m= f= p= u=
  REG_RUN= REG_MUTATE= REG_FILE= REG_MCP=
  while IFS=$'\t' read -r n r m f p u; do
    [ "$n" = "$1" ] || continue
    REG_RUN=$r REG_MUTATE=$m REG_FILE=$f REG_MCP=$p
    return 0
  done < "$UAK_BIN/lib/commands.tsv"
  return 1
}
reg_usage() {
  local n= r= m= f= p= u=
  while IFS=$'\t' read -r n r m f p u; do
    case "$n" in ''|'#'*) continue;; esac
    printf '%s\n' "${u%$'\r'}"
  done < "$UAK_BIN/lib/commands.tsv"
}
. "$UAK_BIN/lib/ledger.sh"
