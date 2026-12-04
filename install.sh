#!/usr/bin/env bash
# UPIIXIA Agentic Kit installer.
#   bash install.sh --wizard [TARGET] [--no-open]   local visual setup, before installation choices
#   ... --mode M [--wizard|--terminal] TARGET        answer the end-of-install question (browser or terminal) beforehand
#   bash install.sh --mode sprint|marathon [--stack fastapi-react|nextjs|django|go|expo|python-data|ai-agent|spring-boot|none]
#                   [--harness claude,codex,cursor,gemini] [--skills ai,tdd,taste] [--no-blackbox] [--no-mcp|--mcp] [--solo] [--with-tests] [--update] TARGET
# Never overwrites your files: if AGENTS.md, CLAUDE.md, settings.json… already exist and differ,
# the kit's version is written as <file>.uak-new for you to merge. A file that is an earlier kit version nobody
# edited (its hash is in .uak/settings/known-files.txt) is simply updated.
# --update replaces only the engine (.uak/bin, docs, modes, templates, settings, stacks) and keeps PROJECT.md, TASKS.md and OWNERS.md.
# A light install (UAK-127): the kit's own protocol tests (.uak/tests, 111 files) stay in the kit's repository (--with-tests
# installs them) and the skill library is not copied: only the skills the mode, stack and --skills ask for are placed, and
# `uak skill add NAME` brings one more. --update removes the kit's test and library files it recognizes by hash; yours stay.
# Harnesses: Claude Code (.claude), Codex (.codex), Cursor (.cursor), Gemini CLI (.gemini) all get
# tiered subagents (fast / balanced / strong) and, where the harness has hooks, the same guard.
# --solo (one human on the repo): reviews happen on claims between agent identities (Review-Mode: claims), because GitHub
# never lets a PR's author approve it; in marathon the human still merges every PR.
# --no-mcp leaves out the optional MCP server config (.mcp.json, .cursor/mcp.json and the uak blocks of
# .codex/config.toml and .gemini/settings.json): agents use the uak CLI through Bash, which works the same. An --update
# keeps that choice (no MCP config in the project = none); --mcp adds the server back.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
# A path in a command we print is single-quoted (a ' inside becomes '\''): pasted, it is one word whatever the folder is
# called ($HOME, backticks, a quote, a newline). The x keeps a trailing newline of the name.
shq() { _q=$(printf '%sx' "$1" | sed "s/'/'\\\\''/g"); printf "'%s'" "${_q%x}"; }
kit="$here/kit"
# Visual setup: the wizard runs the installer and uak start with this same Bash. Used by the first-argument form below
# (before installing) and by the end-of-install choice (UAK-161).
run_wizard() { # TARGET [--no-open]: replaces this process on success
  # Git Bash: Python needs the Windows path (C:/.../bash.exe), not /usr/bin/bash.
  UAK_SETUP_BASH=${BASH:-}
  if command -v cygpath >/dev/null 2>&1 && [ -n "$UAK_SETUP_BASH" ]; then UAK_SETUP_BASH=$(cygpath -m "$UAK_SETUP_BASH"); fi
  export UAK_SETUP_BASH
  for runtime in python3 python py; do
    if "$runtime" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then
      exec "$runtime" "$kit/.uak/bin/lib/setup.py" "$@"
    fi
  done
  return 2
}
# `--wizard` first and no --mode: the wizard before installing (opt-in; CI, --update and existing commands never launch
# a server). With --mode it only answers the question at the end of the install.
wizard_first=yes
for a in "$@"; do case "$a" in --mode) wizard_first=no;; esac; done
if [ "${1:-}" = --wizard ] && [ "$wizard_first" = yes ]; then
  shift
  run_wizard "$@" || { printf '%s\n' 'Visual setup needs Python 3.8+. Install Python or use install.sh --mode sprint|marathon TARGET.' >&2; exit 2; }
fi
mode= stack=none extra= update=no target= blackbox=on mcp=on mcp_flag= harness=claude,codex,cursor,gemini solo=no with_tests=no choice= no_open=
while [ "$#" -gt 0 ]; do
  # An option missing its value (the last argument) said nothing: `shift 2` failed under set -e (audit, Oct 2026).
  case "$1" in --mode|--stack|--skills|--harness)
    [ "$#" -ge 2 ] && [ -n "$2" ] || { printf '%s needs a value (bash install.sh --help)\n' "$1" >&2; exit 2; };; esac
  case "$1" in
    --mode) mode=${2:-}; shift 2;;
    --stack) stack=${2:-}; shift 2;;
    --skills) extra=${2:-}; shift 2;;
    --update) update=yes; shift;;
    --no-blackbox) blackbox=off; shift;;
    --no-mcp) mcp=off; mcp_flag=off; shift;;
    --mcp) mcp=on; mcp_flag=on; shift;;
    --solo) solo=yes; shift;;
    --with-tests) with_tests=yes; shift;;
    --wizard) case "$choice" in terminal) printf '%s\n' '--wizard and --terminal answer the same question: use one' >&2; exit 2;; esac; choice=browser; shift;;
    --terminal) case "$choice" in browser) printf '%s\n' '--wizard and --terminal answer the same question: use one' >&2; exit 2;; esac; choice=terminal; shift;;
    --no-open) no_open=--no-open; shift;;
    --harness) harness=${2:-}; shift 2;;
    -h|--help) sed -n '2,20p' "$0"; exit 0;;
    -*) printf 'Unknown option: %s\n' "$1" >&2; exit 2;;
    *) target=$1; shift;;
  esac
done
case "$mode" in sprint|marathon) ;; *) printf '%s\n' 'Missing --mode sprint|marathon (the human chooses; there is no default):' \
  '  sprint   = hackathon, demo day or prototype with a deadline: speed, auto-merge after review, a stunning frontend' \
  '  marathon = real product with users after launch: specs, security reviews, human merges, CI' >&2; exit 2;; esac
[ -n "$target" ] || { printf '%s\n' 'Missing TARGET (root of a Git repository)' >&2; exit 2; }
target=$(cd "$target" && pwd)
git -C "$target" rev-parse --show-toplevel >/dev/null 2>&1 || { printf '%s\n' "$target is not a Git repository (git init first)" >&2; exit 2; }
# The kit lives at the repository root: hooks, the MCP alias and core.hooksPath all resolve .uak from there. Why
# (audit, Oct 2026): an install into apps/web exited 0 and the secret scan never ran (a commit of a key went in).
top=$(cd "$(git -C "$target" rev-parse --show-toplevel)" && pwd -P)
[ "$(cd "$target" && pwd -P)" = "$top" ] || { printf '%s\n' "$target is inside the repository $top; install at its root: install.sh --mode $mode $top" >&2; exit 2; }
# --update keeps the mode the humans chose: another --mode would swap settings and permissions under a PROJECT.md
# that still says the old one (audit: marathon got sprint's auto-merge permissions).
if [ "$update" = yes ] && [ -f "$target/.uak/PROJECT.md" ]; then
  . "$kit/.uak/bin/lib/config.sh"; was=$(uak_cfg "$target/.uak/PROJECT.md" Mode)
  [ -z "$was" ] || [ "$was" = "$mode" ] || { printf '%s\n' "This project is Mode: $was (.uak/PROJECT.md); update with --mode $was. Changing the mode is a human decision: edit PROJECT.md first." >&2; exit 2; }
