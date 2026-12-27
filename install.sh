#!/usr/bin/env bash
# uak-region:begin usage
# UPIIXIA Agentic Kit installer.
#   bash install.sh --wizard [TARGET] [--no-open]   local visual setup, before installation choices
#   ... --mode M [--wizard|--terminal] TARGET        answer the end-of-install question (browser or terminal) beforehand
#   bash install.sh --mode sprint|marathon [--stack fastapi-react|nextjs|django|go|expo|python-data|ai-agent|spring-boot|none]
#                   [--harness claude,codex,cursor,gemini] [--skills ai,tdd,taste] [--no-blackbox] [--no-mcp|--mcp] [--solo] [--with-tests] [--update [--no-check]] TARGET
#   bash install.sh --adopt [--pilot PATHS] [--harness claude,codex,cursor,gemini] [--stack NAME] [--skills ai,tdd,taste] [--no-mcp|--mcp] [--no-blackbox] [--solo] [--check-timeout SECONDS|--no-check] [--update] TARGET
# --adopt installs the kit into a project that already exists and changes no file that was there. --pilot PATHS: tasks may write
# only there (comma-separated, a folder ends in /: server/,web/); without it, in the whole repository.
# Never overwrites your files: if AGENTS.md, CLAUDE.md, settings.json… already exist and differ,
# the kit's version is written as <file>.uak-new for you to merge. A file that is an earlier kit version nobody
# edited (its hash is in .uak/settings/known-files.txt) is simply updated.
# --update replaces only the engine (.uak/bin, docs, modes, templates, settings, stacks) and keeps PROJECT.md, TASKS.md and OWNERS.md.
# It stops with exit 1 when it cannot save an edited kit file under .uak/local-patches/: nothing was replaced then.
# It ends with the new kit's checks on the project (Kit smoke, Kit syntax, Design lint: they read, change nothing and call no network);
# --no-check skips them. With --adopt and no --update, --no-check is the adoption's: it skips the project's own check.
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
# uak-region:end usage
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
# uak-region:begin update-preview
# The checks that end an --update (UAK-462). The new engine is in place: what would the project's CI say of it? Seen
# (2026-12-16): a project updated from 5.4.2 to 5.8.0 and its main went red at once (DESIGN_LINT_FAIL 8 finding(s) in 5
# file(s)); another failed 21 times in one evening at "Kit syntax". Three steps run in the project, from the engine just
# placed, each for at most 300 s: the syntax list and the secret scan of .uak/bin/smoke ("Kit smoke"), the Kit syntax step of
# .github/workflows/uak.yml, and design-lint. The project's own product command (.uak/bin/smoke-project) is never run here:
# it can write into the project, use the network and take minutes. The steps only read: what they write goes to a
# temporary folder, removed at the end and when the installer is stopped. Nothing is committed or reverted and the
# update's exit code does not change. The two lists below are the kit's own (test_update_preview compares them).
# The block stands before the block `adopt`, which calls it too, and uses nothing defined after it.
# No network call: the secret scan reads the exceptions recorded on the claims branch of the project's remote when it has
# a finding (`git fetch URL refs/heads/claims`: an ssh or https call to the team's forge, a passphrase prompt on the
# terminal). Here it is given `--decisions /dev/null`, its own option for "the decisions are in this file": no fetch, no
# exception read, on every system. So a finding a human already allowed on claims is listed here although the project's
# CI (the same scan after a checkout, with the fetch) passes it: the output says so wherever the scan found something.
uc_say() { printf '%s\n' "$*"; }
# Git Bash: no process group is asked for (`set -m` and a kill of a group are not the same thing for a native git.exe
# there): the step's shell alone is stopped, and a program it started ends by itself.
uc_grp=yes; case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) uc_grp=;; esac
uc_kill() { # uc_kill PID [SIGNAL]: signal (TERM) a step and every program it started (its process group), or its shell alone where there is no group
  # Never a group named by an empty word, 0 or 1: `kill -- -1` is every process of the user, `-0` the installer's own group.
  case "$1" in ''|0|1|*[!0-9]*) return 0;; esac
  if [ -n "$uc_grp" ]; then kill -s "${2:-TERM}" -- "-$1" 2>/dev/null || kill -s "${2:-TERM}" "$1" 2>/dev/null || true
  else kill -s "${2:-TERM}" "$1" 2>/dev/null || true; fi
}
uc_alive() { # uc_alive PID: the step, or a program of its group, still runs
  case "$1" in ''|0|1|*[!0-9]*) return 1;; esac
  if [ -n "$uc_grp" ]; then kill -0 -- "-$1" 2>/dev/null || kill -0 "$1" 2>/dev/null
  else kill -0 "$1" 2>/dev/null; fi
}
uc_end() { # uc_end PID: TERM, at most 10 s for it to end, then KILL (status 1): a program that ignores TERM keeps nobody for ever
  uc_kill "$1"; _e=0
  while uc_alive "$1" && [ "$_e" -lt 10 ]; do sleep 1; _e=$((_e + 1)); done
  ! uc_alive "$1" || { uc_kill "$1" KILL; return 1; }
}
uc_stop() { # uc_stop STATUS: the installer is stopped while a step runs: the step too, and nothing of it stays; it ends with the signal's status
  # Between two lines that make something and keep its name (uc_hold), the stop is only written down: uc_go, right after, obeys it.
  [ -z "$uc_hold" ] || { uc_sig=$1; return 0; }
  uc_kill "$uc_dog"
  uc_end "$uc_pid" || printf '%s\n' "install.sh: a check of the update did not end within 10 s of the stop and was killed" >&2
  rm -rf "$uc_tmp"
  exit "${1:-143}"
}
uc_go() { uc_hold=; [ -z "$uc_sig" ] || uc_stop "$uc_sig"; } # the names are kept: a stop that came meanwhile is obeyed now
# A program of an update runs in a SESSION of its own (Python's os.setsid: macOS has no `setsid` program), for two reasons.
# (1) Every bash opens /dev/tty when it starts. On macOS that open, from the installer's session, holds the terminal until
# the session ends, and the program that ends the session (the installer, or the wizard that takes its place) then waits
# in the kernel until its last output is read: for ever if nobody reads, KILL or not (test_install_choice, 2026-12-22). In
# another session /dev/tty does not open. (2) A process with no controlling terminal is never stopped for writing to one
# (`stty tostop`). A session is a process group too: a bound or a stop ends all of it.
# With no Python there is no session: a step gets a group from `set -m` and lib/adopt.sh none, and (1) can happen again on
# macOS. Git Bash: neither.
uc_py=
uc_python() { # set uc_py to a Python that can make a session, or to nothing
  [ -z "$uc_py" ] && [ -n "$uc_grp" ] || return 0
  for uc_py in python3 python ''; do
    [ -n "$uc_py" ] || return 0
    ! "$uc_py" -I -c 'import os, sys; sys.exit(not hasattr(os, "setsid"))' > /dev/null 2>&1 || return 0
  done
}
uc_own() { # uc_own COMMAND [ARG...]: only in a background subshell or a $( ), which it replaces: COMMAND, in a session of its own when uc_py is set
  # INT and QUIT, which a shell without job control ignores in a background command, and the two signals Python ignores, are default again.
  [ -z "$uc_py" ] || exec "$uc_py" -I -c 'if 1:
    import os, signal, sys
    for name in ("SIGINT", "SIGQUIT", "SIGPIPE", "SIGXFSZ"):
        if hasattr(signal, name): signal.signal(getattr(signal, name), signal.SIG_DFL)
    try: os.setsid()
    except OSError: pass
    os.execvp(sys.argv[1], sys.argv[1:])' "$@"
  exec "$@"
}
uc_step() { # uc_step NAME BY-HAND SCRIPT [ARG]: run it in the project, bounded; say what a failure shows
  : > "$uc_tmp/out"; rm -f "$uc_tmp/late"
  # The step is a process group of its own, so the bound and a stop end it with what it started (a scan's git, a sleep), not
  # its shell alone: a session (uc_own), or `set -m` where there is no Python (a group leader cannot make a session: never both).
  [ -z "$uc_grp" ] || [ -n "$uc_py" ] || set -m
  # GIT_OPTIONAL_LOCKS=0: a `git status` of a step never refreshes .git/index. PYTHONDONTWRITEBYTECODE=1: a Python a step runs never leaves __pycache__ in the project. No step needs either today (kept: the steps are the engine's, and change).
  uc_hold=yes
  (cd "$uc_dir" && TMPDIR="$uc_tmp/t" TMP="$uc_tmp/t" TEMP="$uc_tmp/t" GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 uc_own bash "$3" ${4:+"$4"}) > "$uc_tmp/out" 2>&1 < /dev/null &
  uc_pid=$!
  # No `timeout` on macOS: a second process counts the seconds and stops the step when they are over. `set -m`: its group is its own too (its `sleep`); it starts no bash.
  [ -z "$uc_grp" ] || set -m
  (_i=0; while [ "$_i" -lt "$uc_n" ] && kill -0 "$uc_pid" 2>/dev/null; do sleep 1; _i=$((_i + 1)); done
   if kill -0 "$uc_pid" 2>/dev/null; then : > "$uc_tmp/late"; uc_end "$uc_pid" || true; fi) > /dev/null 2>&1 < /dev/null &
  uc_dog=$!
  [ -z "$uc_grp" ] || set +m
  uc_go
  wait "$uc_pid" 2>/dev/null && uc_rc=0 || uc_rc=$?
  uc_pid=
  uc_kill "$uc_dog"; wait "$uc_dog" 2>/dev/null || true; uc_dog=
  if [ -e "$uc_tmp/late" ]; then
    uc_late=yes
    uc_say "UPDATE CHECK: $1 did not end in $uc_n s and was stopped, so it is not known whether the project's CI would fail there. By hand: $2"
  elif [ "$uc_rc" != 0 ]; then
    uc_failed=yes
    uc_say "UPDATE CHECK: the project's CI would fail at $1"
    tr -d '\r' < "$uc_tmp/out" | grep -v '^[[:space:]]*$' > "$uc_tmp/lines" || true
    sed -n '1,5p' "$uc_tmp/lines" > "$uc_tmp/first"
    # A line as shown: no control byte reaches the terminal raw, and at most 300 characters of it (the cut is said).
    while IFS= read -r _l; do
      _c=; [ "${#_l}" -le 300 ] || { _l=${_l:0:300}; _c=" [cut at 300 characters]"; }
      uc_say "    $(printf '%s' "$_l" | tr '\001-\037\177' '?')$_c"
    done < "$uc_tmp/first"
    _n=$(wc -l < "$uc_tmp/lines" | tr -d ' ')
    if [ "$_n" -eq 0 ]; then uc_say "    (it printed nothing and ended with exit code $uc_rc: $2)"
    elif [ "$_n" -eq 6 ]; then uc_say "    (1 more line: $2)"
    elif [ "$_n" -gt 6 ]; then uc_say "    ($((_n - 5)) more lines: $2)"; fi
    ! grep -q '^SECRET_SCAN_FAILED' "$uc_tmp/lines" ||
      uc_say "    (the update makes no network call, so the exceptions recorded on the claims branch were not read: a finding a human already allowed there is listed too, and the project's CI does not fail on that one)"
  else
    uc_ok="${uc_ok:+$uc_ok, }$1"
  fi
}
update_check() { # update_check DIR
  uc_dir=$1
  # At most 6 digits: a longer number is one the shell cannot count to (`[ 0 -lt 99999999999999999999 ]` is an error, and
  # every step was "stopped" before it ran).
  uc_n=${UAK_UPDATE_CHECK_SECONDS:-300}
  case "$uc_n" in ''|*[!0-9]*|0*|???????*) uc_n=300;; esac
  uc_pid=; uc_dog=; uc_failed=; uc_late=; uc_ok=; uc_sig=; uc_hold=yes
  trap 'uc_stop 143' TERM; trap 'uc_stop 130' INT; trap 'uc_stop 129' HUP
  uc_python
  uc_tmp=$(mktemp -d "${TMPDIR:-/tmp}/uak-update-check.XXXXXX") && mkdir "$uc_tmp/t" || {
    uc_go; trap - INT TERM HUP
    uc_say "UPDATE CHECK: not run (no temporary folder could be made). By hand: bash .uak/bin/smoke && bash .uak/bin/design-lint"; return 0; }
  uc_go
  cat > "$uc_tmp/smoke.sh" <<'UAK_UPDATE_CHECK'
  set -eu
  for script in .uak/bin/uak .uak/bin/uak-coordination .uak/bin/guard .uak/bin/doctor .uak/bin/graph .uak/bin/loop .uak/bin/board .uak/bin/stats .uak/bin/up .uak/bin/demo .uak/bin/policy .uak/bin/secret-scan .uak/bin/wt .uak/bin/q .uak/bin/hook .uak/bin/tokens .uak/bin/map .uak/bin/cap .uak/bin/clock .uak/bin/skill .uak/bin/lib/*.sh .githooks/pre-commit; do
    [ ! -f "$script" ] || bash -n "$script"
  done
  bash .uak/bin/secret-scan --tracked --decisions /dev/null
UAK_UPDATE_CHECK
  cat > "$uc_tmp/syntax.sh" <<'UAK_UPDATE_CHECK'
  set -e
  for f in .uak/bin/* .uak/bin/lib/*.sh; do
    [ -f "$f" ] || continue
    case "$f" in *.sh) bash -n "$f"; continue;; esac
    if head -n 1 "$f" | grep -qE '^#!.*(bash|/sh|[[:space:]]sh)([[:space:]]|$)'; then bash -n "$f"; fi
  done
  # python3 can be the Windows Store alias (it exits 49): try python too.
  for py in python3 python; do "$py" -c 'import sys' 2>/dev/null && break; done
  "$py" -c 'import ast, sys; ast.parse(open(sys.argv[1], encoding="utf-8").read())' .uak/bin/uak-mcp
UAK_UPDATE_CHECK
  uc_step "Kit smoke" "bash .uak/bin/smoke" "$uc_tmp/smoke.sh"
  uc_step "Kit syntax" "the step Kit syntax of .github/workflows/uak.yml" "$uc_tmp/syntax.sh"
  uc_step "Design lint" "bash .uak/bin/design-lint" .uak/bin/design-lint
  rm -rf "$uc_tmp"
  trap - INT TERM HUP
  if [ -n "$uc_failed" ]; then
    uc_say "  These are the new kit's checks on this project as the update left it (nothing was committed or reverted): fix them in the same pull request as the update."
  elif [ -z "$uc_late" ]; then
    uc_say "UPDATE CHECK: PASS ($uc_ok)"
  fi
  uc_say "  The product smoke was not run (it runs this project's own command, which can write files and take minutes). To run it: bash .uak/bin/smoke"
}
update_checks() { # update_checks DIR on|off: the end of every --update, plain or of an adopted project
  if [ "$2" = on ]; then update_check "$1"
  else uc_say "UPDATE CHECK: not run (--no-check). By hand, before the update is committed: bash .uak/bin/smoke && bash .uak/bin/design-lint"; fi
}
# uak-region:end update-preview
# uak-region:begin adopt
# Adoption (UAK-335): `--adopt` installs marathon into a project that already exists and changes no file that was there;
# lib/adopt.sh does it in a clone of HEAD and copies back only new files. `--update` of a project with .uak/ADOPTED goes the
# same way, so an update never edits the team's files either. The target is the argument that is no option nor an option's value.
adopt_go= adopt_up= adopt_tg= adopt_skip=
for a in "$@"; do
  if [ -n "$adopt_skip" ]; then adopt_skip=; continue; fi
  case "$a" in
    --adopt) adopt_go=yes;;
    --update) adopt_up=yes;;
    --mode|--stack|--skills|--harness|--pilot) adopt_skip=yes;;
    -*) ;;
    *) adopt_tg=$a;;
  esac
done
if [ -z "$adopt_go" ] && [ -n "$adopt_up" ] && [ -z "${UAK_ADOPT_INNER:-}" ] && [ -n "$adopt_tg" ] && [ -f "$adopt_tg/.uak/ADOPTED" ] && [ ! -L "$adopt_tg/.uak/ADOPTED" ]; then
  adopt_go=yes; set -- --adopt "$@"
fi
# An update of an adopted project ends with the same checks as a plain one (UAK-462), so there lib/adopt.sh is called, not
# exec'd: its exit code is the installer's, and a failed or refused update gets no check. `--no-check` is the installer's
# option in an update (skip those checks) and is not handed on: inside lib/adopt.sh the same word means "skip the project's
# own check", which belongs to an adoption. It runs in the background so that a stop reaches it at once (a shell runs its
# trap only after a foreground command ends): TERM and INT are passed on as TERM (a Ctrl-C of the terminal reaches the
# installer's group, not lib/adopt.sh's, which ends the same way on both), HUP as HUP. A first adoption, and --help, are lib/adopt.sh's alone, as before.
# After the signal passed on, lib/adopt.sh has 10 s to end as it chooses to. Then it and every program it started (its
# process group: it is launched in a session of its own, see below; its shell alone on Git Bash) get KILL, one line says
# so, and the installer ends with the status of the signal it was stopped by: a child that ignores TERM keeps nobody.
if [ -n "$adopt_go" ] && [ -n "$adopt_up" ]; then
  adopt_nc= adopt_skip=
  for a in "$@"; do
    shift
    if [ -n "$adopt_skip" ]; then adopt_skip=; set -- "$@" "$a"; continue; fi
    case "$a" in
      --no-check) adopt_nc=yes; continue;;
      -h|--help) adopt_up=;;
      --mode|--stack|--skills|--harness|--pilot) adopt_skip=yes;;
    esac
    set -- "$@" "$a"
  done
fi
if [ -n "$adopt_go" ] && [ -n "$adopt_up" ]; then
  adopt_pid= adopt_sig= adopt_i=0
  trap 'adopt_sig=143; [ -z "$adopt_pid" ] || kill -TERM "$adopt_pid" 2>/dev/null || true' TERM
  trap 'adopt_sig=130; [ -z "$adopt_pid" ] || kill -TERM "$adopt_pid" 2>/dev/null || true' INT
  trap 'adopt_sig=129; [ -z "$adopt_pid" ] || kill -HUP "$adopt_pid" 2>/dev/null || true' HUP
  # In a session of its own (uc_own): its process group is killed whole, and no terminal stops it. Under `set -m` it was a
  # BACKGROUND group of the terminal: with `stty tostop` its first line stopped it (SIGTTOU, state T) and this wait never
  # ended (seen 2026-12-22). Ignoring TTOU in it is not enough: bash 3.2 (macOS) keeps that for itself and gives the
  # programs it starts the default again (seen: one of them stopped at its first line). With no Python (lib/adopt.sh then
  # refuses at once) and on Git Bash it is a plain background command of the installer's own group, which writes as the
  # installer does; a stop then ends its shell alone.
  uc_python
  # A stop that came since the traps were set: nothing is launched.
  [ -z "$adopt_sig" ] || { printf '%s\n' "install.sh: stopped before the update of the adopted project began: nothing was updated" >&2; exit "$adopt_sig"; }
  uc_own bash "$kit/.uak/bin/lib/adopt.sh" "$@" <&0 &
  adopt_pid=$!
  # A stop that came between the launch and the line above found no pid to pass it on to: passed on now, and no wait without a bound.
  case "$adopt_sig" in '') ;; 129) kill -HUP "$adopt_pid" 2>/dev/null || true;; *) kill -TERM "$adopt_pid" 2>/dev/null || true;; esac
  adopt_rc=0; [ -n "$adopt_sig" ] || wait "$adopt_pid" || adopt_rc=$?
  # `wait` also returns when one of the traps above ran: wait again until lib/adopt.sh has ended, for its own exit code;
  # once a stop was passed on, for at most 10 s (counted here, a second at a time: bash 3.2 has no wait with a bound)
  while kill -0 "$adopt_pid" 2>/dev/null; do
    if [ -z "$adopt_sig" ]; then adopt_rc=0; wait "$adopt_pid" || adopt_rc=$?; continue; fi
    if [ "$adopt_i" -ge 10 ]; then
      uc_kill "$adopt_pid" KILL; wait "$adopt_pid" 2>/dev/null || true
      printf '%s\n' "install.sh: the update of the adopted project did not end within 10 s of the stop and was killed (lib/adopt.sh and what it started); nothing was checked" >&2
      exit "$adopt_sig"
    fi
    sleep 1; adopt_i=$((adopt_i + 1))
    # once more, a second later: a process just launched is still a copy of this shell, or Python, and can miss the first
    [ "$adopt_i" != 1 ] || kill -TERM "$adopt_pid" 2>/dev/null || true
  done
  # its own exit code after a stop (127: it was read above already)
  if [ -n "$adopt_sig" ]; then adopt_w=0; wait "$adopt_pid" 2>/dev/null || adopt_w=$?; [ "$adopt_w" = 127 ] || adopt_rc=$adopt_w; fi
  # ended by the TERM passed on, before it could choose a code: the status is that of the signal the installer got
  [ -z "$adopt_sig" ] || [ "$adopt_rc" != 143 ] || adopt_rc=$adopt_sig
  # lib/adopt.sh ended on the stop, but a program it had started can be left (a HUP ends a shell at once, its children
  # live on): what is left of its process group gets TERM now and, if it is still there 10 s after the stop, KILL.
  if [ -n "$adopt_sig" ] && [ -n "$uc_grp" ] && uc_alive "$adopt_pid"; then
    uc_kill "$adopt_pid"
    while uc_alive "$adopt_pid" && [ "$adopt_i" -lt 10 ]; do sleep 1; adopt_i=$((adopt_i + 1)); done
    if uc_alive "$adopt_pid"; then
      uc_kill "$adopt_pid" KILL
      printf '%s\n' "install.sh: programs that the update of the adopted project had started were still running 10 s after the stop and were killed" >&2
    fi
  fi
  trap - INT TERM HUP
  [ "$adopt_rc" = 0 ] || exit "$adopt_rc"
  if [ -n "$adopt_tg" ] && [ -f "$adopt_tg/.uak/ADOPTED" ] && adopt_dir=$(cd "$adopt_tg" 2>/dev/null && pwd); then
    update_checks "$adopt_dir" "$([ -n "$adopt_nc" ] && printf off || printf on)"
  else
    uc_say "UPDATE CHECK: not run (the project's folder could not be told from the arguments). By hand, in the project, before the update is committed: bash .uak/bin/smoke && bash .uak/bin/design-lint"
  fi
  exit 0
fi
[ -z "$adopt_go" ] || exec bash "$kit/.uak/bin/lib/adopt.sh" "$@"
# uak-region:end adopt
# `--wizard` first and no --mode: the wizard before installing (opt-in; CI, --update and existing commands never launch
# a server). With --mode it only answers the question at the end of the install.
wizard_first=yes
for a in "$@"; do case "$a" in --mode) wizard_first=no;; esac; done
if [ "${1:-}" = --wizard ] && [ "$wizard_first" = yes ]; then
  shift
  run_wizard "$@" || { printf '%s\n' 'Visual setup needs Python 3.8+. Install Python or use install.sh --mode sprint|marathon TARGET.' >&2; exit 2; }
fi
mode= stack=none extra= update=no target= blackbox=on mcp=on mcp_flag= harness=claude,codex,cursor,gemini solo=no with_tests=no choice= no_open= check=on
while [ "$#" -gt 0 ]; do
  # An option missing its value (the last argument) said nothing: `shift 2` failed under set -e (audit, Oct 2026).
  case "$1" in --mode|--stack|--skills|--harness)
    [ "$#" -ge 2 ] && [ -n "$2" ] || { printf '%s needs a value (bash install.sh --help)\n' "$1" >&2; exit 2; };; esac
  case "$1" in
    --mode) mode=${2:-}; shift 2;;
    --stack) stack=${2:-}; shift 2;;
    --skills) extra=${2:-}; shift 2;;
    --update) update=yes; shift;;
    --no-check) check=off; shift;;
    --no-blackbox) blackbox=off; shift;;
    --no-mcp) mcp=off; mcp_flag=off; shift;;
    --mcp) mcp=on; mcp_flag=on; shift;;
    --solo) solo=yes; shift;;
    --with-tests) with_tests=yes; shift;;
    --wizard) case "$choice" in terminal) printf '%s\n' '--wizard and --terminal answer the same question: use one' >&2; exit 2;; esac; choice=browser; shift;;
    --terminal) case "$choice" in browser) printf '%s\n' '--wizard and --terminal answer the same question: use one' >&2; exit 2;; esac; choice=terminal; shift;;
    --no-open) no_open=--no-open; shift;;
    --harness) harness=${2:-}; shift 2;;
# uak-region:begin help-flag
    # The header, by its marks and not by line numbers: a line added to it is printed too. [:] keeps this line from being a mark itself.
    -h|--help) awk '/^# uak-region[:]end usage/ { exit } on { print } /^# uak-region[:]begin usage/ { on = 1 }' "$0"; exit 0;;
# uak-region:end help-flag
    -*) printf 'Unknown option: %s\n' "$1" >&2; exit 2;;
    *) target=$1; shift;;
  esac
done
case "$mode" in sprint|marathon) ;; *) printf '%s\n' 'Missing --mode sprint|marathon (the human chooses; there is no default):' \
  '  sprint   = hackathon, demo day or prototype with a deadline: speed, auto-merge after review, a stunning frontend' \
  '  marathon = real product with users after launch: specs, security reviews, human merges, CI' >&2; exit 2;; esac
[ -n "$target" ] || { printf '%s\n' 'Missing TARGET (root of a Git repository)' >&2; exit 2; }
[ "$check" = on ] || [ "$update" = yes ] || { printf '%s\n' '--no-check skips the checks that end an --update: a first install runs none (use it with --update)' >&2; exit 2; }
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
  _pd=$(dirname "$2"); _pr=${2#"$target"/}
  mkdir -p "$_pd" 2>/dev/null || [ -d "$_pd" ] || { say "  ! the folder $(shq "$(clean "${_pd#"$target"/}")") cannot be made by this user: nothing was written to it. Make it, or give this user the right to write there, and run the installer again." >&2; exit 1; }
  # What is at DEST is told by its kind before anything reads it: cmp on a pipe waits for a writer that never comes (UAK-298).
  # Nothing is written to a folder this user cannot write: the install stops there and says which, instead of cp's own error.
  if [ ! -w "$_pd" ] && { [ ! -e "$2" ] || { [ -f "$2" ] && ! cmp -s "$1" "$2"; }; }; then
    say "  ! the folder $(shq "$(clean "${_pd#"$target"/}")") cannot be written by this user, so $(shq "$(clean "$_pr")") was not touched and the install stops here. Give this user the right to write there and run the installer again." >&2; exit 1
  fi
  if [ -e "$2" ] && [ ! -f "$2" ]; then
    _pk="something that is not a regular file"; [ ! -p "$2" ] || _pk="a pipe (FIFO)"; [ ! -d "$2" ] || _pk="a folder"; [ ! -S "$2" ] || _pk="a socket"
    [ ! -c "$2" ] || _pk="a character device"; [ ! -b "$2" ] || _pk="a block device"
    say "  ! $(shq "$(clean "$_pr")") is not a regular file (it is $_pk): it was not read or changed, and the kit's version of it was not written"
  elif [ ! -e "$2" ] && [ -L "$2" ]; then cp "$1" "$2.uak-new"; say "  ~ ${2#$target/} exists: merge ${2#$target/}.uak-new"
  elif [ ! -e "$2" ]; then cp "$1" "$2"; say "  + ${2#$target/}"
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
  if [ -e "$2" ] && [ ! -f "$2" ]; then :   # a pipe or a device: never opened here, settings_merge.py says what it is
  elif [ -L "$2" ] && [ ! -e "$2" ]; then put "$keep/settings.json" "$2"   # a link to nothing, or one that loops
  elif [ ! -e "$2" ] || cmp -s "$keep/settings.json" "$2" || known "$2"; then put "$keep/settings.json" "$2"; return
  else put "$keep/settings.json" "$2"
  fi
  _fix="python3 .uak/bin/lib/settings_merge.py $_src $_rel"
  for _py in python3 python py; do
    "$_py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1 || continue
    _st=0; _said=$(cd "$target" && "$_py" "$kit/.uak/bin/lib/settings_merge.py" "$keep/settings.json" "$_rel" 2>"$keep/merge.err") || _st=$?
    _why=$(cat "$keep/merge.err")
    case "$_st" in
      0) say "  + ${_said:-$_rel: attribution added} (Claude Code leaves its name out of commits and pull requests); the rest of yours is unchanged";;
      3) ;;
      2) say "  ! $_rel is not valid JSON, so the attribution setting was not added: Claude Code will name itself in commits and pull requests. Fix the file, then run: $_fix";;
      5) say "  ! $_rel: ${_why#"$_rel: "} and the attribution setting was not added: Claude Code will name itself in commits and pull requests. Fix that, then run: $_fix";;
      *) say "  ! the attribution setting could not be added to $_rel: Claude Code will name itself in commits and pull requests. Run: $_fix (it says why)";;
    esac
    return 0
  done
  if [ -e "$2" ] && [ ! -f "$2" ]; then
    say "  ! $_rel is not a regular file: it was not read or changed, and with no Python 3.8+ here the attribution setting was not added: Claude Code will name itself in commits and pull requests"
    return 0
  fi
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
ext_tmp= mode_probe=
trap 'rm -rf "$keep" "$ext_tmp" "$mode_probe"' EXIT
# The files this install places or changes, for setup's "Publish the kit to main": ownership is what the installer
# wrote, never a directory prefix (a person's own file under .github/ or .uak/ is not the kit's). Why (UI-005 review):
# publishing by prefix pushed .github/private-note.txt. A snapshot of the kit's paths now, another at the end.
# .uak/local-patches holds the team's own versions saved by an update (UAK-259): never the kit's, never listed.
kit_snapshot() {
  (cd "$target" && for p in .uak .claude .codex .cursor .gemini .agents .githooks .github AGENTS.md CLAUDE.md \
     .gitattributes .gitignore .mcp.json; do [ -e "$p" ] && find "$p" -path .uak/local-patches -prune -o -type f ! -path .uak/INSTALLING -exec cksum {} +; done) |
    LC_ALL=C sort   # whole lines: comm compares whole lines (a sort by name made it report unchanged files)
}
kit_snapshot > "$keep/kit-before"
for f in smoke-project .smoke-project.provenance; do [ ! -f "$target/.uak/bin/$f" ] || cp -p "$target/.uak/bin/$f" "$keep/$f"; done
# Kit files this project changed (UAK-259). The six folders below are removed and copied again, so a fix a team made inside
# one of them (iPhone project, v6.9.0: a Swift test recognizer in .uak/bin/lib/tests.sh) went without a word. Before the
# removal, each file is compared with the version the project's .uak/VERSION shipped: its hash comes from .uak/MANIFEST (written
# by every install, below) or, for a project installed before the manifest, from the tag of that version in this kit clone.
# A file that differs from that version and from the new one is named and saved whole under .uak/local-patches/, a link or a
# file the team added too, and when the clone has the shipped file its change is saved as a patch; a kit file the team deleted
# is named (the update puts it back). A CRLF copy of an unedited file is not a change; neither is a change of the mode bit
# alone (the install sets the modes itself): how many there are of each is said in one line (UAK-402, same_text). Nothing is replaced unsaved: when the update cannot tell (no manifest and no tag,
# a damaged manifest, a name or file git cannot read), it saves the six folders whole first (review of UAK-259: the update said
# "copy it now" and replaced them in the same run). When a save fails, the update stops before it removes anything.
parts="bin docs modes templates settings stacks"
hashlist() { # hashlist DIR PART...: "<blob hash> <path from DIR>" per file as it is (no line-ending conversion), "L <path>" per link; 1 when git could not hash them all or a name holds a newline
  (_dir=$1; cd "$_dir" && shift && _ds=; for _p in "$@"; do [ ! -d "$_p" ] && [ ! -L "$_p" ] || _ds="$_ds $_p"; done
   [ -n "$_ds" ] || exit 0
   _nl=$(printf '\nx'); _nl=${_nl%x}
   # one name per line below, read back by `read`: a newline in a name, or a space at its end, breaks that
   # shellcheck disable=SC2086
   ! find $_ds \( -name "*$_nl*" -o -name '* ' \) -print 2>/dev/null | grep -q . || exit 1
   # shellcheck disable=SC2086
   find $_ds -name __pycache__ -prune -o -type l -print | LC_ALL=C sort | sed 's/^/L /' > "$keep/hl.links" || exit 1
   # shellcheck disable=SC2086
   find $_ds -name __pycache__ -prune -o -type f ! -name '*.pyc' ! -name smoke-project ! -name .smoke-project.provenance -print |
     LC_ALL=C sort > "$keep/hl.names" || exit 1
   cat "$keep/hl.links"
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
clean() { printf '%s' "$1" | tr '\001-\037\177' '?'; }   # a name as shown: a control byte (ESC…) never reaches the terminal raw
lfhash() { tr -d '\r' < "$1" | git hash-object --no-filters --stdin 2>/dev/null; }
same_text() { # same_text: what local_patches passes over, said: files with the kit's text and other line endings (in $keep/crlf) or another executable bit
  local n=0 cr_n=0 kept=
  cr_n=$(wc -l < "$keep/crlf" | tr -d ' ')
  case "$cr_n" in 0) ;;
    1) say "  = 1 file in the kit's folders differs from the kit's in carriage returns alone (CRLF line endings): nothing to save, its text is the kit's and an update writes the kit's own line endings.";;
    *) say "  = $cr_n files in the kit's folders differ from the kit's in carriage returns alone (CRLF line endings): nothing to save, their text is the kit's and an update writes the kit's own line endings.";;
  esac
  # The owner's executable bit, against what an install gives: the new kit's own, and one on every file of bin/ itself. Not
  # on Git Bash, which makes modes up, nor on a disk that never shows the bit (FAT, some mounts) or shows it on every file: a
  # file of our own beside them is given the bit and loses it, and both must be seen.
  [ -n "$uc_grp" ] || return 0
  mode_probe=$(mktemp "$target/.uak/.mode-probe.XXXXXX" 2>/dev/null) || { mode_probe=; return 0; }
  chmod u+x "$mode_probe" 2>/dev/null || true
  [ -z "$(find "$mode_probe" -perm -100 -print 2>/dev/null)" ] || kept=yes
  chmod u-x "$mode_probe" 2>/dev/null || true
  [ -z "$(find "$mode_probe" -perm -100 -print 2>/dev/null)" ] || kept=
  rm -f "$mode_probe"; mode_probe=
  [ -n "$kept" ] || return 0
  # shellcheck disable=SC2086
  (cd "$target/.uak" && find $parts -type f -perm -100 -print 2>/dev/null) > "$keep/x.here" || true
  # shellcheck disable=SC2086
  (cd "$kit/.uak" && find $parts -type f -perm -100 -print 2>/dev/null) > "$keep/x.kit" || true
  n=$(awk 'FILENAME == ARGV[1] { s[substr($0, 42)] = substr($0, 1, 40); next }
           FILENAME == ARGV[2] { k[substr($0, 42)] = substr($0, 1, 40); next }
           FILENAME == ARGV[3] { want[$0] = 1; next }
           FILENAME == ARGV[4] { has[$0] = 1; next }
           $1 != "L" { p = substr($0, 42); h = substr($0, 1, 40)
             if (!(p in k) || (h != s[p] && h != k[p])) next
             if (((p in want) || p ~ /^bin\/[^\/.][^\/]*$/) != (p in has)) n++ }
           END { print n + 0 }' "$keep/shipped" "$keep/kitnew" "$keep/x.kit" "$keep/x.here" "$keep/now") || n=0
  case "$n" in 0) ;;
    1) say "  = 1 file in the kit's folders differs from the kit's in its executable bit alone (this project or the new kit changed it): nothing to save, its content is the kit's and an update sets that bit itself.";;
    *) say "  = $n files in the kit's folders differ from the kit's in their executable bit alone (this project or the new kit changed it): nothing to save, their content is the kit's and an update sets that bit itself.";;
  esac
}
local_patches() {
  _ver=; [ ! -f "$target/.uak/VERSION" ] || _ver=$(tr -d '\r\n ' < "$target/.uak/VERSION" 2>/dev/null) || _ver=
  case "$_ver" in ''|*[!A-Za-z0-9._-]*) _ver=;; esac
  # What the project installed. .uak/MANIFEST is a project file: only lines "<40 hex> <path in one of the six folders>" count,
  # and it covers every file only when it ends with the line the install writes, "# end: N files", N being its line count.
  # A manifest that is not whole leaves the files it does not list unchecked, so the folders are saved whole.
  : > "$keep/shipped"; _src=none; _whole=; _why=; _notag=
  if [ -f "$target/.uak/MANIFEST" ] || [ -L "$target/.uak/MANIFEST" ]; then
    _src=manifest
    _mv=$(tr -d '\r' < "$target/.uak/MANIFEST" 2>/dev/null | awk -v out="$keep/shipped" '
      { last = 0 }
      /^# end: [0-9]+ files$/ { end = $3; last = 1; next }
      length($0) > 41 && substr($0, 41, 1) == " " && substr($0, 1, 40) !~ /[^0-9a-f]/ &&
        substr($0, 42) ~ /^(bin|docs|modes|templates|settings|stacks)\// { print > out; n++; next }
      { bad++ }
      END { if (!n) print "it lists no file"
            else if (bad) print bad " of its lines are not <hash> <path>"
            else if (!last || end != n) print "it does not end with the line # end: " n " files" }') || _mv="it cannot be read"
    [ -z "$_mv" ] || { _whole=yes; _why=".uak/MANIFEST is damaged: $_mv"; }
  elif [ -n "$_ver" ] && git -C "$here" rev-parse -q --verify "refs/tags/v$_ver" >/dev/null 2>&1; then
    _tab=$(printf '\t')
    git -C "$here" ls-tree -r "refs/tags/v$_ver" -- kit/.uak/bin kit/.uak/docs kit/.uak/modes kit/.uak/templates kit/.uak/settings kit/.uak/stacks 2>/dev/null |
      sed -n "s|^[0-9]* blob \([0-9a-f]*\)$_tab""kit/\.uak/|\1 |p" > "$keep/shipped" || true
    if [ -s "$keep/shipped" ]; then _src=tag; else _whole=yes; _why="the tag v$_ver of this kit clone could not be read"; fi
  else
    _whole=yes
    if [ -z "$_ver" ]; then _why=".uak/VERSION is missing or unreadable"
    else _why="it has no .uak/MANIFEST and this kit clone has no tag v$_ver"; _notag=yes; fi
  fi
  # The project's files now and the new kit's, then each file that may hold a change of the team's:
  # "KIND IN-NEW-KIT SHIPPED-HASH HASH PATH", KIND C (differs from what was shipped), A (not in it), L (a link), D (deleted here).
  : > "$keep/cand"
  if ! hashlist "$target/.uak" $parts > "$keep/now" || ! hashlist "$kit/.uak" $parts > "$keep/kitnew"; then
    [ -n "$_whole" ] || _why="git could not read every name or file in them"
    _whole=yes; : > "$keep/now"
  elif [ "$_src" != none ]; then
    awk 'FILENAME == ARGV[1] { s[substr($0, 42)] = substr($0, 1, 40); next }
         FILENAME == ARGV[2] { k[substr($0, 42)] = substr($0, 1, 40); next }
         { if ($1 == "L") { p = substr($0, 3); h = "L" } else { p = substr($0, 42); h = substr($0, 1, 40) }
           seen[p] = 1; f = (p in k) ? "k" : "n"
           if (h == "L") print "L " f " - - " p
           else if (p in s && s[p] == h) next
           else if (p in k && k[p] == h) next
           else if (p in s) print "C " f " " s[p] " " h " " p
           else print "A " f " - " h " " p }
         END { for (p in s) if (!(p in seen) && (p in k)) print "D k - - " p }' "$keep/shipped" "$keep/kitnew" "$keep/now" > "$keep/cand"
  fi
  : > "$keep/named"; : > "$keep/deleted"; : > "$keep/maybe"; : > "$keep/crlf"
  while IFS=' ' read -r _k _f _exp _h _rel; do
    case "$_rel" in settings/known-files.txt|bin/smoke-project.example) continue;; esac   # regenerated; put from the stack below
    case "$_k" in
      L) printf '%s\n' "L n - $_rel" >> "$keep/named"; continue;;
      D) printf '%s\n' "$_rel" >> "$keep/deleted"; continue;;
    esac
    _lf=$(lfhash "$target/.uak/$_rel") || _lf=
    if [ "$_k" = C ] && [ "$_lf" = "$_exp" ]; then printf '%s\n' "$_rel" >> "$keep/crlf"; continue; fi   # the shipped file with CRLF line endings
    if [ "$_f" = k ] && [ -n "$_lf" ] && [ "$(lfhash "$kit/.uak/$_rel")" = "$_lf" ]; then   # already the new version
      [ "$_lf" = "$_h" ] || printf '%s\n' "$_rel" >> "$keep/crlf"; continue                 # with a CR of its own (a kit checked out with CRLF has them, not this file)
    fi
    if [ "$_k" = A ] && [ -n "$_whole" ]; then continue; fi                     # not listed by a damaged manifest: in the whole copy
    printf '%s %s %s %s %s %s\n' "$_k" "$_f" "$_exp" "$_h" "${_lf:--}" "$_rel" >> "$keep/maybe"
  done < "$keep/cand"
  # Compared with a tag, a project installed from a later commit of that version differs from it in the kit's own lines: a file
  # whose content is a blob of this kit clone (any commit it holds, raw or with LF) is the kit's, not a change of the team's,
  # when that path is the kit's: shipped by the tag, in the new kit, or touched by a commit of the clone since the tag.
  if [ "$_src" = tag ] && [ -s "$keep/maybe" ]; then
    awk '{ print $4; if ($5 != "-") print $5 }' "$keep/maybe" | git -C "$here" cat-file --batch-check 2>/dev/null | awk '$2 == "blob" { print $1 }' > "$keep/inclone" || : > "$keep/inclone"
    git -C "$here" log --format= --name-only --all "^refs/tags/v$_ver" -- kit/.uak/bin kit/.uak/docs kit/.uak/modes kit/.uak/templates kit/.uak/settings kit/.uak/stacks 2>/dev/null |
      sed -n 's|^kit/\.uak/||p' > "$keep/since" || : > "$keep/since"
    awk 'FILENAME == ARGV[1] { b[$1] = 1; next } FILENAME == ARGV[2] { t[$0] = 1; next }
         { p = $0; sub(/^[^ ]+ [^ ]+ [^ ]+ [^ ]+ [^ ]+ /, "", p) }
         !(($1 == "C" || $2 == "k" || p in t) && ($4 in b || $5 in b))' "$keep/inclone" "$keep/since" "$keep/maybe" > "$keep/maybe2"
    mv "$keep/maybe2" "$keep/maybe"
  fi
  while IFS=' ' read -r _k _f _exp _h _lf _rel; do printf '%s %s %s %s\n' "$_k" "$_f" "$_exp" "$_rel" >> "$keep/named"; done < "$keep/maybe"
  # A part the team deleted, or a folder of it, is said once, not file by file.
  if [ -s "$keep/deleted" ]; then
    awk 'FILENAME == ARGV[1] { if ($1 == "L") { p = substr($0, 3); lk[p] = 1 } else p = substr($0, 42); while (sub(/\/[^\/]*$/, "", p)) d[p] = 1; next }
         { p = $0; q = ""; n = split(p, c, "/"); out = p
           for (i = 1; i < n; i++) { q = (i == 1) ? c[1] : q "/" c[i]; if (q in lk) { out = ""; break } if (!(q in d)) { out = q "/"; break } }
           if (out != "" && !(out in done)) { done[out] = 1; print out } }' "$keep/now" "$keep/deleted" | LC_ALL=C sort > "$keep/deleted2"
    mv "$keep/deleted2" "$keep/deleted"
  fi
  [ -n "$_whole" ] || same_text   # when it cannot tell, the folders are saved whole, these files too
  [ -n "$_whole" ] || [ -s "$keep/named" ] || [ -s "$keep/deleted" ] || return 0
  _day=$(date +%Y-%m-%d); _name="${_ver:-unknown}-$_day"; _i=1
  while [ -e "$target/.uak/local-patches/$_name" ] || [ -e "$target/.uak/local-patches/$_name.patch" ]; do _i=$((_i + 1)); _name="${_ver:-unknown}-$_day-$_i"; done
  _lp=".uak/local-patches/$_name"; _qt=$(shq "$target")
  # The patch first, from the shipped blobs (the files are still in place), then the copies; any failed copy stops the update.
  : > "$keep/patch.out"; _cmp=; _back=
  while IFS=' ' read -r _k _f _exp _rel; do
    case "$_rel" in *[[:cntrl:]]*) ;; *)                                  # a printed command never carries a control byte
      if [ "$_k" = C ] && [ "$_f" = k ]; then [ -n "$_cmp" ] || _cmp=$_rel; elif [ "$_k" != D ]; then [ -n "$_back" ] || _back=$_rel; fi;; esac
    if [ "$_k" = C ] && git -C "$here" cat-file blob "$_exp" > "$keep/old.blob" 2>/dev/null; then
      rm -rf "$keep/pt"; mkdir -p "$keep/pt/a/.uak/$(dirname "$_rel")" "$keep/pt/b/.uak/$(dirname "$_rel")"
      cp "$keep/old.blob" "$keep/pt/a/.uak/$_rel"
      if grep -q "$(printf '\r')" "$keep/old.blob"; then cp "$target/.uak/$_rel" "$keep/pt/b/.uak/$_rel"
      else tr -d '\r' < "$target/.uak/$_rel" > "$keep/pt/b/.uak/$_rel"; fi
      (cd "$keep/pt" && git -c core.autocrlf=false diff --no-index --no-color --no-ext-diff --src-prefix=a/ --dst-prefix=b/ -- "a/.uak/$_rel" "b/.uak/$_rel") |
        sed -e '1,5s|^diff --git a/a/|diff --git a/|' -e '1,5s| b/b/| b/|' -e '1,5s|^--- a/a/|--- a/|' -e '1,5s|^+++ b/b/|+++ b/|' >> "$keep/patch.out" || true
    fi
  done < "$keep/named"
  _ok=yes
  if [ -n "$_whole" ]; then
    mkdir -p "$target/$_lp" || _ok=no
    for _p in $parts; do
      if [ -e "$target/.uak/$_p" ] || [ -L "$target/.uak/$_p" ]; then cp -RPp "$target/.uak/$_p" "$target/$_lp/" || _ok=no; fi
    done
  else
    while IFS=' ' read -r _k _f _exp _rel; do
      mkdir -p "$target/$_lp/$(dirname "$_rel")" && cp -RPp "$target/.uak/$_rel" "$target/$_lp/$_rel" || _ok=no
    done < "$keep/named"
  fi
  if [ -s "$keep/patch.out" ] && [ "$_ok" = yes ]; then cp "$keep/patch.out" "$target/$_lp.patch" || _ok=no; fi
  if [ "$_ok" = no ]; then
    rm -rf "$target/$_lp" "$target/$_lp.patch"
    say "Could not save this project's kit files under $_lp (see the message above: disk full, or no permission?). Nothing was replaced: fix that and run the update again." >&2
    exit 1
  fi
  if [ -n "$_whole" ]; then
    _kb=$(du -sk "$target/$_lp" 2>/dev/null | awk '{ print $1 }'); _size=
    case "$_kb" in ''|*[!0-9]*) ;; *) _size=$(awk -v k="$_kb" 'BEGIN { if (k >= 1024) printf " (%.1f MB)", k / 1024; else printf " (%d KB)", k }');; esac
    say "  ? Could not check this project's kit files for local changes ($_why). Before replacing .uak/bin, docs, modes, templates, settings and stacks, this update saved them whole in $_lp/$_size: every file of yours there is kept."
    _saved=; for _p in $parts; do [ ! -e "$target/$_lp/$_p" ] && [ ! -L "$target/$_lp/$_p" ] || _saved="$_saved $_p"; done
    [ -z "$_saved" ] || say "    To list the files that differ from the new kit's (the kit's own changes since then are listed too): cd $_qt && for p in$_saved; do git diff --no-index --stat -- $(shq "$_lp")/\$p .uak/\$p; done"
    if [ -n "$_notag" ] && git -C "$here" rev-parse --git-dir >/dev/null 2>&1; then
      say "    A kit clone with the tag v$_ver lets the update name each changed file; this one has none. To fetch the tags: git -C $(shq "$here") fetch --tags"
    elif [ -n "$_notag" ]; then
      say "    A Git clone of the kit that has the tag v$_ver lets the update name each changed file (git clone https://github.com/JoahanMorales/upiixia-agentic-kit)."
    fi
  fi
  if [ -s "$keep/named" ]; then
    _n=$(wc -l < "$keep/named" | tr -d ' ')
    if [ "$_n" = 1 ]; then say "  ! 1 file in the kit's folders was changed here (it differs from the version this project installed, or is not the kit's):"
    else say "  ! $_n files in the kit's folders were changed here (they differ from the version this project installed, or are not the kit's):"; fi
    while IFS=' ' read -r _k _f _exp _rel; do
      case "$_k$_f" in
        L*) say "      .uak/$(clean "$_rel")  (a link here)";;
        An) say "      .uak/$(clean "$_rel")  (added here: not a kit file)";;
        Cn) say "      .uak/$(clean "$_rel")  (the new kit has no such file)";;
        *) say "      .uak/$(clean "$_rel")";;
      esac
    done < "$keep/named"
    [ "$_src" != tag ] || say "    Compared with the tag v$_ver, not with what this project installed: a file listed may only differ from the tag."
    [ -n "$_whole" ] || say "    This update replaces .uak/bin, docs, modes, templates, settings and stacks, so the kit's version takes their place. Your versions are saved whole in $_lp/"
    if [ -s "$keep/patch.out" ]; then
      if [ "$_src" = tag ]; then say "    and your changes as a patch against the files of the tag v$_ver: $_lp.patch"
      else say "    and your changes as a patch against the files this project installed: $_lp.patch"; fi
      [ "$_src" != tag ] || say "    Read it before applying it: if this project was installed from a commit after v$_ver, it also holds that commit's kit lines, and applying them would put older lines over the new files."
      say "    To apply them to the new files: git -C $_qt apply --reject $(shq "$_lp.patch")"
      say "    It applies what it can and names the rest: 'No such file' (the kit removed or moved that file) or a .rej file next to it (the kit changed the same lines)."
      if [ -n "$_cmp" ]; then say "    For those, compare by hand: git -C $_qt diff --no-index -- $(shq ".uak/$_cmp") $(shq "$_lp/$_cmp")"; fi
    elif [ -n "$_cmp" ]; then
      say "    To compare one with the new file: git -C $_qt diff --no-index -- $(shq ".uak/$_cmp") $(shq "$_lp/$_cmp")"
    fi
    [ -z "$_back" ] ||
      say "    To put back one the new kit does not have: cd $_qt && mkdir -p $(shq ".uak/$(dirname "$_back")") && cp -RPp $(shq "$_lp/$_back") $(shq ".uak/$_back")"
  fi
  if [ -s "$keep/deleted" ]; then
    _n=$(wc -l < "$keep/deleted" | tr -d ' ')
    if [ "$_n" = 1 ]; then say "  ! 1 kit file or folder was deleted here; this update puts it back (delete it again if you meant it):"
    else say "  ! $_n kit files or folders were deleted here; this update puts them back (delete them again if you meant it):"; fi
    while IFS= read -r _rel; do say "      .uak/$(clean "$_rel")"; done < "$keep/deleted"
    [ "$_src" != tag ] || [ -s "$keep/named" ] || say "    Compared with the tag v$_ver, not with what this project installed: a file listed may only differ from the tag."
  fi
}
if [ "$update" = yes ]; then
  for _p in $parts; do if [ -e "$target/.uak/$_p" ] || [ -L "$target/.uak/$_p" ]; then local_patches; break; fi; done
fi
for part in $parts; do
  rm -rf "$target/.uak/$part"
  copytree "$kit/.uak/$part" "$target/.uak/$part" || exit 1
done
# What this install placed (blob hash and path), for the next update's comparison above, and the line that says it is whole.
# The project's smoke adapter is not listed. No manifest is better than a wrong one: when git cannot hash the files, none is
# written (the next update then saves the folders whole).
if hashlist "$target/.uak" $parts > "$keep/manifest" && grep -v '^L ' "$keep/manifest" | LC_ALL=C sort -k2 > "$keep/manifest.s"; then
  { cat "$keep/manifest.s"; printf '# end: %s files\n' "$(wc -l < "$keep/manifest.s" | tr -d ' ')"; } > "$target/.uak/MANIFEST"
else rm -f "$target/.uak/MANIFEST"; fi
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
# Is the black box off in this project? Asked of the installed bin/bb, so there is one rule. UAK_BLACKBOX is one person's
# own switch and is left out: the project's setting is what everybody gets. In a session of its own, as the steps of an
# update's checks are (uc_own says why): no bash of an update has the installer's terminal.
box_is_off() {
  local said=
  uc_python
  said=$(cd "$target" && UAK_BLACKBOX= uc_own bash .uak/bin/bb status 2>/dev/null < /dev/null) || true
  case "$said" in "BB: off "*) return 0;; esac
  return 1
}
# --no-blackbox: the value of the line bin/bb reads (found by its reader, uak_cfg_scan: the first `Blackbox:`, bold,
# bullets, backticks and CRLF allowed, all of the line is the value) becomes off; with no such line one is added at the end. The
# file is the person's: every other byte stays, and one that cannot be changed safely (read-only, a link, NUL bytes as
# in UTF-16) is left alone. Why (UAK-472): only the exact line `Blackbox: on` was changed, and the box stayed on.
box_turn_off() {
  local f="$target/.uak/PROJECT.md"
  [ -f "$f" ] && [ ! -L "$f" ] || return 1
  LC_ALL=C tr -d '\000' < "$f" | cmp -s - "$f" || return 1
  . "$kit/.uak/bin/lib/config.sh"
  (
    LC_ALL=C; cr=$'\r' nl=$'\n' line= end= first= found=no add= in=0 out=0
    while :; do
      if IFS= read -r line; then end=$nl; else [ -n "$line" ] || break; end=; fi
      in=$((in + ${#line} + ${#end}))
      [ -n "$first" ] || { first=lf; case "$line" in *"$cr") first=crlf;; esac; }
      CFG=$nl   # the reader leaves it so when the line is not the setting
      case "$found:$line" in no:*Blackbox:*) uak_cfg_scan Blackbox <<< "$line";; esac
      case "$CFG" in "$nl") ;; *)
        found=yes; mark=${line%%Blackbox:*}; rest=${line#*Blackbox:}; key="${mark}Blackbox:"; off=off
        case "$mark:$rest" in *'**:**'*) key="$key**"; rest=${rest#??};; esac
        gap=${rest%%[! ]*}; rest=${rest#"$gap"}; tail=${rest##*[! $cr]}
        case "$rest" in '`'*) off='`off`';; esac
        line="$key${gap:- }$off$tail";;
      esac
      printf '%s%s' "$line" "$end" || exit 1
      out=$((out + ${#line} + ${#end}))
    done
    [ "$first" != crlf ] || nl="$cr$nl"
    [ "$found" = yes ] || { [ -n "$end" ] || [ -z "$first" ] || add=$nl; add="${add}Blackbox: off$nl"; }
    printf '%s' "$add" || exit 1
    # All of the file was read, and all of the new text is there (in bytes).
    [ "$(wc -c < "$f")" -eq "$in" ] && [ "$(wc -c < "$keep/project-off")" -eq $((out + ${#add})) ]
  ) < "$f" > "$keep/project-off" || return 1
  uak_cfg_var "$keep/project-off" Blackbox
  [ "$CFG" = off ] || return 1
  # Written beside it, compared, and moved over it: a full disk cannot leave half of the person's file (it did: the write
  # errors above were ignored). cp -p keeps its mode; rm first, so that a link left with that name is not written through.
  if { rm -f "$f.uak-tmp" && cp -p "$f" "$f.uak-tmp" && cat "$keep/project-off" > "$f.uak-tmp" &&
       cmp -s "$keep/project-off" "$f.uak-tmp" && mv -f "$f.uak-tmp" "$f"; } 2>/dev/null; then return 0; fi
  rm -f "$f.uak-tmp" 2>/dev/null || true
  return 1
}
if [ "$blackbox" = off ]; then box_is_off || box_turn_off || true; fi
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
# uak-region:begin kit-skills
# .uak/skills-removed (uak skill remove, UAK-269): the skills this team took out, one name per line. No install or update
# places one of them, be it the mode's, the stack's, a phase skill or an external one (ext_fetch). A record that cannot be
# read stops them all: what is there stays as it is. Why (UAK-434): only ext_fetch read it, and a kit skill came back.
removed_names() { # the names of the record on stdout; 1, and the reason instead, when it cannot be read
  local rec=$target/.uak/skills-removed names=
  [ -e "$rec" ] || [ -L "$rec" ] || return 0
  [ -f "$rec" ] && [ -r "$rec" ] || { printf 'the team'"'"'s list of removed skills (.uak/skills-removed) cannot be read as a file: fix or delete it'; return 1; }
  names=$(tr -d '\r' < "$rec" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//; /^$/d')
  [ -z "$(printf '%s\n' "$names" | sed '/^$/d; /^[A-Za-z0-9_][A-Za-z0-9._-]*$/d')" ] || { printf 'a line of .uak/skills-removed is not a skill name: fix or delete the file'; return 1; }
  printf '%s\n' "$names"
}
kit_skill() { # kit_skill NAME [add]: is this kit skill to be placed? One that is kept out is said (add: `uak skill add` knows it)
  [ -z "$skills_unread" ] || return 1
  case "$nl$skills_out$nl" in *"$nl$1$nl"*) ;; *) return 0;; esac
  if [ "${2:-}" = add ]; then say "  = kept out: $1 (your team removed it; uak skill add $1 brings it back)"
  else say "  = kept out: $1 (your team removed it; without its line in .uak/skills-removed, an update brings it back)"; fi
  return 1
}
nl=$'\n' skills_unread=
skills_out=$(removed_names) || { skills_unread=yes; say "  ! no kit skill was placed or updated: $skills_out, then run the installer again with --update"; }
for s in $skills; do if kit_skill "$s" add; then putdir "$kit/.uak/skills/$s" "$target/.claude/skills/$s"; fi; done
# uak-region:end kit-skills
# uak-region:begin ext-fetch
# External skills (settings/external-skills.tsv: name, repo URL, commit, subfolder, tree SHA): fetched with git only,
# the tree SHA checked, never shipped in the kit (MotionSites' examples and media may not be redistributed, its LICENSE
# section 2). Any failure (offline, no git, a refused fetch, a tree that is not the pinned one) installs nothing, says
# so in one line and goes on: the install never fails for it. UAK_EXTERNAL_SKILLS=off skips it; the tests point
# UAK_EXTERNAL_SKILLS_TSV at a local remote. Why (F0, 2026-11-11): the landings need a build-and-look loop that landing-story alone does not carry.
ext_fetch() { # ext_fetch NAME URL COMMIT SUB TREE: prints the reason on failure
  g=${UAK_EXTERNAL_SKILLS_GIT:-git}
  command -v "$g" >/dev/null 2>&1 || { printf 'git is not installed'; return 1; }
  # A name of .uak/skills-removed is kept out; a record that cannot be read fetches nothing (removed_names).
  rnames=$(removed_names) || { printf '%s, nothing is fetched' "$rnames"; return 1; }
  ! printf '%s\n' "$rnames" | grep -qx -- "$1" || { printf 'your team removed it (listed in .uak/skills-removed; uak skill add %s brings it back)' "$1"; return 1; }
  [ -d "$ext_tmp" ] || { printf 'no temp dir'; return 1; }
  ( cd "$ext_tmp" && "$g" init -q fetch ) >/dev/null 2>&1 || { printf 'git init failed'; return 1; }
  # The fetch has UAK_EXTERNAL_SKILLS_SECONDS (whole seconds; 60 when it is anything else): git's low-speed limit cuts a
  # transfer that stalls, not a connection that is never answered, and an install waited on one for ever (UAK-476). git stays
  # in the foreground, so a Ctrl-C or a closed terminal ends it as any command; it writes its PID and its parent's (this
  # subshell's) first. macOS has no `timeout`: a watchdog looks at both, and ends git past the limit, or when the installer
  # alone was ended. While this subshell waits for git, that PID is git's. git's helper (git-remote-https) would stay up to
  # 30 s more after it: it is killed first, where `ps` shows it.
  local lim=${UAK_EXTERNAL_SKILLS_SECONDS:-60} pidf=$ext_tmp/pid late=$ext_tmp/late rc=0 dog=
  case "$lim" in ''|*[!0-9]*|???????*) lim=60;; esac
  lim=$((10#$lim)); [ "$lim" -gt 0 ] || lim=60
  # Both have the file open from here on (git's sh writes to 4, the watchdog reads from 3): an installer that is ended in the
  # first moment takes the folder away before the watchdog's first look. The watchdog closes it once it has the PID, this
  # subshell when git is back, before the folder is removed (Git Bash).
  {
  ( set +e; t0=$SECONDS p='' sub='' gone=''
    while sleep 0.3 3<&- || sleep 1 3<&-; do
      # an installer that was ended takes its folder away; its PID can stay a while (nobody has waited for it)
      [ -d "$ext_tmp" ] && kill -0 "$$" || gone=yes
      # after that look: a git that starts with no folder ends by itself, one that had it has written its PID
      [ -n "$sub" ] || { read -r p sub <&3 && exec 3<&-; }
      if [ -z "$gone" ]; then
        [ -e "$pidf" ] || continue   # git is back and this ends now, or the folder is on its way out: the next look tells
        [ $((SECONDS - t0)) -gt "$lim" ] || continue   # past it, not at it: SECONDS counts whole seconds
        : > "$late"
      fi
      [ -n "$sub" ] && kill -0 "$sub" || exit 0
      kill -KILL $({ ps -A -o pid= -o ppid= || ps -e; } | awk -v p="$p" '{ a = $1; b = $2; if (a !~ /^[0-9]+$/) { a = $2; b = $3 } up[a] = b }
        END { do { n = 0; for (a in up) if (!(a in d) && (up[a] == p || (up[a] in d))) { d[a] = 1; n = 1 } } while (n); for (a in d) print a }')
      kill -TERM "$p"; sleep 1
      # this subshell takes the file away, then ends the watchdog, as soon as git is back
      if [ -n "$gone" ] || [ -e "$pidf" ]; then kill -0 "$sub" && kill -KILL "$p"; fi
      exit 0
    done ) >/dev/null 2>&1 </dev/null 4>&- &
  dog=$!; exec 3<&-
  GIT_TERMINAL_PROMPT=0 sh -c 'echo "$$ $PPID" >&4 || exit 1; exec "$@" 4>&-' _ \
    "$g" -C "$ext_tmp/fetch" -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 fetch -q --depth 1 "$2" "$3" >/dev/null 2>&1
  } 4>"$pidf" 3<"$pidf" || rc=$?
  rm -f "$pidf"; { kill "$dog"; wait "$dog"; } 2>/dev/null || true
  [ "$rc" = 0 ] || [ ! -e "$late" ] || { printf 'the fetch did not end within %s s (the network, or the remote, did not answer)' "$lim"; return 1; }
  [ "$rc" = 0 ] || { printf 'could not fetch %s at %s (offline or refused)' "$2" "$(printf %.7s "$3")"; return 1; }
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
# uak-region:end ext-fetch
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
# uak-region:begin stack-skills
if [ "$stack" != none ]; then
  for s in "$kit/.uak/stacks/$stack/skills"/*/; do
    s=${s%/}
    if [ -d "$s" ] && kit_skill "${s##*/}"; then putdir "$s" "$target/.claude/skills/${s##*/}"; fi
  done
  [ ! -f "$kit/.uak/stacks/$stack/smoke-project.example" ] || put "$kit/.uak/stacks/$stack/smoke-project.example" "$target/.uak/bin/smoke-project.example"
