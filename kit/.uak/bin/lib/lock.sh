# shellcheck shell=bash
# A lock between processes that does not trust mkdir (UAK-291; the mechanism is UAK-284's, moved out of the guard's
# agents_lock so that every lock of the kit can use it). Bash 3.2+, builtins and POSIX tools only, no flock.
#   uak_lock_take DIR LOOKS [SECONDS [PAUSE]]  0: held · 1: LOOKS looks at a lock someone else holds, given up (this
#                                              process's name taken out) · 2: the name could not be written three times
#                                              (space, permissions), or a bad argument · 3: this process already has a
#                                              name in DIR (a lock is not taken twice)
#   uak_lock_held DIR   0 while this process's name is still in DIR (taken and not cleared as a dead holder's since)
#   uak_lock_drop DIR   takes this process's name out, then removes DIR if it is empty; 1 when the name was gone
#   uak_dir_new DIR     makes DIR, a new folder no other process also "made" (UAK-292; below)
#   uak_lock_exit       drops every lock this process has a name in: call it from the caller's own EXIT trap (the
#                       library sets no trap: a `trap … EXIT` here would replace the caller's)
# DIR is the lock's path (the same text for take, held and drop); LOOKS bounds the wait (a look every 0.1 s); SECONDS is
# the age at which an EMPTY lock is taken again (default 30); PAUSE is the tests' seam (below), empty outside tests.
# State: UAK_LOCK_MINE, the paths of this process's names, one a line (two locks never mix, and a subshell that takes a
# lock its parent has a name in gets 3 instead of waiting for itself), and UAK_LOCK_NAME, a scratch result. Functions
# and globals all start with uak_lock / UAK_LOCK. A caller running with `set -f` cannot use it (names are read by glob).
#
# Why: mkdir is NOT exclusive everywhere: the Rust coreutils (uutils, up to 0.10; Ubuntu 26.04, the CI runners) check
# that the path is absent, call mkdir(2), and exit 0 when it failed but the path is a directory by then, so two
# processes can both "make" the lock (UAK-284: CI rounds of 6 and 8 subagent launches allowed with cap 4). A made lock
# is therefore only a place: a process holds it once its own name, a file o.PID.TOKEN[.START] written after the mkdir,
# is the only name in it. Of two names in one lock the later one sees the earlier, so two processes never hold it at
# once. Beside other names the rule needs no luck: a name before every other (PID, then TOKEN, as numbers) stays and
# waits, judging the first other as a holder; a later one takes its name out and removes the lock if it is empty
# (rmdir: it fails while a name is in it), so two names that see each other leave one holder, never an empty lock. A
# holder leaves only its own name. A holder whose process is gone (kill -0) is broken by removing that very file, one rm
# that fails when the lock is no longer the one read; only the process whose rm took the file away removes the lock
# (rmdir). Before UAK-282 a waiter moved the whole lock away and with it the next holder's live lock (CI run
# 46928023905: 8 allowed, cap 4).
# UAK-284: a process killed between its mkdir and its name, or between its rm and its rmdir, left an EMPTY lock that
# every later taker waited for and was refused by, for ever. An empty lock unchanged for SECONDS (a dead taker's: mkdir
# and the file took 63 ms at most in 12000 tries on a loaded Linux; a whole subagent launch took 10 s on a loaded
# Windows machine) is removed with rmdir, which fails if a name was written in it meanwhile. A taker stopped in its gap
# for longer may write its name in a lock made since or find its lock gone (the write fails: it starts over); either
# way the names rule.
# A holder's file also carries when its process started, where it reads one way and stays the same: Linux, field 22 of
# /proc/PID/stat; macOS, `ps -o lstart=` in C and UTC (whole seconds). A holder whose number now belongs to a process
# started at another time is dead. Elsewhere (Git Bash, Cygwin, BSD) the file has no start and kill -0 alone judges it.
# A file "pid" in the lock is the lock of a guard before UAK-282 (its content the pid, with an "at" file beside it), or
# of the read cache before UAK-292 (PID.TOKEN, maybe CRLF): the PID before the first dot is the one judged, so an older
# kit's live holder (a worktree on an older branch shares the cache) is waited for, never broken.
#
# Tests only (PAUSE=FILE): a line in FILE.at per look at a lock someone else holds (the pid read), then a stop, the
# holder not judged yet, until FILE exists (30 s at most); a line in FILE.mk per lock made, and the same stop before the
# name; a line in FILE.in per name written, then a stop while FILE.in.hold exists; a line in FILE.saw per reading of
# other names beside one's own ("stay" or "off"), then a stop while FILE.saw.hold exists.
# The bound is kept in `looks`, not a one-letter name: a caller's function that the take calls (a test's kill or
# wait helper setting a global n) shrank it by bash's dynamic scope (UAK-292, test_read_cache's paused cleaner).
# Cost: the uncontended take starts one process (mkdir; and ps on macOS, for the start), the drop two (rm, rmdir).
uak_lock_take() {
  local l="${1:-}" looks="${2:-}" b="${3:-30}" p="${4:-}" i=0 e=0 w=0 o= f= k= pid= j= m= me= tok= st= s= how= at= seen= in= rp=")" \
    IFS=$' \t\n' nl=$'\n'
  case "$looks" in ''|*[!0-9]*) printf 'uak_lock_take: LOOKS must be a whole number: %s\n' "$looks" >&2; return 2;; esac
  case "$b" in ''|*[!0-9]*) printf 'uak_lock_take: SECONDS must be a whole number: %s\n' "$b" >&2; return 2;; esac
  [ -n "$l" ] || { printf 'uak_lock_take: no lock path\n' >&2; return 2; }
  case "$nl${UAK_LOCK_MINE:-}" in *"$nl$l/o."*) return 3;; esac
  case "${OSTYPE:-}" in linux*) how=proc;; darwin*) how=ps;; esac
  pid=$$ s= tok=$RANDOM$RANDOM
  if [ "$how" = proc ]; then { read -r s < "/proc/$pid/stat"; } 2>/dev/null; set -- ${s##*$rp}; s=${20:-}
  elif [ "$how" = ps ]; then s=$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$pid" 2>/dev/null); s=${s//[!A-Za-z0-9]/}; fi   # kit-lint: ok (a date)
  me="o.$$.$tok${s:+.$s}"
  while :; do
    at=at o= pid= st=
    if [ -n "$in" ]; then
      # Mine is in the lock. Alone: held. Beside a name before mine (or a guard's "pid" from before UAK-282): taken
      # out, the lock removed if empty, and a wait. Beside later names only: it stays, the first of them judged below.
      k=
      for f in "$l"/o.* "$l/pid"; do
        [ "$f" != "$l/$me" ] && [ -f "$f" ] || continue
        [ -n "$o" ] || o=$f
        case "$f" in */pid) k=off; break;; esac
        s=${f##*/o.}; j=${s#*.}; s=${s%%.*}; j=${j%%.*}
        if [ "$s" -lt $$ ] 2>/dev/null || { [ "$s" = $$ ] && [ "$j" -lt "$tok" ] 2>/dev/null; }; then k=off; break; fi
      done
      [ -n "$o" ] || return 0
      if [ -n "$p" ]; then printf '%s\n' "${k:-stay}" >> "$p.saw"; j=0
        while [ -e "$p.saw.hold" ] && [ "$j" -lt 600 ]; do j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1; done; fi
      [ -z "$k" ] || { rm "$l/$me" 2>/dev/null; rmdir "$l" 2>/dev/null; in= o= at=off; uak_lock_forget_ "$l/$me"; }
    elif mkdir "$l" 2>/dev/null; then at=mk pid=$$
    else
      for o in "$l"/o.* "$l/pid"; do [ -f "$o" ] && break; done
      [ -f "$o" ] || o=
    fi
    case "$o" in '') ;; */pid) pid=; { read -r pid < "$o"; } 2>/dev/null; pid=${pid%$'\r'}; pid=${pid%%.*};;
      *) pid=${o##*/o.}; st=${pid#*.}; pid=${pid%%.*}; case "$st" in *.*) st=${st#*.};; *) st=;; esac;; esac
    if [ -n "$p" ] && [ "$at" != off ]; then printf '%s\n' "$pid" >> "$p.$at"; j=0
      while [ ! -e "$p" ] && [ "$j" -lt 600 ]; do j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1; done; fi
    if [ "$at" = mk ]; then
      if { : > "$l/$me"; } 2>/dev/null; then w=0 in=1
        case "$nl${UAK_LOCK_MINE:-}" in *"$nl$l/$me$nl"*) ;; *) UAK_LOCK_MINE=${UAK_LOCK_MINE:-}$l/$me$nl;; esac
        if [ -n "$p" ]; then printf '%s\n' "$me" >> "$p.in"; j=0
          while [ -e "$p.in.hold" ] && [ "$j" -lt 600 ]; do j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1; done; fi
        continue
      fi
      rmdir "$l" 2>/dev/null; w=$((w + 1))
      [ "$w" -lt 3 ] || return 2
    elif [ -n "$o" ]; then e=0 s=
      if [ -n "$pid" ] && ! kill -0 "$pid" 2>/dev/null; then s=dead
      elif [ -n "$pid" ] && [ -n "$st" ] && [ "$o" != "$seen" ]; then seen=$o
        if [ "$how" = proc ]; then { read -r s < "/proc/$pid/stat"; } 2>/dev/null; set -- ${s##*$rp}; s=${20:-}
        elif [ "$how" = ps ]; then s=$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$pid" 2>/dev/null); s=${s//[!A-Za-z0-9]/}; fi   # kit-lint: ok (a date)
        [ -z "$s" ] || [ "$s" = "$st" ] || s=dead
      fi
      if [ "$s" = dead ] && rm "$o" 2>/dev/null; then
        case "$o" in */pid) rm -f "$l/at";; esac; rmdir "$l" 2>/dev/null; continue
      fi
    elif [ "$at" = at ]; then e=$((e + 1))
      if [ "$e" -ge 3 ]; then m=$(stat -c %Y "$l" 2>/dev/null || stat -f %m "$l" 2>/dev/null)
        case "$m" in ''|*[!0-9]*) ;; *) [ $(($(date +%s) - m)) -le "$b" ] || ! rmdir "$l" 2>/dev/null || { e=0; continue; };; esac
      fi
    fi
    i=$((i + 1))
    if [ "$i" -ge "$looks" ]; then
      # Given up: a name left in the lock would be waited for by every other taker until this process exits.
      [ -z "$in" ] || { rm "$l/$me" 2>/dev/null && rmdir "$l" 2>/dev/null; uak_lock_forget_ "$l/$me"; }
      return 1
    fi
    sleep 0.1 2>/dev/null || sleep 1
  done
}
# uak_lock_mine_ DIR: UAK_LOCK_NAME, the path of this process's name in DIR, or empty.
uak_lock_mine_() {
  local x= rest="${UAK_LOCK_MINE:-}" nl='
'
  UAK_LOCK_NAME=
  while [ -n "$rest" ]; do
    x=${rest%%"$nl"*}; rest=${rest#*"$nl"}
    [ "${x%/o.*}" != "$1" ] || { UAK_LOCK_NAME=$x; return 0; }
  done
  return 1
}
# uak_lock_forget_ PATH: PATH is no longer one of this process's names.
uak_lock_forget_() {
  local x= rest="${UAK_LOCK_MINE:-}" out= nl='
'
  while [ -n "$rest" ]; do
    x=${rest%%"$nl"*}; rest=${rest#*"$nl"}
    [ "$x" = "$1" ] || out=$out$x$nl
  done
  UAK_LOCK_MINE=$out
}
uak_lock_held() { uak_lock_mine_ "${1:-}" && [ -f "$UAK_LOCK_NAME" ]; }
uak_lock_drop() {
  uak_lock_mine_ "${1:-}" || return 1
  uak_lock_forget_ "$UAK_LOCK_NAME"
  # Only the process whose rm took its own name away removes the lock, and only if it is empty: a name that was
  # cleared (judged dead) never removes the lock the next taker made.
  rm "$UAK_LOCK_NAME" 2>/dev/null || return 1
  rmdir "${UAK_LOCK_NAME%/o.*}" 2>/dev/null
  return 0
}
uak_lock_exit() {
  local x= rest="${UAK_LOCK_MINE:-}" nl='
'
  UAK_LOCK_MINE=
  while [ -n "$rest" ]; do
    x=${rest%%"$nl"*}; rest=${rest#*"$nl"}
    rm "$x" 2>/dev/null && rmdir "${x%/o.*}" 2>/dev/null
  done
  return 0
}
# uak_dir_new DIR: makes DIR, a folder that is new and this process's alone (UAK-292), or fails (1) and leaves whatever
# is there. mkdir is not enough (the header: uutils' exits 0 when the folder is there by the time it ends, so two
# processes can both "make" it). The step that decides is the name file DIR/.uak-new, created under bash's noclobber
# (`set -C`: bash's redir.c, noclobber_open, opens a file that is not there with O_EXCL, so the open fails when another
# process created it first; the same code in bash 3.2 and Git Bash). Of the processes that "made" DIR exactly one
# creates it; then DIR must hold nothing else: a folder another process made and filled before is never written in,
# and keeps no name of this process. The file stays in a folder made here (its owner removes the folder whole).
# Builtins besides the one mkdir (an rm only when it refuses a filled folder); the caller's noclobber is left as it was.
uak_dir_new() {
  local d="${1:-}" c= e= f=
  [ -n "$d" ] && mkdir "$d" 2>/dev/null || return 1
  case $- in *C*) c=1;; esac
  set -C
  { : > "$d/.uak-new"; } 2>/dev/null; e=$?
  [ -n "$c" ] || set +C
  [ "$e" -eq 0 ] || return 1
  for f in "$d"/* "$d"/.[!.]* "$d"/..?*; do
    [ "$f" != "$d/.uak-new" ] || continue
    if [ -e "$f" ] || [ -L "$f" ]; then rm -f "$d/.uak-new" 2>/dev/null; return 1; fi
  done
  return 0
}