fi
# --update after --no-mcp: an install without any MCP config stays without one (the update added .mcp.json and the
# MCP blocks back, audit Oct 2026). --mcp brings them back on purpose.
if [ "$update" = yes ] && [ -z "$mcp_flag" ] && [ -d "$target/.uak/bin" ] && [ ! -f "$target/.mcp.json" ] &&
   [ ! -f "$target/.cursor/mcp.json" ] && ! grep -qs '^\[mcp_servers\.uak\]' "$target/.codex/config.toml" &&
   ! grep -qs '"mcpServers"' "$target/.gemini/settings.json"; then
  mcp=off; printf '%s\n' "MCP server: kept off (this project was installed with --no-mcp; --mcp adds it)"
fi
for h in $(printf '%s' "$harness" | tr ',' ' '); do case "$h" in claude|codex|cursor|gemini) ;; *) printf 'Unknown harness: %s (claude, codex, cursor, gemini)\n' "$h" >&2; exit 2;; esac; done
has() { case ",$harness," in *",$1,"*) return 0;; *) return 1;; esac; }
[ "$stack" = none ] || [ -d "$kit/.uak/stacks/$stack" ] || { printf 'Unknown stack: %s (available: %s)\n' "$stack" "$(ls "$kit/.uak/stacks" | tr '\n' ' ')" >&2; exit 2; }

say() { printf '%s\n' "$*"; }
# An earlier version the kit shipped, unedited. Why: an update from v5.0 left 16 .uak-new files nobody had touched,
# settings.json among them, so the new hooks never reached the project.
known() { [ -f "$1" ] && grep -qx "$(git hash-object -- "$1" 2>/dev/null)" "$kit/.uak/settings/known-files.txt" 2>/dev/null; }
put() { # put SRC DEST: copy if missing; an unedited earlier kit version is updated; edited by you: DEST.uak-new
  mkdir -p "$(dirname "$2")"
  if [ ! -e "$2" ]; then cp "$1" "$2"; say "  + ${2#$target/}"
  elif cmp -s "$1" "$2"; then :
  elif known "$2"; then cp "$1" "$2"; rm -f "$2.uak-new"; say "  ^ ${2#$target/} updated (an earlier kit version, unedited)"
  else cp "$1" "$2.uak-new"; say "  ~ ${2#$target/} exists: merge ${2#$target/}.uak-new"
  fi
}
# Claude Code's settings, with LF whatever the kit clone's line endings are, and the setting that keeps Claude Code's name
# out of commits and pull requests (`attribution`, code.claude.com/docs/en/settings-reference). A file the team edited
# still gets the kit's version as .uak-new, and gains that one key in place (settings_merge.py keeps every other line of
# theirs, and a value they set). Why (UAK-246, harvest of 2026-12-03): 10 of 19 repositories had AI trailers in their
# commits; the key reached no team that had edited its settings, and a Windows clone wrote the file with CRLF.
# A link (a shared settings file) gets the key in its target and stays a link; a dangling link or a read-only file is left
# as it is, with the reason (review of UAK-246: the merge replaced the link with a file and said "added").
putsettings() { # putsettings SRC DEST
  tr -d '\r' < "$1" > "$keep/settings.json"
  _rel=${2#$target/}; _src=.uak/settings/${1##*/}
  if [ -L "$2" ] && [ ! -e "$2" ]; then cp "$keep/settings.json" "$2.uak-new"; say "  ~ $_rel exists: merge $_rel.uak-new"
  elif [ ! -e "$2" ] || cmp -s "$keep/settings.json" "$2" || known "$2"; then put "$keep/settings.json" "$2"; return
  else put "$keep/settings.json" "$2"
  fi
  _fix="python3 .uak/bin/lib/settings_merge.py $_src $_rel"
  _in=; [ ! -L "$2" ] || _in=" (in the file it links to)"
  for _py in python3 python py; do
    "$_py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1 || continue
    _st=0; _why=$(cd "$target" && "$_py" "$kit/.uak/bin/lib/settings_merge.py" "$keep/settings.json" "$_rel" 2>&1 >/dev/null) || _st=$?
    case "$_st" in
      0) say "  + $_rel: attribution added$_in (Claude Code leaves its name out of commits and pull requests); the rest of yours is unchanged";;
      3) ;;
      2) say "  ! $_rel is not valid JSON, so the attribution setting was not added: Claude Code will name itself in commits and pull requests. Fix the file, then run: $_fix";;
      5) say "  ! $_rel: ${_why#"$_rel: "} and the attribution setting was not added: Claude Code will name itself in commits and pull requests. Fix that, then run: $_fix";;
      *) say "  ! the attribution setting could not be added to $_rel: Claude Code will name itself in commits and pull requests. Run: $_fix (it says why)";;
    esac
    return 0
  done
  grep -qs '"attribution"' "$2" ||
    say "  ! $_rel has no attribution setting and there is no Python 3.8+ here to add it: Claude Code will name itself in commits and pull requests. With Python, run: $_fix (or copy the attribution block from $_rel.uak-new)"
}
drop() { # drop FILE...: the other mode's kit files, only when they are the kit's (yours stay)
  for f in "$@"; do
    if [ -f "$f" ] && { cmp -s "$kit/${f#$target/}" "$f" || known "$f"; }; then rm -f "$f"; fi
  done
}
nomcp() { # nomcp SRC: SRC without its uak MCP server block (both blocks are last in their file)
  case "$1" in
    *.toml) awk '/^# The harness as native tools/{exit} {print}' "$1" | sed -e :a -e '/^\n*$/{$d;N;ba' -e '}';;
    *.json) awk '/^  "mcpServers": \{/{sub(/,$/, "", prev); print prev; print "}"; done=1; exit} NR>1{print prev} {prev=$0} END{if(!done)print prev}' "$1";;
  esac
}
putmcp() { # putmcp SRC DEST: put, minus the MCP server block with --no-mcp
  if [ "$mcp" = on ]; then put "$1" "$2"; return; fi
  t=$(mktemp); nomcp "$1" > "$t"; put "$t" "$2"; rm -f "$t"
}
# Python's bytecode is never the kit's: another test file of the kit's own smoke writes it into the source folders while
# an install reads them (UAK-193: 270 files against a bound of 270). It is left out of the copy by name, never deleted
# from the source (another process may be importing it) and never copied-then-removed (a file made in between would stay).
# The list of what to copy is made first (find leaves out __pycache__ and *.pyc by name), then tar archives exactly that list:
# tar never scans a folder another process is writing into, so a .pyc created meanwhile is neither copied nor reported as
# "file changed as we read it" (GNU tar exits 1 on that, as it does for a real error with bsdtar). Archive and unpack are two
# steps with their own exit status: a file the source cannot give or a folder the project cannot take stops the install (a pipe
# `tar | tar` reports only the last status, and `set -o pipefail` or PIPESTATUS would tie this to one shell). A failed copy
# removes the half-written DEST. POSIX find and tar both ways (Git Bash, macOS bsdtar); tar also unpacks the pinned skill below.
copytree() { # copytree SRC DEST: SRC's files into DEST (made if missing), without __pycache__ or *.pyc; 1 and a message on failure
  _ar="$keep/copytree.tar"; _ls="$keep/copytree.lst"
  if mkdir -p -- "$2" && (cd -- "$1" && find . -name __pycache__ -prune -o ! -type d ! -name '*.pyc' -print > "$_ls") &&
     { [ ! -s "$_ls" ] || { (cd -- "$1" && tar -cf "$_ar" -T "$_ls") && (cd -- "$2" && tar -xf "$_ar"); }; }; then
    rm -f "$_ar" "$_ls"; return 0
  fi
  rm -rf -- "$2"; rm -f "$_ar" "$_ls"
  printf 'could not copy %s into the project (see the message above); the install is incomplete, fix the cause and run it again\n' "${1#"$kit"/}" >&2
  return 1
}
putdir() { (cd "$1" && find . -name __pycache__ -prune -o -type f ! -name '*.pyc' -print) | while IFS= read -r f; do put "$1/${f#./}" "$2/${f#./}"; done; }

