#!/usr/bin/env bash
# The CI step of adopting a project that already exists (UAK-338). Bash 3.2+, Git and POSIX tools; no Python, no jq.
#
#   bash .uak/bin/lib/adopt_ci.sh ROOT OUTFILE
#
# 1. Writes the kit's workflow without its product checks to OUTFILE (a new file: one that exists is refused). The kit's
#    kit/.github/workflows/uak.yml holds the toolchain and product steps between `# uak-region:begin product-checks` and
#    `# uak-region:end product-checks`; here that part is one comment line that says the team's CI runs the product checks.
#    The secrets, AI-line, kit-syntax and graph steps stay. The source is the workflow beside this script (the package's, or
#    the installed project's own copy when it runs from a project).
# 2. Runs `secret-scan --tracked` once in ROOT and prints ONE JSON line, never a value:
#    {"version":1,"workflow":OUTFILE,"scan":"clean"|"findings"|"unverified",
#     "secrets":[{"path","line","rule","exception"}],"odd_names":N,"advice":TEXT}
#    `exception` is the exact command a reviewer runs for a false positive, or null when the kit has no exception for that
#    rule (Slack, Stripe): there the only way out is to rotate the key and take it out of the file. `odd_names` counts
#    findings in a file whose name has a space, a quote or another character the shell would have to escape: such a name is
#    not shown (it cannot be written byte for byte inside a command), the person runs secret-scan --tracked to see it.
# Exit: 0 written and scanned (findings are not an error: they are the list), 2 refused (nothing written), 3 the workflow was
# written but the scan could not run ("scan":"unverified").
# It reads the project the way secret-scan does (git ls-files, git grep --cached: no filter, hook or textconv of the project).
# Sourced by a test under `bash -u` it defines functions and runs nothing.

# One finding line of secret-scan's standard error, "SECRET_FOUND: PATH:LINE RULE" (PATH as printf %q wrote it).
adopt_ci_plain() { case "$1" in ''|-*|*[!A-Za-z0-9_./@+-]*) return 1;; esac; return 0; }

adopt_ci_workflow() {   # adopt_ci_workflow SOURCE OUTFILE
  local src=${1:-} out=${2:-} b= e=
  [ -f "$src" ] || { printf 'adopt_ci: the kit workflow %s is missing\n' "${src:-?}" >&2; return 2; }
  b=$(grep -c 'uak-region:begin product-checks' "$src"); e=$(grep -c 'uak-region:end product-checks' "$src")
  if [ "$b" != 1 ] || [ "$e" != 1 ]; then
    printf 'adopt_ci: %s must hold the product-checks begin and end markers once each (found %s and %s)\n' "$src" "$b" "$e" >&2
    return 2
  fi
  awk '
    /uak-region:begin product-checks/ { print "      # The team'"'"'s own CI runs the product checks (toolchains, tests, build): this workflow keeps the kit'"'"'s gates only."; skip = 1; next }
    /uak-region:end product-checks/ { skip = 0; next }
    !skip { print }' "$src" > "$out"
}

adopt_ci_main() {   # adopt_ci_main ROOT OUTFILE
  local root=${1:-} out=${2:-} here= src= bin= tmp= rc=0 scan=clean odd=0 first=yes
  local line= tok= path= num= rule= cmd= advice= shown=
  if [ -z "$root" ] || [ -z "$out" ] || [ "$#" -gt 2 ]; then
    printf 'usage: bash .uak/bin/lib/adopt_ci.sh ROOT OUTFILE\n' >&2; return 2
  fi
  [ -d "$root" ] || { printf 'adopt_ci: %s is not a folder\n' "$root" >&2; return 2; }
  [ ! -e "$out" ] || { printf 'adopt_ci: %s exists: it is never written over\n' "$out" >&2; return 2; }
  case "$out" in *'"'*|*$'\n'*|*$'\r'*) printf 'adopt_ci: the output path has a quote or a line break\n' >&2; return 2;; esac
  shown=$out   # JSON: a Windows path has backslashes, each written twice
  case "$shown" in *'\'*) shown=$(printf '%s' "$shown" | sed 's/\\/\\\\/g');; esac
  here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd) || return 2
  src=$here/../../../.github/workflows/uak.yml
  bin=$here/..
  adopt_ci_workflow "$src" "$out" || { rm -f "$out"; return 2; }
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/uak-adopt-ci.XXXXXX") || { rm -f "$out"; return 2; }
  # The scan runs in ROOT; its decisions file comes from the project's own claims branch when it has one.
  # core.fsmonitor is a program the project names, and git runs it on every index read: switched off for this one scan,
  # on the command-line level of git's configuration (git 2.31+ reads COUNT/KEY/VALUE, every version reads PARAMETERS).
  ( cd "$root" && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.fsmonitor GIT_CONFIG_VALUE_0=false \
      GIT_CONFIG_PARAMETERS="'core.fsmonitor=false'" bash "$bin/secret-scan" --tracked ) > "$tmp/out" 2> "$tmp/err" < /dev/null || rc=$?
  advice='A real key is rotated at the service that issued it and taken out of the file: an exception does not make it safe, and the history keeps it. An exception is only for a false positive (a test value, a documented example); the reviewer who runs the command is not the owner of the task whose Paths hold the file.'
  : > "$tmp/items"
  case "$rc" in
    0) scan=clean;;
    1) scan=findings;;
    *) scan=unverified;;
  esac
  if [ "$scan" = findings ]; then
    while IFS= read -r line; do
      case "$line" in 'SECRET_FOUND: '*) ;; *) continue;; esac
      tok=${line#SECRET_FOUND: }; rule=${tok##* }; tok=${tok% *}
      num=${tok##*:}; path=${tok%:*}
      case "$num" in ''|*[!0-9]*) odd=$((odd + 1)); continue;; esac
      adopt_ci_plain "$path" || { odd=$((odd + 1)); continue; }
      case "$rule" in *[!A-Z0-9_]*|'') odd=$((odd + 1)); continue;; esac
      case "$rule" in
        SEC_ENV|SEC_PRIVATE_KEY|SEC_CLOUD_ACCESS|SEC_CLOUD_SECRET|SEC_GITHUB|SEC_ANTHROPIC|SEC_OPENAI)
          cmd="bash .uak/bin/uak secret-exception TASK-ID --path $path --rule $rule --reason \\\"why it is a false positive\\\""
          cmd="\"$cmd\"";;
        *) cmd=null;;
      esac
      [ "$first" = yes ] || printf ',' >> "$tmp/items"
      first=no
      printf '{"path":"%s","line":%s,"rule":"%s","exception":%s}' "$path" "$num" "$rule" "$cmd" >> "$tmp/items"
    done < "$tmp/err"
    # A scan that failed with no finding of the kit's own (an external tool, an unreadable file) is not "findings".
    if [ "$first" = yes ] && [ "$odd" = 0 ]; then scan=unverified; fi
  fi
  printf '{"version":1,"workflow":"%s","scan":"%s","secrets":[' "$shown" "$scan"
  cat "$tmp/items"
  printf '],"odd_names":%s,"advice":"%s"}\n' "$odd" "$advice"
  [ "$scan" != unverified ] ||
    printf 'adopt_ci: secret-scan did not give a list (exit %s), so nothing was checked: run bash .uak/bin/secret-scan --tracked yourself\n' "$rc" >&2
  rm -rf "$tmp"
  if [ "$scan" = unverified ]; then return 3; fi
  return 0
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  set -u
  adopt_ci_main "$@"
  exit $?
fi
