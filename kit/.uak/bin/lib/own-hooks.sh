#!/usr/bin/env bash
# The team's own git hooks beside the kit's, and the pilot as the hooks read it (UAK-339). Why (2026-12-15): in a project
# with its own .git/hooks/pre-commit, `doctor --fix` set core.hooksPath to the kit's folder and the team's hook stopped
# running with no word; and the kit's pre-commit refused a teammate's usual commit on main in the whole repository.
# Run by kit/.githooks/* (the eleven thin ones hold nothing else), from the folder git gives a hook (the top of the
# working tree). It works for a hook of any name:
#   bash own-hooks.sh run NAME SELF [ARG…]  the team's NAME hook, with the ARGs and this standard input; its exit code, or 0
#                                           when there is none to run. SELF is the kit's hook that asks ($0 there).
#   bash own-hooks.sh pilot                 nothing without Pilot-Paths in .uak/PROJECT.md or with - (no pilot); "list" and
#                                           its entries, folded, one per line; "bad", the value and why it is unusable; or
#                                           "long" and why it is not even judged
#   bash own-hooks.sh staged LIST           the staged files inside LIST (those entries), one per line; not 0 when they
#                                           cannot be listed
# Limits (UAK-498). A team's reference-transaction and post-index-change stay silent: git starts them at nearly every
# command, `git status` too, and a kit's file under those names would slow every one. A worktree on a branch older than the
# kit runs no hook at all, the kit's or the team's: core.hooksPath is relative, and that folder is not in its tree (an
# absolute path would stop every hook, with no word, once the repository is moved). On Windows a team's hook that clears its
# environment (env -i) and starts git again for its own name is not stopped here: git.exe is not in Git Bash's process list,
# so own_hook_depth counts one each time.
# Bash 3.2, POSIX tools. Sourced, it only defines its functions.

own_hook_run() {
  local name=${1:-} self=${2:-} common= hook= path= mark=
  [ -n "$name" ] && [ -f "$self" ] || return 0
  shift 2
  common=$(git rev-parse --git-common-dir 2>/dev/null) || return 0
  hook=$common/hooks/$name
  # As git: a hook with no executable bit is not run. A link to the kit's own hook, or a copy of it, is not the team's.
  [ -f "$hook" ] && [ -x "$hook" ] && ! cmp -s "$hook" "$self" || return 0
  # Only where git runs the kit's folder instead of .git/hooks. When another manager's hook (husky) or the team's own calls
  # the kit's, git has already run what it runs.
  path=$(git config --path --get core.hooksPath 2>/dev/null) || return 0
  [ -n "$path" ] || return 0
  # `git worktree add` starts post-checkout in the new folder with the hook's absolute path in the checkout it was called
  # from: there the relative setting names the new folder's own copy (or none), so the end of the path is what tells.
  case "${self%/*}" in /*/"${path%/}"|[A-Za-z]:*/"${path%/}") ;; *) [ "$path" -ef "${self%/*}" ] || return 0;; esac
  # The team's hook may call the kit's (the adoption's report says how): that second time only the kit's part runs. So it
  # is too when the team's hook starts git again for a hook of the same name here (a pre-push that pushes to a mirror).
  # The mark holds a number and not the path: Git Bash rewrites a path in a variable on the way through a Windows program.
  mark="$name $(cd "$common" 2>/dev/null && pwd -P | cksum)"
  if [ "${UAK_OWN_HOOK:-}" = "$mark" ]; then own_hook_again "$name"; return 0; fi
  # A hook that clears its environment (env -i) loses the mark: the third time in one chain of processes ends it too. Why
  # (2026-12-24): without an end, such a chain made 12,000 processes in five minutes.
  [ "$(own_hook_depth "$name")" -lt 3 ] || { own_hook_again "$name"; return 0; }
  export UAK_OWN_HOOK="$mark" UAK_OWN_PUSH="${UAK_PUSH_NOW:-}"
  # env, not bash itself: a file with no `#!` line goes to sh, as git does it. env reads a path with = as a setting.
  case "$hook" in *=*) "$hook" "$@";; *) env "$hook" "$@";; esac
}

# The own hook is running and is left out this time. An own pre-push that starts a push of its own is told, since that push
# goes without it; one that hands its own push on to the kit's (the same remote and refs) leaves nothing out.
own_hook_again() {
  [ "$1" = pre-push ] && [ "${UAK_OWN_PUSH:-}" != "${UAK_PUSH_NOW:-}" ] || return 0
  printf '%s\n' "pre-push: your own pre-push in .git/hooks is running already, so it is not run again for this push; the kit's checks are" >&2
}

# How many processes from this one up run the NAME hook through this file, this one counted: ps, and /proc where ps does
# not say it (Git Bash, busybox). A shell given the same words as text (bash -c '…') is not one of them.
own_hook_depth() {
  local n=0 p=$$ word= up= line=
  [ -r "/proc/$$/ppid" ] ||
    n=$(ps -A -ww -o pid= -o ppid= -o args= 2>/dev/null | LC_ALL=C awk -v me="$$" -v what="own-hooks.sh run ${1:-} " '
      { up[$1] = $2; if ($3 ~ /bash(\.exe)?$/ && $4 !~ /^-/ && index($0, what)) hit[$1] = 1 }
      END { while (me > 1 && !(me in seen)) { seen[me] = 1; if (me in hit) c++; me = up[me] } print c + 0 }')
  if [ "${n:-0}" = 0 ] && [ -r "/proc/$$/cmdline" ]; then
    n=0
    while [ "${p:-1}" -gt 1 ] 2>/dev/null && [ "$n" -lt 9 ]; do
      line=; while IFS= read -r -d '' word; do line="$line$word "; done 2>/dev/null < "/proc/$p/cmdline"
      case "${line%% *}|${line#* }" in
        *"|-"*) ;;
        *"bash|"*"own-hooks.sh run ${1:-} "*|*"bash.exe|"*"own-hooks.sh run ${1:-} "*) n=$((n + 1));;
      esac
      up=
      if [ -r "/proc/$p/ppid" ]; then { read -r up < "/proc/$p/ppid"; } 2>/dev/null
      else while read -r word line; do [ "$word" != PPid: ] || { up=$line; break; }; done 2>/dev/null < "/proc/$p/status"; fi
      [ "$up" != "$p" ] || break
      p=$up
    done
  fi
  printf '%s\n' "${n:-0}"
}