say "UPIIXIA Agentic Kit → $target (mode $mode, stack $stack${extra:+, skills $extra})"
if [ -d "$target/.uak/bin" ] && [ "$update" = no ]; then
  say "The target already has .uak/. Use --update to refresh the engine." >&2; exit 2
fi
command -v tar >/dev/null 2>&1 || { say "tar is not installed: the installer copies the kit's folders with it (Git for Windows and macOS ship one)." >&2; exit 2; }
mkdir -p "$target/.uak"
# Until the last step succeeds the install is not complete, and says so on disk: setup reads .uak/INSTALLING after a
# restart too. Why (UAK-171): a failed install had already copied .uak/ and VERSION, and a restarted setup read
# those files as "installed". An install from before this stamp has none and stays installed.
: > "$target/.uak/INSTALLING"
# The project's own smoke adapter lives in .uak/bin but is project data: an --update keeps it.
# Why (MLB hackathon): an update deleted .uak/bin/smoke-project and its provenance; the team restored them by hand.
keep=$(mktemp -d)
ext_tmp=
trap 'rm -rf "$keep" "$ext_tmp"' EXIT
# The files this install places or changes, for setup's "Publish the kit to main": ownership is what the installer
# wrote, never a directory prefix (a person's own file under .github/ or .uak/ is not the kit's). Why (UI-005 review):
# publishing by prefix pushed .github/private-note.txt. A snapshot of the kit's paths now, another at the end.
kit_snapshot() {
  (cd "$target" && for p in .uak .claude .codex .cursor .gemini .agents .githooks .github AGENTS.md CLAUDE.md \
     .gitattributes .gitignore .mcp.json; do [ -e "$p" ] && find "$p" -type f ! -path .uak/INSTALLING -exec cksum {} +; done) |
    LC_ALL=C sort   # whole lines: comm compares whole lines (a sort by name made it report unchanged files)
}
kit_snapshot > "$keep/kit-before"
for f in smoke-project .smoke-project.provenance; do [ ! -f "$target/.uak/bin/$f" ] || cp -p "$target/.uak/bin/$f" "$keep/$f"; done
# Kit files this project changed (UAK-259). The six folders below are removed and copied again, so a fix a team made inside
# one of them (iPhone project, v6.9.0: a Swift test recognizer in .uak/bin/lib/tests.sh) went without a word. Before the
# removal, each file is compared with the version the project's .uak/VERSION shipped: its hash comes from .uak/MANIFEST (written
# by every install, below) or, for a project installed before the manifest, from the tag of that version in this kit clone.
# A file that differs from that version and from the new one is named, saved whole under .uak/local-patches/ and, when the clone
# has the shipped file, as a patch against it. Never stops the update. A CRLF copy of an unedited file is not a change.
parts="bin docs modes templates settings stacks"
hashlist() { # hashlist DIR PART...: "<blob hash> <path from DIR>" of the files, as they are (no line-ending conversion); 1 when git could not hash them all
  (_dir=$1; cd "$_dir" && shift && _ds=; for _p in "$@"; do [ ! -d "$_p" ] || _ds="$_ds $_p"; done
   [ -n "$_ds" ] || exit 0
   # shellcheck disable=SC2086
   find $_ds -name __pycache__ -prune -o -type f ! -name '*.pyc' ! -name smoke-project ! -name .smoke-project.provenance -print |
     LC_ALL=C sort > "$keep/hl.names"
   [ -s "$keep/hl.names" ] || exit 0
   # Absolute paths (git hash-object --no-filters --stdin-paths cannot find relative ones from inside a repository), in the
   # form git itself reads: on Windows git.exe is handed this text as it is, so /tmp/x must become C:/.../x (cygpath -m).
   if command -v cygpath >/dev/null 2>&1; then _dir=$(cygpath -m "$_dir"); fi
   awk -v d="$_dir" '{ print d "/" $0 }' "$keep/hl.names" | git hash-object --no-filters --stdin-paths 2>/dev/null | tr -d '\r' > "$keep/hl.hashes" || exit 1
   # one hash per name, each 40 hex digits: anything else and nothing below can be trusted
   [ "$(wc -l < "$keep/hl.names" | tr -d ' ')" = "$(wc -l < "$keep/hl.hashes" | tr -d ' ')" ] || exit 1
   ! grep -qv '^[0-9a-f]\{40\}$' "$keep/hl.hashes" || exit 1
   paste -d ' ' "$keep/hl.hashes" "$keep/hl.names")
}
local_patches() {
  _ver=; [ ! -f "$target/.uak/VERSION" ] || _ver=$(tr -d '\r\n ' < "$target/.uak/VERSION" 2>/dev/null) || _ver=
  case "$_ver" in ''|*[!A-Za-z0-9._-]*) _ver=;; esac
  : > "$keep/shipped"; _have=no
  if [ -s "$target/.uak/MANIFEST" ]; then cp "$target/.uak/MANIFEST" "$keep/shipped"; _have=yes
  elif [ -n "$_ver" ] && git -C "$here" rev-parse -q --verify "refs/tags/v$_ver" >/dev/null 2>&1; then
    _tab=$(printf '\t')
    git -C "$here" ls-tree -r "refs/tags/v$_ver" -- kit/.uak/bin kit/.uak/docs kit/.uak/modes kit/.uak/templates kit/.uak/settings kit/.uak/stacks 2>/dev/null |
      sed -n "s|^[0-9]* blob \([0-9a-f]*\)$_tab""kit/\.uak/|\1 |p" > "$keep/shipped" || true
    [ ! -s "$keep/shipped" ] || _have=yes
  fi
  if [ "$_have" = no ]; then
    if [ -z "$_ver" ]; then _why=".uak/VERSION is missing or unreadable"
    else _why="it has no .uak/MANIFEST and this kit clone has no tag v$_ver"; fi
    _do=
    if [ -n "$_ver" ] && git -C "$here" rev-parse --git-dir >/dev/null 2>&1; then _do=" To check, fetch the tags of this kit clone and run the update again: git -C $(shq "$here") fetch --tags"
    elif [ -n "$_ver" ]; then _do=" To check, update from a Git clone of the kit that has the tag v$_ver (git clone https://github.com/JoahanMorales/upiixia-agentic-kit)."; fi
    say "  ? Could not check this project's kit files for local changes ($_why). This update replaces .uak/bin, docs, modes, templates, settings and stacks: if you changed a file there, copy it now.$_do"
    return 0
  fi
  if ! hashlist "$target/.uak" $parts > "$keep/now"; then
    say "  ? Could not check this project's kit files for local changes (git could not hash them). This update replaces .uak/bin, docs, modes, templates, settings and stacks: if you changed a file there, copy it now."
    return 0
  fi
  : > "$keep/patched"
  awk 'NR==FNR { p = substr($0, 42); e[p] = substr($0, 1, 40); next }
       { p = substr($0, 42); if (!(p in e)) print "- " p; else if (substr($0, 1, 40) != e[p]) print e[p] " " p }' "$keep/shipped" "$keep/now" |
    while IFS= read -r _l; do
      _exp=${_l%% *}; _rel=${_l#* }
      [ "$_rel" != settings/known-files.txt ] || continue
      _mine="$target/.uak/$_rel"
      if [ "$_exp" = - ]; then # not in the shipped version: a file of the team's own, unless the kit has it or the installer puts it there
        [ ! -f "$kit/.uak/$_rel" ] || continue
        [ "$_rel" != bin/smoke-project.example ] || continue   # put below from the stack, after this folder is replaced
        printf '%s %s\n' "$_exp" "$_rel" >> "$keep/patched"; continue
      fi
      _lf=$(tr -d '\r' < "$_mine" | git hash-object --no-filters --stdin 2>/dev/null) || continue
      [ "$_lf" != "$_exp" ] || continue                         # the shipped file with CRLF line endings
      if [ -f "$kit/.uak/$_rel" ]; then
        cmp -s "$kit/.uak/$_rel" "$_mine" && continue           # already the new version
        [ "$(tr -d '\r' < "$kit/.uak/$_rel" | git hash-object --no-filters --stdin 2>/dev/null)" != "$_lf" ] || continue
      fi
      printf '%s %s\n' "$_exp" "$_rel" >> "$keep/patched"
    done
  [ -s "$keep/patched" ] || return 0
  _n=$(wc -l < "$keep/patched" | tr -d ' ')
  _day=$(date +%Y-%m-%d); _name="${_ver:-unknown}-$_day"; _i=1
  while [ -e "$target/.uak/local-patches/$_name" ] || [ -e "$target/.uak/local-patches/$_name.patch" ]; do _i=$((_i + 1)); _name="${_ver:-unknown}-$_day-$_i"; done
  _lp=".uak/local-patches/$_name"
  if [ "$_n" = 1 ]; then say "  ! 1 file in the kit's folders was changed here (it differs from the version this project installed, or is not the kit's):"
  else say "  ! $_n files in the kit's folders were changed here (they differ from the version this project installed, or are not the kit's):"; fi
  _saved=yes; _first=; _patch=
  : > "$keep/patch.out"
  while IFS= read -r _l; do
    _exp=${_l%% *}; _rel=${_l#* }
    if [ "$_exp" = - ]; then say "      .uak/$_rel  (added here: not a kit file)"; else say "      .uak/$_rel"; fi
    if mkdir -p "$target/$_lp/$(dirname "$_rel")" && cp -p "$target/.uak/$_rel" "$target/$_lp/$_rel"; then :; else _saved=no; fi
    [ -n "$_first" ] || _first=$_rel
    if [ "$_exp" != - ] && git -C "$here" cat-file blob "$_exp" > "$keep/old.blob" 2>/dev/null; then
      rm -rf "$keep/pt"; mkdir -p "$keep/pt/a/.uak/$(dirname "$_rel")" "$keep/pt/b/.uak/$(dirname "$_rel")"
      cp "$keep/old.blob" "$keep/pt/a/.uak/$_rel"
      if grep -q "$(printf '\r')" "$keep/old.blob"; then cp "$target/.uak/$_rel" "$keep/pt/b/.uak/$_rel"
      else tr -d '\r' < "$target/.uak/$_rel" > "$keep/pt/b/.uak/$_rel"; fi
      (cd "$keep/pt" && git -c core.autocrlf=false diff --no-index --no-color --no-ext-diff --src-prefix=a/ --dst-prefix=b/ -- "a/.uak/$_rel" "b/.uak/$_rel") |
        sed -e '1,5s|^diff --git a/a/|diff --git a/|' -e '1,5s| b/b/| b/|' -e '1,5s|^--- a/a/|--- a/|' -e '1,5s|^+++ b/b/|+++ b/|' >> "$keep/patch.out" || true
    fi
  done < "$keep/patched"
  if [ "$_saved" = no ]; then
    say "    These could not all be saved under $_lp: copy them yourself before going on, this update replaces them."
  else
    say "    This update replaces .uak/bin, docs, modes, templates, settings and stacks, so the kit's version takes their place. Your versions are saved whole in $_lp/"
  fi
  if [ -s "$keep/patch.out" ] && cp "$keep/patch.out" "$target/$_lp.patch"; then
    say "    and your changes as a patch against the $_ver files: $_lp.patch"
    say "    To apply them to the new files: git -C $(shq "$target") apply $(shq "$_lp.patch")"
    say "    If that does not apply (the kit changed the same lines), compare by hand: git -C $(shq "$target") diff --no-index -- $(shq ".uak/$_first") $(shq "$_lp/$_first")"
  else
    say "    To compare one with the new file: git -C $(shq "$target") diff --no-index -- $(shq ".uak/$_first") $(shq "$_lp/$_first")"
  fi
}
if [ "$update" = yes ] && [ -d "$target/.uak/bin" ]; then local_patches; fi
for part in $parts; do
  rm -rf "$target/.uak/$part"
  copytree "$kit/.uak/$part" "$target/.uak/$part" || exit 1
done
# What this install placed (blob hash and path), for the next update's comparison above. The project's smoke adapter is not listed.
# No manifest is better than a wrong one: when git cannot hash the files, none is written (the next update then says it cannot tell).
if hashlist "$target/.uak" $parts > "$keep/manifest"; then LC_ALL=C sort -k2 "$keep/manifest" > "$target/.uak/MANIFEST"; else rm -f "$target/.uak/MANIFEST"; fi
# The kit's protocol tests and the skill library are not project files (UAK-127: 111 + 114 of 535 files). A file of an
# earlier install goes when its hash is one the kit shipped (known-files.txt); an edited or added one stays, with its folder.
prune_known() { # prune_known DIR
  [ -d "$1" ] || return 0
  find "$1" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
  find "$1" -type f | while IFS= read -r pf; do
    if known "$pf" || grep -qx "$(tr -d '\r' < "$pf" | git hash-object --stdin 2>/dev/null)" "$kit/.uak/settings/known-files.txt" 2>/dev/null; then rm -f "$pf"; fi
  done
  find "$1" -depth -type d -exec rmdir {} \; 2>/dev/null || true
}
if [ "$with_tests" = yes ]; then rm -rf "$target/.uak/tests"; copytree "$kit/.uak/tests" "$target/.uak/tests" || exit 1
  find "$target/.uak/tests" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
  rm -rf "$target/.uak/tests/timings"   # the seconds of each test file: only the kit's CI reads them (UAK-187)
else prune_known "$target/.uak/tests"; fi
prune_known "$target/.uak/skills"
for f in smoke-project .smoke-project.provenance; do [ ! -f "$keep/$f" ] || { cp -p "$keep/$f" "$target/.uak/bin/$f"; say "  = .uak/bin/$f kept (project adapter)"; }; done
cp "$kit/.uak/VERSION" "$target/.uak/VERSION"
# Coach templates: copied on install; on --update they are refreshed too (they are engine text, not project data).
cp "$kit/.uak/reminders.md" "$target/.uak/reminders.md"
chmod +x "$target"/.uak/bin/* 2>/dev/null || true
say "  + .uak/ (engine, modes, templates, docs$([ "$with_tests" = yes ] && printf ', tests'))"
[ -f "$target/.uak/PROJECT.md" ] || { cp "$kit/.uak/templates/PROJECT.$mode.md" "$target/.uak/PROJECT.md"; say "  + .uak/PROJECT.md"; }
[ -f "$target/.uak/OWNERS.md" ] || { cp "$kit/.uak/templates/OWNERS.template.md" "$target/.uak/OWNERS.md"; say "  + .uak/OWNERS.md"; }
if [ "$blackbox" = off ] && grep -q '^Blackbox: on' "$target/.uak/PROJECT.md"; then
  sed 's/^Blackbox: on$/Blackbox: off/' "$target/.uak/PROJECT.md" > "$target/.uak/PROJECT.md.tmp" && mv "$target/.uak/PROJECT.md.tmp" "$target/.uak/PROJECT.md"
fi
if [ "$solo" = yes ] && grep -q '^Review-Mode: gh$' "$target/.uak/PROJECT.md"; then
  sed 's/^Review-Mode: gh$/Review-Mode: claims/' "$target/.uak/PROJECT.md" > "$target/.uak/PROJECT.md.tmp" && mv "$target/.uak/PROJECT.md.tmp" "$target/.uak/PROJECT.md"
  say "  + .uak/PROJECT.md: Review-Mode: claims (--solo: agents review each other on claims; GitHub never lets you approve your own PR)"
fi
# UI-Paths: where screens live for this stack. A task that writes there ships with its screenshots and the design
# critic's verdict (uak done checks them). Why (Hacktoberfest): approvals said "UI not walked in browser" and the
# shipped screens were one template copied ten times.
ui_paths=
case "$stack" in fastapi-react) ui_paths='web/src/';; nextjs) ui_paths='app/, components/, src/app/, src/components/';; expo) ui_paths='app/, components/';; esac
if [ -n "$ui_paths" ] && ! grep -q '^UI-Paths:' "$target/.uak/PROJECT.md" && [ "$update" = yes ]; then
  say "  ! .uak/PROJECT.md: no UI-Paths. To make UI tasks ship with screenshots and the critic's verdict, a human adds: UI-Paths: $ui_paths"
elif [ -n "$ui_paths" ] && ! grep -q '^UI-Paths:' "$target/.uak/PROJECT.md" && grep -q '^Additive-Paths:' "$target/.uak/PROJECT.md"; then
  awk -v v="UI-Paths: $ui_paths" '{ print } /^Additive-Paths:/ && !d { print v; d = 1 }' "$target/.uak/PROJECT.md" > "$target/.uak/PROJECT.md.tmp" &&
    mv "$target/.uak/PROJECT.md.tmp" "$target/.uak/PROJECT.md" && say "  + .uak/PROJECT.md: UI-Paths: $ui_paths (UI tasks ship with screenshots and the design critic's verdict)"
fi
# Test-First: done asks for the red (uak red) and checks the task's named tests. A project from before v5.10 keeps
# warnings only until a human opts in.
if ! grep -q '^Test-First:' "$target/.uak/PROJECT.md" && [ "$update" = yes ]; then
  say "  ! .uak/PROJECT.md: no Test-First (done only warns about a missing red). To require it, a human adds: Test-First: yes"
fi
grep -Eq "^Mode: $mode\$" "$target/.uak/PROJECT.md" || say "  ! .uak/PROJECT.md does not declare 'Mode: $mode' (left unchanged)"

put "$kit/AGENTS.md" "$target/AGENTS.md"
# CLAUDE.md lives in .claude/ (Claude Code reads ./.claude/CLAUDE.md), so the root keeps only AGENTS.md, the file every
# other agent reads there. A root CLAUDE.md that is the kit's own (an older install) moves; a customized one stays.
# Why: a team found the ~12 kit entries at the root invasive.
if has claude; then
  sed 's|^@AGENTS.md$|@../AGENTS.md|' "$kit/CLAUDE.md" > "$keep/CLAUDE.md"
  if [ -f "$target/CLAUDE.md" ] && { cmp -s "$kit/CLAUDE.md" "$target/CLAUDE.md" || known "$target/CLAUDE.md"; }; then
    rm -f "$target/CLAUDE.md"; say "  > CLAUDE.md moved to .claude/CLAUDE.md (the root keeps AGENTS.md)"
  fi
  if [ -f "$target/CLAUDE.md" ]; then say "  ~ CLAUDE.md is yours: kept at the root; the kit's text is in .claude/CLAUDE.md.uak-new"
    mkdir -p "$target/.claude"; cp "$keep/CLAUDE.md" "$target/.claude/CLAUDE.md.uak-new"
  else put "$keep/CLAUDE.md" "$target/.claude/CLAUDE.md"; fi
fi
putsettings "$kit/.uak/settings/settings.$mode.json" "$target/.claude/settings.json"
putdir "$kit/.claude/commands" "$target/.claude/commands"
putdir "$kit/.claude/agents" "$target/.claude/agents"
case "$mode" in
  sprint) drop "$target/.claude/agents/security-reviewer.md" "$target/.claude/commands/uak-spec.md"
          skills="karpathy-guidelines verification-before-completion systematic-debugging webapp-testing test-first frontend-design redesign-existing-projects product-ui landing-story";;
  # Marathon keeps the whole design chain (lock, critic, product-ui, landing, redesign): a product's users judge its
  # screens too. Why (v5.10): marathon dropped the critic while UI-Paths still made done ask for its verdict.
  marathon) drop "$target/.claude/commands/uak-demo.md"
          skills="karpathy-guidelines verification-before-completion systematic-debugging webapp-testing test-first frontend-design redesign-existing-projects product-ui landing-story";;
esac
case ",$extra," in *,ai,*) skills="$skills mcp-builder";; esac
case ",$extra," in *,taste,*|*,design-taste-frontend,*) skills="$skills design-taste-frontend";; esac
case ",$extra," in *,tdd,*) case " $skills " in *" test-driven-development "*) ;; *) skills="$skills test-driven-development";; esac;; esac
case "$stack" in fastapi-react|nextjs|expo) skills="$skills vercel-react-best-practices"; case " $skills " in *" product-ui "*) ;; *) skills="$skills frontend-design product-ui landing-story";; esac;; esac
[ "$stack" != ai-agent ] || case " $skills " in *" mcp-builder "*) ;; *) skills="$skills mcp-builder";; esac
for s in $skills; do putdir "$kit/.uak/skills/$s" "$target/.claude/skills/$s"; done
# External skills (settings/external-skills.tsv: name, repo URL, commit, subfolder, tree SHA): fetched with git only,
# the tree SHA checked, never shipped in the kit (MotionSites' examples and media may not be redistributed, its LICENSE
# section 2). Any failure (offline, no git, a refused fetch, a tree that is not the pinned one) installs nothing, says
# so in one line and goes on: the install never fails for it. UAK_EXTERNAL_SKILLS=off skips it; the tests point
# UAK_EXTERNAL_SKILLS_TSV at a local remote. Why (F0, 2026-11-11): the landings need a build-and-look loop that landing-story alone does not carry.
ext_fetch() { # ext_fetch NAME URL COMMIT SUB TREE: prints the reason on failure
  g=${UAK_EXTERNAL_SKILLS_GIT:-git}
  command -v "$g" >/dev/null 2>&1 || { printf 'git is not installed'; return 1; }
  [ -d "$ext_tmp" ] || { printf 'no temp dir'; return 1; }
  ( cd "$ext_tmp" && "$g" init -q fetch ) >/dev/null 2>&1 || { printf 'git init failed'; return 1; }
  ( cd "$ext_tmp/fetch" && GIT_TERMINAL_PROMPT=0 "$g" -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 fetch -q --depth 1 "$2" "$3" ) >/dev/null 2>&1 \
    || { printf 'could not fetch %s at %s (offline or refused)' "$2" "$(printf %.7s "$3")"; return 1; }
  got=$(cd "$ext_tmp/fetch" && "$g" rev-parse "$3:$4" 2>/dev/null) || got=
  [ "$got" = "$5" ] || { printf 'tree %s is not the pinned %s' "${got:-missing}" "$5"; return 1; }
  mkdir -p "$ext_tmp/out"
  ( cd "$ext_tmp/fetch" && "$g" archive "$3" "$4" | tar -x -C "$ext_tmp/out" ) >/dev/null 2>&1 || { printf 'could not unpack the skill'; return 1; }
  [ -f "$ext_tmp/out/$4/SKILL.md" ] || { printf 'the folder has no SKILL.md'; return 1; }
  for base in .claude/skills .agents/skills; do
    [ "$base" != .agents/skills ] || has codex || has cursor || has gemini || continue
    rm -rf "$target/$base/$1"; mkdir -p "$target/$base/$1" && cp -R "$ext_tmp/out/$4/." "$target/$base/$1/" || { printf 'could not copy into %s' "$base"; return 1; }
  done
}
ext_tsv=${UAK_EXTERNAL_SKILLS_TSV:-$kit/.uak/settings/external-skills.tsv}
if [ "${UAK_EXTERNAL_SKILLS:-on}" != off ] && [ -f "$ext_tsv" ] && case " $skills " in *" landing-story "*) true;; *) false;; esac; then
  while IFS="$(printf '\t')" read -r en eu ec es et || [ -n "$en" ]; do
    et=$(printf %s "$et" | tr -d '\r'); [ -n "$et" ] || continue
    # The temp dir is made here, not in ext_fetch: that runs in a subshell and the EXIT trap would never see it.
    ext_tmp=$(mktemp -d 2>/dev/null) || ext_tmp=$(mktemp -d -t uakext 2>/dev/null) || { ext_tmp="$target/.uak/.ext-tmp.$$"; mkdir -p "$ext_tmp" 2>/dev/null || ext_tmp=; }
    if why=$(ext_fetch "$en" "$eu" "$ec" "$es" "$et"); then say "  + external skill $en (pinned $(printf %.7s "$ec"))"
    else say "  ! external skill $en not installed: $why; landings use landing-story alone"; fi
    rm -rf "$ext_tmp"; ext_tmp=
  done < "$ext_tsv"
fi
if [ "$stack" != none ]; then
  putdir "$kit/.uak/stacks/$stack/skills" "$target/.claude/skills"
  [ ! -f "$kit/.uak/stacks/$stack/smoke-project.example" ] || put "$kit/.uak/stacks/$stack/smoke-project.example" "$target/.uak/bin/smoke-project.example"
fi
# Each harness's own directory only for the harnesses the team uses (--harness; all four by default). .claude/
# stays in every install: the skills and the /uak-* phase scripts there are read by every harness.
if has cursor; then
  put "$kit/.cursor/rules/uak.mdc" "$target/.cursor/rules/uak.mdc"
  put "$kit/.cursor/hooks.json" "$target/.cursor/hooks.json"
  [ "$mcp" != on ] || put "$kit/.cursor/mcp.json" "$target/.cursor/mcp.json"
fi
[ "$mcp" != on ] || ! has claude || put "$kit/.mcp.json" "$target/.mcp.json"
if has codex; then
  putmcp "$kit/.uak/settings/codex.$mode.toml" "$target/.codex/config.toml"
  put "$kit/.codex/hooks.json" "$target/.codex/hooks.json"
fi
! has gemini || putmcp "$kit/.gemini/settings.json" "$target/.gemini/settings.json"
case "$mode" in sprint) skip_agent=security-reviewer;; *) skip_agent=-;; esac
for h in codex cursor gemini; do # the same subagents as .claude/agents, minus the other mode's
  has "$h" || continue
  for f in "$kit/.$h/agents/"*; do
    case "$(basename "$f")" in "$skip_agent".*) continue;; esac
    put "$f" "$target/.$h/agents/$(basename "$f")"
  done
done
# Codex, Cursor and Gemini CLI read Agent Skills from .agents/skills: a real directory with a copy of .claude/skills and
# the generated /uak-* phase skills (Codex: $uak-X; Cursor: /uak-X). Not a symlink to .claude/skills: the phase skills
# would then land in .claude/skills and Claude Code would show every /uak-X twice, and Windows checks a symlink out as a
# text file. Copied again on every install and update, so it never goes stale. Why (a teammate, 2026-11-10): Codex and
# Cursor had no /uak-*; (portability audit, Oct 2026): Codex and Cursor kept stale skills after --update on Windows.
# External skills also create .agents/skills for Claude-only installs. Refresh that existing directory too: otherwise
# it contains only the external skill, and doctor rejects it as stale (UAK-172, 2026-11-11).
if has codex || has cursor || has gemini || [ -d "$target/.agents/skills" ]; then
  # An older install linked it (and .cursor/skills) to ../.claude/skills: the link goes, the real directory takes its place.
  # A link checked out on Windows (core.symlinks=false) is a one-line text file: it goes too.
  for link in .agents/skills .cursor/skills; do
    if [ -L "$target/$link" ] || [ -f "$target/$link" ]; then rm -f "$target/$link"; say "  - $link (a link to .claude/skills, or its text-file checkout) replaced by a real directory"; fi
  done
  # A kit skill folder in .cursor/skills goes when every file in it equals a version the kit shipped (Cursor reads
  # .agents/skills and .claude/skills, and the stale copy would shadow them). An edited copy stays and is named; so
  # does a skill of the team's own. Why (v6.1.0 review of UAK-041): an edited kit skill was deleted by name alone.
  if [ -d "$target/.cursor/skills" ]; then
    for e in "$target/.cursor/skills"/*; do
      [ -d "$e" ] && [ -d "$target/.claude/skills/$(basename "$e")" ] || continue
      unedited=yes
      while IFS= read -r f; do
        # A CRLF checkout of the kit's file is still the kit's file.
        known "$f" || grep -qx "$(tr -d '\r' < "$f" | git hash-object --stdin 2>/dev/null)" "$kit/.uak/settings/known-files.txt" 2>/dev/null || { unedited=no; break; }
      done <<EOF2
$(find "$e" -type f)
EOF2
      if [ "$unedited" = yes ]; then rm -rf "$e"; say "  - .cursor/skills/$(basename "$e") (the kit's own copy; Cursor reads .agents/skills)"
      else say "  ~ kept .cursor/skills/$(basename "$e"): edited by the team; Cursor also reads .agents/skills"; fi
    done
    rmdir "$target/.cursor/skills" 2>/dev/null || true
  fi
  mkdir -p "$target/.agents/skills"
  cp -R "$target/.claude/skills/." "$target/.agents/skills/" 2>/dev/null || true
  say "  + .agents/skills (the skills and the /uak-* phase skills, refreshed)"
fi
# Phase skills and Gemini commands follow .claude/commands: the other mode's script (uak-spec in sprint, uak-demo in
# marathon) is not installed for any harness.
for f in "$kit/.claude/commands/"uak-*.md; do
  n=$(basename "$f" .md)
  if [ -f "$target/.claude/commands/$n.md" ]; then
    if has codex || has cursor || has gemini; then mkdir -p "$target/.agents/skills"; copytree "$kit/.agents/skills/$n" "$target/.agents/skills/$n" || exit 1; fi
    if has gemini; then mkdir -p "$target/.gemini/commands"; cp "$kit/.gemini/commands/$n.toml" "$target/.gemini/commands/"; fi
  else
    rm -rf "$target/.agents/skills/$n" "$target/.gemini/commands/$n.toml"
  fi
done
# The pre-commit secret scanner lives in .uak/githooks (engine, refreshed by --update). An older install's
# .githooks/pre-commit that is the kit's own is removed; a changed one stays and keeps working until you move it.
# Why: an --update removed a pre-commit the team had extended (it still called secret-scan) with everything they added.
# pre-push (UAK-124) sits next to it under the same rules: an agent's push to the base or claims branch is refused.
# Every hook of kit/.githooks is copied, so a new one (commit-msg, UAK-247) reaches projects with no change here.
mkdir -p "$target/.uak/githooks"
for h in "$kit/.githooks"/*; do
  [ -f "$h" ] || continue
  cp "$h" "$target/.uak/githooks/"; chmod +x "$target/.uak/githooks/${h##*/}" 2>/dev/null || true
