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
#    {"version":1,"workflow":OUTFILE,"scan":"clean"|"findings"|"unlisted"|"unverified",
#     "secrets":[{"path","line","rule","exception"}],"odd_names":N,"advice":TEXT}
#    `exception` is the exact command a reviewer runs for a false positive, or null when the kit has no exception for that
#    rule (Slack, Stripe): there the only way out is to rotate the key and take it out of the file. `odd_names` counts
#    findings in a file whose name has a space, a quote or another character the shell would have to escape, or a name that
#    the kit's own secret rules read as a key (secret_like of lib/core.sh): such a name is not shown (it cannot be written byte
#    for byte inside a command, or it is itself a value), the person runs secret-scan --tracked to see it.
#    "unverified": the scan could not run, nothing is known. "unlisted": it ran, failed (exit 1), and listed no finding of the
#    kit's own: a tool it runs (gitleaks, trufflehog) reported something it did not list; the person runs secret-scan --tracked.
# Exit: 0 written and scanned (findings are not an error: they are the list), 2 refused (nothing written), 3 the workflow was
# written but the scan could not run or listed nothing ("scan":"unverified" or "unlisted").
# OUTFILE: a new file in a folder that exists, never a link (-L), and the folder, resolved physically, is the folder as written
# (only ROOT may be reached through a link): a stranger's repository can hold a link, and the file is made with noclobber.
# ROOT is the top folder of its repository: a subfolder would scan (and list) the whole parent repository, and is refused.
# The scan runs with no network and no prompt: --decisions with an empty file (the one flag of secret-scan that skips the fetch
# of refs/heads/claims, which reads the project's own remote.origin.url), askpass, ssh and every git transport switched off.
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
  # noclobber: the open fails when anything is there, a link that appeared after the checks included (O_EXCL), and the
  # same open is the one the awk writes to. Exit 9: nothing was created, so nothing is removed.
  ( set -C; exec 3> "$out" || exit 9
    awk '
    /uak-region:begin product-checks/ { print "      # The team'"'"'s own CI runs the product checks (toolchains, tests, build): this workflow keeps the kit'"'"'s gates only."; skip = 1; next }
    /uak-region:end product-checks/ { skip = 0; next }
    !skip { print }' "$src" >&3 ) 2>/dev/null
  return $?
}

