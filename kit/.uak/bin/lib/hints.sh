# Spelling hints (UAK-091): what a wrong command or argument should have been. Sourced by uak; only the text of an error
# gains words, the first words, exit codes and UAK_CODE stay as they were (messages are an API). Bash 3.2.
unknown_hint() {
  case "$CMD" in
    owners) printf ' Owners are in the file .uak/OWNERS.md (uak lint checks them).'; return;;
    agents) printf ' Who holds what: bash .uak/bin/uak status (claims and identities); the team on one page: bash .uak/bin/uak dash.'; return;;
    whoami) printf ' Check UAK_AGENT in your shell or in .uak-env in the task worktree. The worktree value takes precedence by default. Humans use UAK_HUMAN. Run bash .uak/bin/uak status to see who holds each task.'; return;;
    roles) printf ' A human registers a reviewer from the main checkout with bash .uak/bin/uak register-reviewer NAME. The records are in roles/reviewers/ on the claims branch.'; return;;
    events) printf ' For one task, run bash .uak/bin/uak timeline ID (replace ID with the task ID). For the whole team, run bash .uak/bin/uak dash.'; return;;
    kit-hashes|kit_hashes) printf ' That is a script of the kit repository: python3 scripts/kit_hashes.py.'; return;;
    cli) printf ' There is no cli command: bash .uak/bin/uak help lists the commands.'; return;;
  esac
  # UAK-263: a script of .uak/bin that is not a uak command (wt, smoke, q, ...) runs on its own. Read from the disk, so a
  # script added later is found: a file of this folder whose first line is a bash shebang, except the engine (in any case: a
  # disk that ignores case answers `-f .uak/bin/UAK`), the three the harness calls and nobody types (hook, cap, statusline),
  # and a library of the registry (a file named in column 4 of a row that is not run by itself). UAK-299: the name is
  # compared with its case against the folder's own listing (a glob, no process), never by asking the disk whether it exists.
  case "$CMD" in
    ''|[Uu][Aa][Kk]|hook|cap|statusline|uak-mcp|*[!A-Za-z0-9_-]*) ;;
    *) local f= listed=
       for f in "$UAK_BIN"/*; do [ "${f##*/}" != "$CMD" ] || { listed=1; break; }; done
       if [ -n "$listed" ] && [ -f "$UAK_BIN/$CMD" ] && ! awk -F'\t' -v c="$CMD" '$1 !~ /^#/ && $4 == c && $2 != "exec" { f = 1 } END { exit !f }' "$UAK_BIN/lib/commands.tsv" 2>/dev/null; then
         local first=
         IFS= read -r first < "$UAK_BIN/$CMD" || :
         case "$first" in "#!/usr/bin/env bash"*|"#!/bin/bash"*|"#!/usr/bin/bash"*)
           printf ' %s is a script of its own, not a uak command: bash .uak/bin/%s with the words you gave after it.' "$CMD" "$CMD"; return;;
         esac
       fi;;
  esac
  awk -F'\t' -v c="$CMD" '
    function lev(a, b,   i, j, la, lb, d, x, y, z) {
      la = length(a); lb = length(b)
      for (i = 0; i <= la; i++) d[i, 0] = i
      for (j = 0; j <= lb; j++) d[0, j] = j
      for (i = 1; i <= la; i++) for (j = 1; j <= lb; j++) {
        x = d[i-1, j] + 1; y = d[i, j-1] + 1; z = d[i-1, j-1] + (substr(a, i, 1) != substr(b, j, 1))
        if (y < x) x = y; if (z < x) x = z; d[i, j] = x }
      return d[la, lb] }
    /^#/ || $1 == "" { next }
    { n = lev(c, $1); if (length($1) >= 3 && length(c) >= 3 && (index(c, $1) == 1 || index($1, c) == 1)) n = 1
      if (n < best || best == "") { best = n; name = $1 } }
    END { if (name != "" && best <= 2) printf " Did you mean: %s", name }' "$UAK_BIN/lib/commands.tsv" 2>/dev/null
}
unexpected_arg() { # a word where a flag or nothing goes: the base message, then the spelling that works
  local hint= v= shown= u= ok='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 ._:/=#,@+~-'
  # UAK-299: what the person typed is untrusted. It is shown cleaned (a character outside the list is one ?) and cut at 60,
  # with no process (bash only), and it is never put in a command the person is told to paste (but a SHA, which is hex).
  shown=${opt:0:200}; shown=${shown//[!$ok]/?}   # kit-lint: ok (cut at 200 characters on the line before)
  [ "${#opt}" -le 60 ] || shown="${shown:0:60}... (cut at 60)"
  case "$CMD:$opt" in
    review:--approve|review:--reject) v=${opt#--}; [ "$v" != reject ] || v="reject --cause CAUSE"; hint=" The verdict is a flag value: bash .uak/bin/uak review ${ID:-ID} --sha SHA --verdict $v";;
    review:*|status:*)
      case "$opt" in *[!0-9a-f]*|'') ;; *) if [ "${#opt}" -ge 7 ] && [ "${#opt}" -le 40 ]; then
        if [ "$CMD" = review ]; then hint=" A SHA needs its flag: bash .uak/bin/uak review ${ID:-ID} --sha $opt --verdict approve|reject"
        else hint=" status takes no SHA; a verdict names its SHA with a flag: bash .uak/bin/uak review ${ID:-ID} --sha $opt --verdict approve|reject"; fi; fi;; esac;;
    merge:*) hint=" merge takes only the task ID (bash .uak/bin/uak merge ${ID:-ID})."
      # a bare word that could be an identity (the case test_cli_spelling_hints pins) keeps its pointer; a flag or anything else gets none
      case "$opt" in -*|*[!A-Za-z0-9_.-]*) ;; *) [ "${#opt}" -gt 40 ] || hint="${hint%.}; a reviewer name goes to done: --reviewer $opt";; esac;;
  esac
  case "$opt" in
    -?*) # a flag the command does not have: its usage line says which it has (a bare word keeps the quoting hint)
      u=$(usage | grep -E "^$CMD( |\$)" | head -n 1); u=${u%%   *}  # the usage line ends where the registry's description starts
      die "Unexpected argument: $shown. $shown is not a flag of $CMD; usage: $u (bash .uak/bin/uak $CMD --help prints it).$hint";;
  esac
  die "Unexpected argument: $shown (quote multi-word values: --flag \"two words\").$hint"
}
# UAK-203: a generated file among the conflicts of a task the gate sent to the human anyway: the three commands that
# resolve it on the branch (merge the base, run the base's COMMAND, commit). $1: lines "PATH<TAB>COMMAND".
generated_conflict_hint() {
  local line=
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    say "HUMAN: ${line%%$'\t'*} is generated and conflicts with $BASE: git fetch origin && git merge --no-edit origin/$BASE; ${line#*$'\t'}; git add ${line%%$'\t'*} && git commit --no-edit"
  done <<EOF2
$1
EOF2
}
# UAK-210: a Markdown file whose conflict lies only in rows the task holds, in a task the gate sent to the human for
# another reason: the commands that resolve it on the branch. $1: the paths, one a line.
row_conflict_hint() {
  local p=
  while IFS= read -r p; do
    [ -n "$p" ] || continue
    say "HUMAN: $p conflicts with $BASE only in rows: git fetch origin && git merge --no-edit origin/$BASE; keep both sides' rows in $p; git add $p && git commit --no-edit"
  done <<EOF2
$1
EOF2
}
# UAK-206: what a task's own words point at that its Paths do not hold. One pass over the plan (one fetch and one
# `ls-tree` for the whole file, no git call per task) prints one line `WARN ID: ...` for each of:
#  - a kit command written `uak NAME` in the Acceptance or the Tests whose file (commands.tsv, column 4, found as the
#    tracked `.uak/bin/FILE` or `.uak/bin/lib/FILE` wherever the kit lives: `kit/.uak/...` here, `.uak/...` installed)
#    is not under the task's Paths;
#  - a tracked file of the base written in backticks in the Acceptance or the Tests (a bare name counts when one file
#    has it) that its Paths do not hold (a directory holds what is under it, `PATH#NAME` holds PATH);
#  - more than four Paths that are not tests, timings, documents (.md) or generated files.
# Never reported: words only in `Next step`, a file after "read" in its sentence or followed by "(read it...)", test and
# timing files, `Generated:` files. Advisory: the publish goes on. Why (2026-11-28): two plans left out the files their own
# criteria named and both tasks stopped before any code; 36 of 65 comparable amends added Paths; 5 to 8 Paths were
# rejected 54 % of the time against 27 % for 1 to 4.
plan_scope_hints() { # $1 the plan file
  [ -s "$1" ] || return 0
  grep -q '[`]\|Paths' "$1" 2>/dev/null || return 0
  local tracked="$TXROOT/plan-tracked" gen="$TXROOT/plan-generated"
  : > "$tracked"; : > "$gen"
  if git -C "$TX" fetch -q origin "refs/heads/$BASE:refs/uak/plan-base" 2>/dev/null; then
    git -C "$TX" ls-tree -r --name-only refs/uak/plan-base > "$tracked" 2>/dev/null || : > "$tracked"
    git -C "$TX" show refs/uak/plan-base:.uak/PROJECT.md 2>/dev/null | uak_generated_list > "$gen" 2>/dev/null || : > "$gen"
  fi
  awk -v tracked="$tracked" -v gen="$gen" -v cmds="$UAK_BIN/lib/commands.tsv" '
    function expand(p, out,   o, c, pre, body, post, n, a, i, k) {
      o = index(p, "{"); c = index(p, "}")
      if (!o || c < o) { out[++nx] = p; return }
      pre = substr(p, 1, o - 1); body = substr(p, o + 1, c - o - 1); post = substr(p, c + 1)
      n = split(body, a, ","); for (i = 1; i <= n; i++) out[++nx] = pre a[i] post
    }
    function holds(f,   i, p, re) {
      for (i = 1; i <= np + nr; i++) {
        p = (i <= np) ? P[i] : R[i - np]
        if (p == f || index(f, p "/") == 1) return 1
        if (p ~ /\*/) { re = p; gsub(/\./, "\\.", re); gsub(/\*\*/, "@@", re); gsub(/\*/, "[^/]*", re); gsub(/@@/, ".*", re); if (f ~ ("^" re "$")) return 1 }
      }
      return 0
    }
    function exempt(f) { return (f in G) || f ~ /(^|\/)tests?\// || f ~ /(^|\/)timings\// || f ~ /(^|\/)test_[^\/]*$/ || f ~ /_test\.[A-Za-z]+$/ || f ~ /\.(test|spec)\.[A-Za-z]+$/ }
    function readcase(txt, s, e,   pre, post, k) {
      pre = substr(txt, (s > 40 ? s - 40 : 1), (s > 40 ? 40 : s - 1))
      while ((k = match(pre, /[.;:!?]/))) pre = substr(pre, k + 1)
      if (pre ~ /(^|[^A-Za-z_])[Rr]ead(s|ing)?[^A-Za-z_-]/) return 1
      post = substr(txt, e + 1, 30)
      return post ~ /^[ ,)`]*\([Rr]ead[ ,)]/
    }
    # `uak X` used as a tool ("run uak X", "via uak X") is not a change to X.
    function used(txt, s,   pre, k) {
      pre = substr(txt, (s > 30 ? s - 30 : 1), (s > 30 ? 30 : s - 1))
      while ((k = match(pre, /[.;:!?]/))) pre = substr(pre, k + 1)
      return pre ~ /(^|[^A-Za-z_])([Rr]un|[Rr]uns|[Rr]unning|[Vv]ia|[Uu]sing|[Uu]ses|[Uu]se|[Aa]fter|[Bb]efore)[^A-Za-z_-]/
    }
    function say_(id, f, how, field, words) {
      if ((id SUBSEP f) in said) return
      said[id, f] = 1
      printf "WARN %s: %s is not in its Paths: the %s %s \"%s\". Add it, or write \"read\" before it when the task only reads it.\n", id, f, field, how, words
    }
    function scan(txt, field,   rest, off, s, e, w, name, f, tok, k, c, n, a, i, held, first, pc) {
      off = 0; rest = txt
      while (match(rest, /uak [a-z][a-z-]*/)) {
        s = off + RSTART; e = s + RLENGTH - 1; w = substr(rest, RSTART, RLENGTH); name = substr(w, 5)
        pc = (s > 1) ? substr(txt, s - 1, 1) : " "
        off = e; rest = substr(txt, e + 1)
        if (!(name in CF) || pc ~ /[A-Za-z0-9_.-]/ || readcase(txt, s, e) || used(txt, s)) continue
        f = CF[name]; if (!(f in CAND)) continue
        n = split(CAND[f], a, "\n"); held = 0; first = ""
        for (i = 1; i <= n; i++) { if (a[i] == "") continue; if (first == "") first = a[i]; if (holds(a[i])) held = 1 }
        if (!held && first != "") say_(id, first, "names", field, w)
      }
      off = 0; rest = txt
      while (match(rest, /`[^`]+`/)) {
        s = off + RSTART; e = s + RLENGTH - 1; tok = substr(rest, RSTART + 1, RLENGTH - 2)
        off = e; rest = substr(txt, e + 1)
        hashed = (tok ~ /#/); sub(/#.*$/, "", tok); sub(/^\.\//, "", tok)
        if (tok == "" || tok ~ /[ \t]/) continue
        if (tok in T) f = tok
        else if (tok !~ /\// && tok ~ /\./ && tok !~ /\.md$/ && !hashed && BN[tok] == 1) f = BP[tok]
        else continue
        if (exempt(f) || holds(f) || readcase(txt, s, e)) continue
        say_(id, f, "names", field, "`" substr(txt, s + 1, e - s - 1) "`")
      }
    }
    function flush(   i, n, cnt, seen, f, k, a, m, j) {
      if (id == "") return
      cnt = 0
      for (i = 1; i <= np; i++) { f = P[i]; if (f in seen || exempt(f) || f ~ /\.md$/) continue; seen[f] = 1; cnt++ }
      scan(acc, "Acceptance")
      scan(tst, "Tests")
      if (cnt > 4) printf "WARN %s: %d Paths that are not tests, timings or documents (more than four): tasks with 5 to 8 were rejected 54 %% of the time against 27 %% with 1 to 4. Split it, or say in the Acceptance why it is one task.\n", id, cnt
    }
    BEGIN {
      while ((getline l < tracked) > 0) { T[l] = 1; k = split(l, a, "/"); b = a[k]; BN[b]++; BP[b] = l
        if (l ~ /(^|\/)\.uak\/bin\/(lib\/)?[^\/]+$/) CAND[b] = CAND[b] l "\n" }
      while ((getline l < gen) > 0) { split(l, a, "\t"); G[a[1]] = 1 }
      FS = "\t"
      while ((getline l < cmds) > 0) { if (l ~ /^#/ || l == "") continue; split(l, a, "\t"); if (a[1] != "" && a[4] != "" && !(a[1] in CF)) CF[a[1]] = a[4] }
      FS = " "
    }
    /\r$/ { sub(/\r$/, "") }
    /^## [A-Z][A-Z0-9]*-[0-9]/ { flush(); id = $2; acc = ""; tst = ""; np = 0; nr = 0; mode = ""; nx = 0; next }
    id != "" {
      s = $0; gsub(/\*\*/, "", s)
      if (s ~ /^-[ \t]*[A-Za-z][A-Za-z -]*:/) {
        key = s; sub(/^-[ \t]*/, "", key); sub(/:.*$/, "", key); sub(/^-[ \t]*[A-Za-z][A-Za-z -]*:[ \t]*/, "", s)
        mode = key
        if (mode == "Paths" || mode == "Reads") {
          gsub(/`/, "", s); m = 0; depth = 0; cur = ""
          for (i = 1; i <= length(s); i++) { ch = substr(s, i, 1)
            if (ch == "{") depth++; if (ch == "}") depth--
            if (ch == "," && depth == 0) { seg[++m] = cur; cur = "" } else cur = cur ch }
          seg[++m] = cur
          for (j = 1; j <= m; j++) { x = seg[j]; gsub(/^[ \t]+|[ \t]+$/, "", x); if (x == "" || x ~ /^#/) continue
            sub(/#.*$/, "", x); sub(/^\.\//, "", x); sub(/\/$/, "", x); nx = 0; delete ex; expand(x, ex)
            # What the task reads (UAK-207) is held for these hints too, but not counted among its Paths.
            for (q = 1; q <= nx; q++) { if (mode == "Reads") R[++nr] = ex[q]; else P[++np] = ex[q] } }
        } else if (mode == "Acceptance") acc = acc " " s
        else if (mode == "Tests") tst = tst " " s
      } else if (s ~ /^[ \t]/ && s !~ /^[ \t]*$/) {
        if (mode == "Acceptance") acc = acc " " s
        else if (mode == "Tests") tst = tst " " s
      } else if (s !~ /^[ \t]*$/) mode = ""
    }
    END { flush() }
  ' "$1" 2>/dev/null | while IFS= read -r line; do say "$line"; done
}
# UAK-232: an event written with no harness or no model (coord_who found neither the variables nor the hook's files) says
# so once per task and identity, on stderr (stdout stays as it was), and refuses nothing. Remembered in a file of this
# worktree's git dir (uak-told-TASK-AGENT: not shared, no push; a fresh clone says it once more). Builtins only.
# When that file cannot be written (read-only git dir, no git dir, a path that is not usable) the line may repeat on
# every event, but no shell error is printed and the command never fails because of it.
# coord_rej (set by coord_who) names what was given and not accepted because of its characters.
who_hint() {
  local miss= f= w= v= keep=
  for w in harness model; do
    case "$w:$coord_harness:$coord_model" in harness:unknown:*|model:*:unknown) ;; *) continue;; esac
    case " ${coord_rej:-} " in
      *" $w "*) w="$w (given, not accepted: only letters, digits and . _ : / - are allowed)";;
      # UAK-275: a value read from a file (planted, or written by hand) is said with the file and shown cleaned, as an
      # identity is: every byte outside the list as ?, cut at 40. One that looks like a key is never shown.
      *" $w:file "*) v=; { IFS= read -r v < "$coord_gd/uak-$w"; } 2> /dev/null || :
        v=${v%$'\r'}; v=$(printf '%s' "$v" | LC_ALL=C tr -c 'A-Za-z0-9 ._:/-' '?')  # CRLF: a file written on Windows
        [ "${#v}" -le 40 ] && v="\"$v\"" || v="\"${v:0:40}...\" (cut at 40)"
        w="$w (read from $coord_gd/uak-$w, not accepted: $v; only letters, digits and . _ : / - are allowed, any other character is shown as ?; delete that file)";;
      *" $w:secret "*) w="$w (read from $coord_gd/uak-$w, not accepted: it looks like a secret, so it is not shown; delete that file)";;
    esac
    miss=${miss:+$miss and }$w
  done
  case "$ID$AGENT" in *[!A-Za-z0-9_.-]*) ;; *) [ -z "${coord_gd:-}" ] || f=$coord_gd/uak-told-$ID-$AGENT;; esac
  if [ -n "$f" ]; then
    [ ! -e "$f" ] || return 0
    { : > "$f"; } 2>/dev/null || :
  fi
  # UAK-275: a task worktree (coord_keep, set by coord_who) keeps what a command gives; the main checkout keeps nothing.
  [ -z "${coord_keep:-}" ] || keep=" A task worktree made by wt new keeps an accepted value from the first command that gives it, for every later command there; a command never replaces a value already kept."
  printf 'uak: %s of %s not recorded: events say unknown. Give them on the command, which always works: UAK_HARNESS=NAME UAK_MODEL=NAME bash .uak/bin/uak ... The harness session hook saves them only when the harness itself starts the session (it reads the model from what the harness sends it), so an agent started by another agent must be given them by the one that starts it.%s Nothing was refused.\n' "$miss" "$AGENT" "$keep" >&2
}