done
hooks_path=.uak/githooks
if [ -f "$target/.githooks/pre-commit" ]; then
  if { cmp -s "$kit/.githooks/pre-commit" "$target/.githooks/pre-commit" || known "$target/.githooks/pre-commit"; } &&
     [ -z "$(ls -A "$target/.githooks" 2>/dev/null | grep -v '^pre-commit$')" ]; then
    rm -rf "$target/.githooks"; say "  > .githooks moved to .uak/githooks"
  else hooks_path=.githooks; say "  ~ .githooks has your own hooks: kept (core.hooksPath stays .githooks). To refuse an agent's push to the base or claims branch: call 'bash .uak/githooks/pre-push \"\$@\"' from your pre-push"; fi
fi
put "$kit/.github/pull_request_template.md" "$target/.github/pull_request_template.md"
put "$kit/.github/workflows/uak.yml" "$target/.github/workflows/uak.yml"
put "$kit/.github/workflows/uak-tick.yml.example" "$target/.github/workflows/uak-tick.yml.example"
[ "$mode" != marathon ] || put "$kit/.github/CODEOWNERS.example" "$target/.github/CODEOWNERS.example"

touch "$target/.gitignore"
# A last line without a newline would glue the first added line to it ("node_modules.env": neither is ignored).
[ ! -s "$target/.gitignore" ] || [ -z "$(tail -c 1 "$target/.gitignore")" ] || printf '\n' >> "$target/.gitignore"
# Generated files too: an agent's `git add -A` after running tests committed __pycache__ and the merge gate stopped
# on it (adoption eval, 2026-10). Common build/cache output of the supported stacks.
for line in .env '.env.*' '!.env.example' .uak-env .claude/settings.local.json __pycache__/ '*.pyc' .pytest_cache/ \
    .venv/ node_modules/ .next/ dist/ .DS_Store .uak-shots/; do
  grep -qxF -- "$line" "$target/.gitignore" || { printf '%s\n' "$line" >> "$target/.gitignore"; say "  + .gitignore: $line"; }