adopt_ci_main() {   # adopt_ci_main ROOT OUTFILE
  local root=${1:-} out=${2:-} here= src= bin= tmp= rc=0 scan=clean odd=0 first=yes dir= written= physical= rw= rp= prefix=
  local line= tok= path= num= rule= cmd= advice= shown=
  if [ -z "$root" ] || [ -z "$out" ] || [ "$#" -gt 2 ]; then
    printf 'usage: bash .uak/bin/lib/adopt_ci.sh ROOT OUTFILE\n' >&2; return 2
  fi
  [ -d "$root" ] || { printf 'adopt_ci: %s is not a folder\n' "$root" >&2; return 2; }
  case "$out" in *'"'*|*$'\n'*|*$'\r'*) printf 'adopt_ci: the output path has a quote or a line break\n' >&2; return 2;; esac
  [ ! -L "$out" ] || { printf 'adopt_ci: %s is a link: the output is a new file, never written through a link\n' "$out" >&2; return 2; }
  [ ! -e "$out" ] || { printf 'adopt_ci: %s exists: it is never written over\n' "$out" >&2; return 2; }
  # The folder of the output, as written and as it is on disk: they must be one path. Only ROOT may be reached through a link
  # (its written form is replaced by its physical one before the comparison).
  dir=$(dirname -- "$out")
  [ -d "$dir" ] || { printf 'adopt_ci: the folder %s does not exist: make it first, the output is a new file in it\n' "$dir" >&2; return 2; }
  written=$(cd "$dir" 2>/dev/null && pwd) && physical=$(cd -P "$dir" 2>/dev/null && pwd -P) &&
    rw=$(cd "$root" 2>/dev/null && pwd) && rp=$(cd -P "$root" 2>/dev/null && pwd -P) ||
    { printf 'adopt_ci: the folder of %s cannot be entered\n' "$out" >&2; return 2; }
  case "$written" in "$rw") written=$rp;; "$rw"/*) written=$rp${written#"$rw"};; esac
  if [ "$written" != "$physical" ]; then
    printf 'adopt_ci: the folder of %s goes through a link (it is %s on disk): give the physical path, nothing is written through a link\n' "$out" "$physical" >&2
    return 2
  fi
  prefix=$(cd "$root" && git rev-parse --show-prefix 2>/dev/null) || prefix=
  if [ -n "$prefix" ]; then
    printf 'adopt_ci: %s is a subfolder of a repository (%s): run it on the repository'"'"'s top folder, the scan would list the whole repository as this folder'"'"'s\n' "$root" "${prefix%/}" >&2
    return 2
  fi
  shown=$out   # JSON: a Windows path has backslashes, each written twice
  case "$shown" in *'\'*) shown=$(printf '%s' "$shown" | sed 's/\\/\\\\/g');; esac
  here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd) || return 2
  src=$here/../../../.github/workflows/uak.yml
  bin=$here/..
  adopt_ci_workflow "$src" "$out" || {
    rc=$?
    if [ "$rc" = 9 ]; then printf 'adopt_ci: %s could not be created as a new file (something is there now): nothing was written\n' "$out" >&2
    else rm -f "$out"; fi
    return 2
  }
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/uak-adopt-ci.XXXXXX") || { rm -f "$out"; return 2; }
  # The scan runs in ROOT, here and nowhere else. With a finding, secret-scan reads the recorded exceptions from the claims
  # branch of the project's own remote.origin.url (a fetch: network, ssh, a command of an ext:: URL, a password prompt) unless
  # it is given --decisions FILE: an empty file, so an adopted project (no claims branch yet) lists every finding. Besides,
  # for this process only: no prompt, no askpass, an ssh that fails at once, every git transport off (also the ones the
  # project's config would switch on: protocol.ext.allow), and core.fsmonitor, a program the project names that git runs on
  # every index read, off (git 2.31+ reads COUNT/KEY/VALUE, every version reads PARAMETERS).
  : > "$tmp/none"
  ( cd "$root" && GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=true SSH_ASKPASS=true GIT_SSH_COMMAND=false GIT_SSH=false \
      GIT_CONFIG_COUNT=8 GIT_CONFIG_KEY_0=core.fsmonitor GIT_CONFIG_VALUE_0=false \
      GIT_CONFIG_KEY_1=protocol.allow GIT_CONFIG_VALUE_1=never GIT_CONFIG_KEY_2=protocol.ext.allow GIT_CONFIG_VALUE_2=never \
      GIT_CONFIG_KEY_3=protocol.file.allow GIT_CONFIG_VALUE_3=never GIT_CONFIG_KEY_4=protocol.http.allow GIT_CONFIG_VALUE_4=never \
      GIT_CONFIG_KEY_5=protocol.https.allow GIT_CONFIG_VALUE_5=never GIT_CONFIG_KEY_6=protocol.ssh.allow GIT_CONFIG_VALUE_6=never \
      GIT_CONFIG_KEY_7=protocol.git.allow GIT_CONFIG_VALUE_7=never \
      GIT_CONFIG_PARAMETERS="'core.fsmonitor=false' 'protocol.allow=never' 'protocol.ext.allow=never' 'protocol.file.allow=never' 'protocol.http.allow=never' 'protocol.https.allow=never' 'protocol.ssh.allow=never' 'protocol.git.allow=never'" \
      bash "$bin/secret-scan" --tracked --decisions "$tmp/none" ) > "$tmp/out" 2> "$tmp/err" < /dev/null || rc=$?
  advice='A real key is rotated at the service that issued it and taken out of the file: an exception does not make it safe, and the history keeps it. An exception is only for a false positive (a test value, a documented example); the reviewer who runs the command is not the owner of the task whose Paths hold the file.'
  : > "$tmp/items"
  UAK_BIN=$bin . "$bin/lib/core.sh"   # secret_like, the one reader of the kit's secret shapes for text (a function: nothing runs)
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
      # A name the kit's own rules read as a key is a value: counted, never shown (secret_like reads the text, no second list).
      if printf '%s\n' "$path" | secret_like > /dev/null; then odd=$((odd + 1)); continue; fi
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
    # The scan ran and failed with no finding of the kit's own (a tool it runs reported something it did not list): not
    # "findings", and never "clean".
    if [ "$first" = yes ] && [ "$odd" = 0 ]; then scan=unlisted; fi
  fi
  if [ "$odd" != 0 ]; then
    advice="$advice $odd finding(s) are counted and not shown (a file name with a space or a quote, or a name that is itself a key): run bash .uak/bin/secret-scan --tracked in the project to see them."
  fi
  printf '{"version":1,"workflow":"%s","scan":"%s","secrets":[' "$shown" "$scan"
  cat "$tmp/items"
  printf '],"odd_names":%s,"advice":"%s"}\n' "$odd" "$advice"
  case "$scan" in
    unverified) printf 'adopt_ci: secret-scan could not scan this project (exit %s), so there is no list and nothing is known about its files: run bash .uak/bin/secret-scan --tracked yourself\n' "$rc" >&2;;
    unlisted) printf 'adopt_ci: the scan ran and failed (exit %s) but listed no finding of its own: something it did not list (a tool it runs, such as gitleaks, or a file it could not read), so there is no list to show: run bash .uak/bin/secret-scan --tracked yourself\n' "$rc" >&2;;
  esac
  rm -rf "$tmp"
  case "$scan" in unverified|unlisted) return 3;; esac
  return 0
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  set -u
  adopt_ci_main "$@"
  exit $?
fi