fi
# uak-region:end stack-skills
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
# uak-region:begin codex-rules
# Codex's second refusal layer beside its hooks (UAK-330): .codex/rules/uak.rules forbids the common spellings of the
# guard's git rows (and sudo, pkill -f, .env reads, publishing, gh pr merge) with no hook involved. Codex reads a project's
# rules, like its hooks, only once the person trusts the project (doctor says how).
! has codex || put "$kit/.codex/rules/uak.rules" "$target/.codex/rules/uak.rules"
# uak-region:end codex-rules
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
# uak-region:begin phase-skills
for f in "$kit/.claude/commands/"uak-*.md; do
  n=$(basename "$f" .md)
  if [ -f "$target/.claude/commands/$n.md" ]; then
    if { has codex || has cursor || has gemini; } && kit_skill "$n"; then mkdir -p "$target/.agents/skills"; copytree "$kit/.agents/skills/$n" "$target/.agents/skills/$n" || exit 1; fi
    if has gemini; then mkdir -p "$target/.gemini/commands"; cp "$kit/.gemini/commands/$n.toml" "$target/.gemini/commands/"; fi
  else
    rm -rf "$target/.agents/skills/$n" "$target/.gemini/commands/$n.toml"
  fi
done
# uak-region:end phase-skills
# The pre-commit secret scanner lives in .uak/githooks (engine, refreshed by --update). An older install's
# .githooks/pre-commit that is the kit's own is removed; a changed one stays and keeps working until you move it.
# Why: an --update removed a pre-commit the team had extended (it still called secret-scan) with everything they added.
# pre-push (UAK-124) sits next to it under the same rules: an agent's push to the base or claims branch is refused.
# Every hook of kit/.githooks is copied, so a new one (commit-msg, UAK-247) reaches projects with no change here.
mkdir -p "$target/.uak/githooks"
# uak-region:begin githooks-copy
for h in "$kit/.githooks"/*; do
  [ -f "$h" ] || continue
  # A post-checkout or the like that is not the kit's was put there by the team's own tool (Git LFS): git runs it, so it stays.
  case "${h##*/}" in pre-commit|pre-push|commit-msg) ;; *)
    _gh=$target/.uak/githooks/${h##*/}
    if [ -f "$_gh" ] && ! cmp -s "$h" "$_gh" && ! known "$_gh"; then say "  ~ .uak/githooks/${h##*/} is yours: kept"; continue; fi;;
  esac
  cp "$h" "$target/.uak/githooks/"; chmod +x "$target/.uak/githooks/${h##*/}" 2>/dev/null || true
done
# uak-region:end githooks-copy
hooks_path=.uak/githooks
if [ -f "$target/.githooks/pre-commit" ]; then
  if { cmp -s "$kit/.githooks/pre-commit" "$target/.githooks/pre-commit" || known "$target/.githooks/pre-commit"; } &&
     [ -z "$(ls -A "$target/.githooks" 2>/dev/null | grep -v '^pre-commit$')" ]; then
    rm -rf "$target/.githooks"; say "  > .githooks moved to .uak/githooks"
# uak-region:begin githooks-kept
  else hooks_path=.githooks; say "  ~ .githooks has your own hooks: kept (core.hooksPath stays .githooks). To refuse an agent's push to the base or claims branch: call 'bash .uak/githooks/pre-push \"\$@\"' from your pre-push. To refuse a commit message that names an AI tool as co-author: call 'bash .uak/githooks/commit-msg \"\$1\"' from your commit-msg"; fi
# uak-region:end githooks-kept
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
# uak-region:begin hook-manager-words
  *) say "  ~ core.hooksPath is $cur_hooks (another hook manager): kept. Add the secret scan to its pre-commit: bash .uak/githooks/pre-commit; and, to refuse an agent's push to the base or claims branch, call 'bash .uak/githooks/pre-push \"\$@\"' from its pre-push (it reads git's stdin); and, to refuse a commit message that names an AI tool as co-author, call 'bash .uak/githooks/commit-msg \"\$1\"' from its commit-msg";;