done
case "$stack" in spring-boot) # Maven/Gradle build output
  for line in target/ .gradle/ build/ '*.class'; do
    grep -qxF -- "$line" "$target/.gitignore" || { printf '%s\n' "$line" >> "$target/.gitignore"; say "  + .gitignore: $line"; }
  done;; esac
# LF for the kit's scripts whatever core.autocrlf says. Why (Windows audit, Oct 2026): Git for Windows sets autocrlf=true
# system-wide, so every .uak/bin script was CRLF on disk: Git Bash copes, but WSL, Docker or a CI container mounting the
# checkout stop at "$'\r': command not found". text=auto leaves binary files alone.
touch "$target/.gitattributes"
[ ! -s "$target/.gitattributes" ] || [ -z "$(tail -c 1 "$target/.gitattributes")" ] || printf '\n' >> "$target/.gitattributes"
# .claude/settings.json too (UAK-246): a hand edit re-saved all 217 lines of a marathon settings file with other endings.
for line in '.uak/** text=auto eol=lf' '.githooks/** text=auto eol=lf' '*.sh text=auto eol=lf' '.claude/settings.json text eol=lf'; do
  grep -qxF -- "$line" "$target/.gitattributes" || { printf '%s\n' "$line" >> "$target/.gitattributes"; say "  + .gitattributes: $line"; }
