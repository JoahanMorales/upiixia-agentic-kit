#!/usr/bin/env bash
# The team's own git hooks beside the kit's, and the pilot as the hooks read it (UAK-339). Why (2026-12-15): in a project
# with its own .git/hooks/pre-commit, `doctor --fix` set core.hooksPath to the kit's folder and the team's hook stopped
# running with no word; and the kit's pre-commit refused a teammate's usual commit on main in the whole repository.
# Run by kit/.githooks/*, from the folder git gives a hook (the top of the working tree). It works for a hook of any name:
#   bash own-hooks.sh run NAME SELF [ARG…]  the team's NAME hook, with the ARGs and this standard input; its exit code, or 0
#                                           when there is none to run. SELF is the kit's hook that asks ($0 there).
#   bash own-hooks.sh pilot                 Pilot-Paths of .uak/PROJECT.md; nothing without the key or with - (no pilot)
#   bash own-hooks.sh staged LIST           the staged files inside LIST, one per line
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
  [ -n "$path" ] && [ "$path" -ef "${self%/*}" ] || return 0
  # The team's hook may call the kit's (the adoption's report says how): that second time only the kit's part runs. So it
  # is too when the team's hook starts git again for a hook of the same name here (a pre-push that pushes to a mirror).
  # The mark holds a number and not the path: Git Bash rewrites a path in a variable on the way through a Windows program.
  mark="$name $(cd "$common" 2>/dev/null && pwd -P | cksum)"
  [ "${UAK_OWN_HOOK:-}" != "$mark" ] || return 0
  # A hook that clears its environment (env -i) loses the mark: the third time in one chain of processes ends it too. Why
  # (2026-12-24): without an end, such a chain made 12,000 processes in five minutes.
  [ "$(own_hook_depth "$name")" -lt 3 ] || return 0
  export UAK_OWN_HOOK="$mark"
  # env, not bash itself: a file with no `#!` line goes to sh, as git does it. env reads a path with = as a setting.
  case "$hook" in *=*) "$hook" "$@";; *) env "$hook" "$@";; esac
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

own_pilot() {
  local top= CFG=
  top=$(git rev-parse --show-toplevel 2>/dev/null) && [ -f "$top/.uak/PROJECT.md" ] || return 0
  . "$(dirname "${BASH_SOURCE[0]}")/config.sh" || return 0
  uak_cfg_var "$top/.uak/PROJECT.md" Pilot-Paths
  case "$CFG" in ''|-) ;; *) printf '%s\n' "$CFG";; esac
}

# Entries as Paths reads them: ./ and a last / drop, letter case folds, an entry is the file or the folder of that name.
own_staged() {
  [ -n "${1:-}" ] || return 0
  git diff --cached --name-only --no-renames -z 2>/dev/null | tr '\000' '\n' | UAK_PILOT=$1 LC_ALL=C awk '
    BEGIN { n = split(tolower(ENVIRON["UAK_PILOT"]), raw, ",")
      for (i = 1; i <= n; i++) { e = raw[i]; gsub(/^[ \t]+|[ \t]+$/, "", e); while (e ~ /^\.\//) e = substr(e, 3)
        sub(/\/+$/, "", e); if (e != "") inside[++m] = e } }
    { f = tolower($0); for (i = 1; i <= m; i++) if (f == inside[i] || index(f, inside[i] "/") == 1) { print; next } }'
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