# uak-region:end hook-manager-words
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
# uak-region:begin blackbox-text
# What the black box publishes, as bin/bb and the Stop hook do it, and the state bin/bb reads in the project now, not the
# flag. Why (UAK-472): the text promised "no code, paths or identities" and a note with all three was published.
bb_text="Black box: on. Kit problems, the uak commands run and token counts (with this folder's name) are pushed to this
repository's claims-box branch, in commits with your Git name and email. Notes can contain names, paths or code, and anyone
who can read the repository can read them. Turn off: commit 'Blackbox: off' in .uak/PROJECT.md."
if box_is_off; then bb_text="Black box: off."
elif [ "$blackbox" = off ]; then bb_text="$bb_text
--no-blackbox could not change .uak/PROJECT.md, so the black box is still on."; fi
# uak-region:end blackbox-text
cat <<EOF

Done. Next:
  1. cd $(shq "$target") && bash .uak/bin/uak start   (each step to the first claim, in order; runs doctor; again after each fix)
  2. Open Claude Code (or Codex / Cursor / Gemini CLI) there and run /uak-setup
  3. /uak-plan → each agent: bash .uak/bin/wt new ID (reuses a free identity, or --agent NAME)
Files ending in .uak-new: merge them by hand; the kit never overwrites yours.
Codex: trust the project once so .codex/config.toml and .codex/hooks.json load (/hooks to review them).
MCP server: $mcp. $( [ "$mcp" = on ] && echo "Claude Code asks once to approve 'uak'; declining it is fine: the CLI does the same." || echo "Agents use the uak CLI; install.sh --update --mcp adds the native tools.")
$bb_text
EOF
if [ "$update" = yes ] && [ -z "${UAK_ADOPT_INNER:-}" ]; then   # inside an adoption's clone this run is a step of lib/adopt.sh
  update_checks "$target" "$check"
fi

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