done
# Another hook manager (husky, lefthook, pre-commit) owns core.hooksPath: keep it and say how to add the scan.
# Why: the installer replaced a husky hooksPath, and every husky hook stopped running without a word.
cur_hooks=$(git -C "$target" config --get core.hooksPath 2>/dev/null || true)
# Hooks of the project's own (a pre-commit framework, lefthook, git-lfs) in .git/hooks or in .githooks stop running
# once hooksPath moves: keep them and say how to add the scan. Why (audit): git-lfs's pre-push would stop uploading.
own_hooks=
gd_hooks="$(git -C "$target" rev-parse --git-path hooks 2>/dev/null)"; case "$gd_hooks" in /*|[A-Za-z]:*) ;; *) gd_hooks="$target/$gd_hooks";; esac
if [ -z "$cur_hooks" ]; then
  for h in "$gd_hooks"/*; do case "$h" in *.sample) ;; *) if [ -f "$h" ]; then own_hooks=$h; fi;; esac; done
fi
case "$cur_hooks" in .githooks|.githooks/)
  for h in "$target/.githooks"/*; do if [ -f "$h" ] && ! known "$h"; then own_hooks=$h; fi; done;; esac
[ -z "$own_hooks" ] || cur_hooks="${cur_hooks:-.git/hooks} (with hooks of its own: $(basename "$own_hooks"))"
case "$cur_hooks" in
  ''|.githooks|.githooks/|.uak/githooks|.uak/githooks/) git -C "$target" config core.hooksPath "$hooks_path";;
  *) say "  ~ core.hooksPath is $cur_hooks (another hook manager): kept. Add the secret scan to its pre-commit: bash .uak/githooks/pre-commit; and, to refuse an agent's push to the base or claims branch, call 'bash .uak/githooks/pre-push \"\$@\"' from its pre-push (it reads git's stdin)";;
esac
# The kit clone that installed this checkout, for uak start's update hint and doctor's skills (local Git config: per
# clone, never committed, so a teammate never reads another machine's path). Only a Git clone of the kit, which can
# pull. Why (QA rounds 2026-11-14, A-F1; UAK-179): the hint named ~/.uak-kit, another clone, as the kit to update from.
kit_top=$(git -C "$here" rev-parse --show-toplevel 2>/dev/null || true)
if [ -n "$kit_top" ] && [ -f "$here/install.sh" ] && [ "$(cd "$kit_top" 2>/dev/null && pwd -P)" = "$(cd "$here" && pwd -P)" ]; then
  kit_rec=$here
  # Git Bash: record C:/... (Git, Bash and Python all read it), not /c/...
  if command -v cygpath >/dev/null 2>&1; then kit_rec=$(cygpath -m "$here"); fi
  git -C "$target" config uak.kitHome "$kit_rec"
fi

# The manifest: what changed or appeared now, what disappeared (the installer removes only its own stale copies), and
# the previous manifest's entries, so an --update before the first publish keeps every kit file listed.
manifest="$target/.uak/installed-files.txt"
kit_snapshot > "$keep/kit-after"
{ LC_ALL=C comm -13 "$keep/kit-before" "$keep/kit-after"; LC_ALL=C comm -23 "$keep/kit-before" "$keep/kit-after"; } |
  sed 's/^[0-9]* [0-9]* //' > "$keep/kit-touched"
[ ! -f "$manifest" ] || [ -L "$manifest" ] || grep -v '^#' "$manifest" >> "$keep/kit-touched" || true
{ printf '%s\n' '# Files the kit installer placed or changed (setup publishes only these). Generated by install.sh.'
  { cat "$keep/kit-touched"; printf '%s\n' .uak/installed-files.txt; } | grep -v '^$' | LC_ALL=C sort -u
} > "$keep/manifest" && rm -f "$manifest" && cp "$keep/manifest" "$manifest"
rm -f "$target/.uak/INSTALLING"  # every step above succeeded (set -eu stops at the first failure)
cat <<EOF

Done. Next:
  1. cd $(shq "$target") && bash .uak/bin/uak start   (each step to the first claim, in order; runs doctor; again after each fix)
  2. Open Claude Code (or Codex / Cursor / Gemini CLI) there and run /uak-setup
  3. /uak-plan → each agent: bash .uak/bin/wt new ID (reuses a free identity, or --agent NAME)
Files ending in .uak-new: merge them by hand; the kit never overwrites yours.
Codex: trust the project once so .codex/config.toml and .codex/hooks.json load (/hooks to review them).
MCP server: $mcp. $( [ "$mcp" = on ] && echo "Claude Code asks once to approve 'uak'; declining it is fine: the CLI does the same." || echo "Agents use the uak CLI; install.sh --update --mcp adds the native tools.")
Black box: $blackbox. Agents record kit problems in claims:blackbox/ so the kit can be fixed
(no code, paths or identities). Turn off any time: 'Blackbox: off' in .uak/PROJECT.md.
EOF

# How to continue (UAK-161): in the browser (the wizard) or here in the terminal. Both read the project's own files, so a
# step done in one is done in the other. A person at a terminal is asked one key; with no terminal (a pipe, CI, an agent)
# nothing is asked and nothing opens: the two commands are said. The wizard refuses an agent and a missing terminal by
# itself (lib/setup.py agent_reason / terminal_reason); this agrees with it and never works around it.
qt=$(shq "$target")
term_cmd="cd $qt && bash .uak/bin/uak start"
wiz_cmd="bash $(shq "$here/install.sh") --wizard $qt"
# The person's language (UAK-160): the question, its answers and the lines that say how to continue are written in Spanish
# when the locale says Spanish (the first of LC_ALL, LC_MESSAGES and LANG that is set: es, es_MX.UTF-8, es-419…), as the
# setup page chooses its language, and in English otherwise. The tokens other tools read do not change: `Next:`, the exit
# codes and the commands themselves.
spanish=
for _v in "${LC_ALL:-}" "${LC_MESSAGES:-}" "${LANG:-}"; do
  [ -z "$_v" ] || { case "$_v" in es|es_*|es-*|es.*|es@*) spanish=yes;; esac; break; }
done
if [ -n "$spanish" ]; then
  T_TERMINAL='Continúa en la terminal: ' T_BROWSER='Continúa en el navegador:'
  KEY_BROWSER=n
else
  T_TERMINAL='Continue in the terminal:' T_BROWSER='Continue in the browser: '
  KEY_BROWSER=b
fi
both() { printf '%s %s\n%s %s\n' "$T_TERMINAL" "$term_cmd" "$T_BROWSER" "$wiz_cmd"; }
agent_here=
[ -z "${UAK_AGENT:-}" ] || agent_here=yes
[ -z "${CI:-}" ] || agent_here=yes
grep -qs '^UAK_AGENT=.' "$target/.uak-env" && agent_here=yes
[ -z "$(git -C "$target" config --get uak.agent 2>/dev/null || true)" ] || agent_here=yes
# A linked worktree is where an agent works (the wizard refuses it too).
[ "$(cd "$target" && cd "$(git rev-parse --git-dir)" && pwd -P)" = "$(cd "$target" && cd "$(git rev-parse --git-common-dir)" && pwd -P)" ] || agent_here=yes
at_terminal=
[ -t 0 ] && [ -t 1 ] && at_terminal=yes
printf '\n'
# --terminal is safe anywhere, so it is remembered; the browser is remembered only once it opens.
[ "$choice" != terminal ] || git -C "$target" config --local uak.start terminal
if [ -n "$agent_here" ] || [ -z "$at_terminal" ]; then
  if [ "$choice" = browser ]; then
    if [ -n "$spanish" ]; then
      if [ -n "$agent_here" ]; then printf '%s\n' "Pediste el navegador, pero esto lo ejecuta un agente o CI, así que no se abrió la página."
      else printf '%s\n' "Pediste el navegador, pero aquí no hay una terminal, así que no se abrió la página."; fi
    elif [ -n "$agent_here" ]; then printf '%s\n' "You asked for the browser, but an agent or CI runs this, so the page was not opened."
    else printf '%s\n' "You asked for the browser, but there is no terminal here, so the page was not opened."; fi
  fi
  both; exit 0
fi
have_browser() {
  [ -z "${BROWSER:-}" ] || return 0
  case "$(uname -s 2>/dev/null)" in Darwin|MINGW*|MSYS*|CYGWIN*) return 0;; esac
  command -v wslview >/dev/null 2>&1 && return 0
  { [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; } && { command -v xdg-open || command -v gio || command -v sensible-browser || command -v firefox || command -v google-chrome; } >/dev/null 2>&1
}
have_python() {
  for runtime in python3 python py; do
    "$runtime" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1 && return 0
  done
  return 1
}
remembered=$(git -C "$target" config --local --get uak.start 2>/dev/null || true)
case "$remembered" in browser) dflt=$KEY_BROWSER;; *) dflt=t;; esac
if [ -z "$choice" ]; then
  if [ -n "$spanish" ]; then printf '¿Seguir en el navegador (n: una página local) o aquí en la terminal (t o Enter: uak start)? [%s] ' "$dflt"
  else printf 'Continue in the browser (b: a local page) or here in the terminal (t or Enter: uak start)? [%s] ' "$dflt"; fi
  line=; got=yes
  read -r line || got=
  [ -n "$got" ] || [ -n "$line" ] || printf '\n'  # Ctrl-D: the line the person never ended
  shown=$(printf '%s' "$line" | tr -d '[:cntrl:]' | sed 's/^ *//; s/ *$//')
  key=$(printf '%s' "$shown" | tr '[:upper:]' '[:lower:]')
  if [ -z "$got" ] && [ -z "$key" ]; then
    if [ -n "$spanish" ]; then printf 'Sin respuesta, así que seguimos aquí en la terminal.\n'; else printf 'No answer, so here in the terminal.\n'; fi
    both; exit 0
  fi
  case "$key" in
    '') case "$dflt" in b|n) choice=browser;; *) choice=terminal;; esac;;
    b|browser|navegador) choice=browser;;
    n) if [ -n "$spanish" ]; then choice=browser; else choice=; fi;;
    t|terminal) choice=terminal;;
    *) choice=;;
  esac
  if [ -z "$choice" ]; then
    if [ -n "$spanish" ]; then printf '"%s" no es n ni t, así que seguimos aquí en la terminal.\n' "$shown"
    else printf '"%s" is not b or t, so here in the terminal.\n' "$shown"; fi
    both; exit 0
  fi