# The pilot is judged by plan_pilot_check (lib/plan.sh, UAK-340), the one that plan, claim and extend ask, so a value they
# cannot use is none here either. Why (review of UAK-339): `./`, `server/**` or `/server/` was read here as a list that
# holds no file, and the refusal on the base was off in silence. That function reads coord-source in $TXROOT and the
# base's tree; here they are the PROJECT.md of this checkout and HEAD.
own_pilot() (
  top=$(git rev-parse --show-toplevel 2>/dev/null) && [ -f "$top/.uak/PROJECT.md" ] || exit 0
  LC_ALL=C grep -q 'Pilot-Paths:' "$top/.uak/PROJECT.md" || exit 0
  # Judging costs some processes an entry (2026-12-25: 60 KB took 37 s; 135 KB took 132 s, then its list was too long for
  # a command line and the commit passed), so a value past any real pilot is not judged, and the hook refuses as for the
  # whole repository. The line is found as plan_pilot_check finds it: the first with only `-`, `*` and blanks before the key.
  long=$(LC_ALL=C awk '/^[-* ]*Pilot-Paths:/ { n = length($0); e = gsub(/,/, ",") + 1; if (n > 4000 || e > 100) {
      printf "long: its line is %d bytes long, with %d entries; a commit reads at most 4000 bytes and 100 entries (a folder covers all that is in it)\n", n, e }
      exit }' "$top/.uak/PROJECT.md") || long='bad: it could not be read here'
  [ -z "$long" ] || { printf '%s\n' "$long"; exit 0; }
  lib=$(dirname "${BASH_SOURCE[0]}")
  TX=$top; BASE=${UAK_BASE:-main}; TXROOT=; PILOT_STATE=; PILOT_RAW=; PILOT_WHY=
  if [ -f "$lib/backlog.sh" ] && [ -f "$lib/plan.sh" ] && . "$lib/backlog.sh" && . "$lib/plan.sh" &&
     TXROOT=$(mktemp -d "${TMPDIR:-/tmp}/uak-pilot.XXXXXX" 2>/dev/null) && [ -n "$TXROOT" ]; then
    trap 'rm -rf "$TXROOT"' EXIT
    git() { command git -C "$top" ls-tree --full-tree -r -t --name-only -z HEAD; }   # the one git call of that function
    cp "$top/.uak/PROJECT.md" "$TXROOT/coord-source" 2>/dev/null && { plan_pilot_check pilot "" "" || :; }
  fi
  case "$PILOT_STATE" in
    all) ;;
    list) printf 'list\n'; cat "$TXROOT/pilot-paths";;
    bad) printf 'bad (it says "%s"): %s\n' "$PILOT_RAW" "$PILOT_WHY" | LC_ALL=C tr -d '\001-\011\013-\037\177';;
    *) printf 'bad: it could not be read here (the kit'\''s lib/plan.sh or a temporary folder is missing)\n';;
  esac
)

# LIST is folded as Paths fold; so is each name. A name with a byte beyond ASCII goes through normalize_paths itself, its
# characters that mean something there written as a byte no entry can hold; it is printed folded, the rest as they are.
own_staged() {
  local all= wide='' lib=
  [ -n "${1:-}" ] || return 0
  lib=$(dirname "${BASH_SOURCE[0]}")
  all=$(set -o pipefail; git diff --cached --name-only --no-renames -z 2>/dev/null | LC_ALL=C tr '\n\000' '\002\n') || return 1
  wide=$(printf '%s\n' "$all" | LC_ALL=C grep "$(printf '[\200-\377]')" | LC_ALL=C tr ' \t,{}#*?[\\`(' '\002\002\002\002\002\002\002\002\002\002\002\002')
  if [ -n "$wide" ]; then
    . "$lib/backlog.sh" || return 1
    all=$(printf '%s\n' "$all" | LC_ALL=C grep -v "$(printf '[\200-\377]')"; normalize_paths "$wide") || return 1
  fi
  printf '%s\n' "$all" | UAK_PILOT=$1 LC_ALL=C awk '
    BEGIN { n = split(ENVIRON["UAK_PILOT"], inside, "\n") }
    { f = tolower($0); for (i = 1; i <= n; i++) if (inside[i] != "" && (f == inside[i] || index(f, inside[i] "/") == 1)) { print; next } }'
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  set -u
  own_verb=${1:-}; [ "$#" = 0 ] || shift
  case "$own_verb" in
    run) own_hook_run "$@";;
    pilot) own_pilot;;
    staged) own_staged "$@";;
    *) printf '%s\n' "usage: bash own-hooks.sh run NAME SELF [ARG…] | pilot | staged LIST" >&2; exit 2;;
  esac
fi