fi
if [ "$choice" = browser ]; then
  if ! have_python; then
    if [ -n "$spanish" ]; then printf 'No hay Python 3.8 o más reciente, así que la página del navegador no puede ejecutarse. Continúa en la terminal: %s\n' "$term_cmd"
    else printf 'No Python 3.8 or newer here, so the browser page cannot run. Continue in the terminal: %s\n' "$term_cmd"; fi
    exit 0
  fi
  if ! have_browser; then
    if [ -n "$spanish" ]; then
      printf 'No hay un navegador que abrir aquí. Continúa en la terminal: %s\n' "$term_cmd"
      printf 'O abre la página por tu cuenta: %s --no-open\n' "$wiz_cmd"
    else
      printf 'No browser to open here. Continue in the terminal: %s\n' "$term_cmd"
      printf 'Or open the page by hand: %s --no-open\n' "$wiz_cmd"
    fi
    exit 0
  fi
  git -C "$target" config --local uak.start browser
  if [ -n "$spanish" ]; then printf 'Abriendo el asistente en el navegador. Deja abierta esta terminal; Ctrl+C lo termina. Seguir en la terminal sigue disponible: %s\n' "$term_cmd"
  else printf 'Opening the browser setup. Keep this terminal open; Ctrl+C ends it. The terminal way stays: %s\n' "$term_cmd"; fi
  # exec: the wizard replaces this process (it keeps this terminal). have_python above already made sure it can start.
  run_wizard "$target" $no_open
  exit 1
fi
git -C "$target" config --local uak.start terminal
printf 'Next: %s\n' "$term_cmd"
