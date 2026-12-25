# lint: budgets, the claims invariants, and the backlog checks that would make a task unclaimable or its Verify red.
# Sourced by .uak/bin/uak (docs/ARCHITECTURE.md: where to change what). Bash 3.2+, POSIX tools.

# DESIGN.md filled from its template, and every UI task names its recipe and hero. Why (Hacktoberfest): the lock had a
# 15 px body and no screen table, and ten screens copied the one locked screen.
lint_design() {
  local d= ui= id= tp= rc=
  for d in "$ROOT/web/DESIGN.md" "$ROOT/DESIGN.md"; do
    [ -f "$d" ] || continue
    if grep -q '`<[^`]*>`' "$d"; then
      say "LINT: ${d#"$ROOT"/} still has template fields: $(grep -n '`<[^`]*>`' "$d" | head -n 3 | cut -d: -f1 | tr '\n' ' ')(line numbers). The design lock fills every one." >&2
      LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
    grep -q '^## Screens' "$d" || say "LINT WARNING: ${d#"$ROOT"/} has no '## Screens' table (screen → recipe → hero): .uak/templates/DESIGN.template.md" >&2
  done
  [ -s "$BACKLOG" ] || return 0
  if [ -f "$TXROOT/coord-source" ]; then ui=$(coord_source_field UI-Paths -)
  else ui=$(uak_cfg "$ROOT/.uak/PROJECT.md" UI-Paths); fi
  [ -n "$ui" ] && [ "$ui" != - ] || return 0
  normalize_paths "$ui" > "$TXROOT/lint-ui" 2>/dev/null || return 0
  # One pass (UAK-319; task_field and an awk for the recipe ran once per task), read as task_field reads: three lines per task
  # in the order of the headings: the ID, its Paths, 1 when its section (any section of that ID) says "Recipe:", else 0.
  awk '
    /^## / { cur = $2; seen = 1 }
    /^## [A-Z][A-Z0-9]*-[0-9]/ { order[++n] = $2 }
    seen {
      s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s); sub(/^[[:space:]]*/, "", s)
      if (!(cur in done) && index(s, "Paths:") == 1) { sub(/^[^:]*:[[:space:]]*/, "", s); v[cur] = s; done[cur] = 1 }
      if ($0 ~ /Recipe:/) rec[cur] = 1
    }
    END { for (i = 1; i <= n; i++) print order[i] "\n" v[order[i]] "\n" ((order[i] in rec) ? 1 : 0) }
  ' "$BACKLOG" > "$TXROOT/lint-design"
  while IFS= read -r id <&3 && IFS= read -r tp <&3 && IFS= read -r rc <&3; do
    case "$tp" in *DESIGN.md*|*design-lock*) continue;; esac
    normalize_paths "$tp" > "$TXROOT/lint-tp" 2>/dev/null || continue
    overlaps "$TXROOT/lint-tp" "$TXROOT/lint-ui" || continue
    [ "$rc" = 1 ] ||
      say "LINT WARNING: $id writes UI but names no recipe: add to its Acceptance \"Recipe: <map + panel | dashboard | detail | flow | list> · Hero: <element>\" (web/DESIGN.md, ## Screens)." >&2
  done 3< "$TXROOT/lint-design"
}
# A Verify bash cannot parse is red at the gate whatever the code does; prints bash's error. Why (HackADA): an
# unbalanced quote in a published Verify sent an approved PR to the human queue as "unexpected end of file".
verify_parse_error() {
  local v= err=
  v=$(printf '%s\n' "$1" | sed 's/^`//;s/`$//')
  err=$(bash -n -c "$v" 2>&1) && return 1
  # No `| head -n 1`: under pipefail the printf of a two-line error took SIGPIPE when head exited first, the function
  # returned non-zero, and the broken Verify counted as fine. Why (UAK-079, v6.3 smoke runs): a flake under load.
  err=${err%%$'\n'*}
  printf '%s\n' "${err#bash: -c: }"
  return 0
}
# `! rg …` passes on a machine without rg (command not found is a failure, and ! turns it into success). Why
# (HackADA): a negated rg in Verify passed for any code where rg was missing; Git Bash on Windows ships none.
verify_negates_rg() { printf '%s\n' "$1" | grep -Eq '(^|[;&|(`'"'"'"[:space:]])![[:space:]]+rg([[:space:]]|$)'; }
lint_verify_syntax() {
  [ -s "$BACKLOG" ] || return 0
  local id= v= e=
  # One pass over the backlog (UAK-268): task_field once per task read it whole each time, and on Git Bash a process costs
  # about six times what it costs on Linux. Same reading as task_field (first "Verify:" of a section; a repeated ID is
  # listed, and read, as many times as it appears). Two lines per task: the ID, its Verify; a task without one is skipped.
  awk '
    /^## / { cur = $2; seen = 1 }
    /^## [A-Z][A-Z0-9]*-[0-9]/ { order[++n] = $2 }
    seen {
      s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s); sub(/^[[:space:]]*/, "", s)
      if (!(cur in done) && index(s, "Verify:") == 1) { sub(/^[^:]*:[[:space:]]*/, "", s); v[cur] = s; done[cur] = 1 }
    }
    END { for (i = 1; i <= n; i++) if (v[order[i]] != "") print order[i] "\n" v[order[i]] }
  ' "$BACKLOG" > "$TXROOT/lint-verify"
  while IFS= read -r id <&3 && IFS= read -r v <&3; do
    if e=$(verify_parse_error "$v"); then
      say "LINT: $id's Verify does not parse ($e): check its quotes; the merge gate runs it with bash -c (uak plan FILE --amend)." >&2
      LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
    ! verify_negates_rg "$v" ||
      say "LINT WARNING: $id's Verify negates rg: where rg is missing (Git Bash on Windows), \`! rg …\` passes for any code. Use \`! grep -rniE …\`." >&2
  done 3< "$TXROOT/lint-verify"
}
# A feature or bug task lists its behaviors as test names: the shortest spec an agent can be given, and done checks
# each exists. Why (v5.10, test-first): "validate stock and do not charge if it fails" is ambiguous; a test name that
# says what goes in, what comes out and what must not happen is not.
lint_tests_named() {
  local bl=${1:-$BACKLOG} plan=${1:+yes} id= t= tf= tests= holds= policy= add=
  [ -s "$bl" ] || return 0
  policy=$(uak_cfg "$ROOT/.uak/PROJECT.md" Test-First)
  add=$(uak_cfg "$ROOT/.uak/PROJECT.md" Additive-Paths)
  # One pass (UAK-268), read as task_field reads: five lines per task: ID, Type (backticks out), Test-First, Tests, and
  # whether a Paths entry or Additive-Paths could hold a test file (UAK-448: 1 or 0). An entry can when it is a test
  # file of the kit's patterns (TF_PROTECT of lib/tests.sh, a * read as one letter) or a folder (a trailing / or a last
  # name with no dot: it may hold one, so it is never said to be unable). A region (#NAME) is cut off: the file is the entry.
  TF_PROTECT_IN=${TF_PROTECT:-} LTN_ADD=$add awk '
    function entry_holds(e,   last) {
      gsub(/[`\r]/, "", e); sub(/#.*$/, "", e); gsub(/^[ \t]+|[ \t]+$/, "", e); sub(/^\.\//, "", e)
      if (e == "" || e == "-") return 0
      if (e ~ /\/$/) return 1
      last = e; sub(/^.*\//, "", last); sub(/^\.+/, "", last)
      if (index(last, ".") == 0) return 1
      gsub(/\*/, "x", e)
      return (e ~ ENVIRON["TF_PROTECT_IN"])
    }
    function list_holds(list,   n, a, i) {
      n = split(list, a, ",")
      for (i = 1; i <= n; i++) if (entry_holds(a[i])) return 1
      return 0
    }
    /^## / { cur = $2; seen = 1 }
    /^## [A-Z][A-Z0-9]*-[0-9]/ { order[++n] = $2 }
    seen {
      s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s); sub(/^[[:space:]]*/, "", s)
      k = ""
      if (index(s, "Type:") == 1) k = "T"; else if (index(s, "Test-First:") == 1) k = "F"; else if (index(s, "Tests:") == 1) k = "S"; else if (index(s, "Paths:") == 1) k = "P"
      if (k != "" && !((cur, k) in done)) { sub(/^[^:]*:[[:space:]]*/, "", s); val[cur, k] = s; done[cur, k] = 1 }
    }
    END {
      addh = list_holds(ENVIRON["LTN_ADD"])
      for (i = 1; i <= n; i++) {
        id = order[i]; t = val[id, "T"]; gsub(/`/, "", t)
        print id "\n" t "\n" val[id, "F"] "\n" val[id, "S"] "\n" ((addh || list_holds(val[id, "P"])) ? 1 : 0)
      }
    }
  ' "$bl" > "$TXROOT/lint-tests"
  while IFS= read -r id <&3 && IFS= read -r t <&3 && IFS= read -r tf <&3 && IFS= read -r tests <&3 && IFS= read -r holds <&3; do
    case "$tf" in no*|No*|off*) continue;; esac
    # A CRLF section keeps its \r in the printed fields, as before (the old warning below reads them as they are).
    case "${tests%$'\r'}" in ''|-|none|None) ;; *)
      [ "$holds" = 1 ] ||
        say "LINT WARNING: $id names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths" >&2;;
    esac
    [ -z "$plan" ] && [ "$policy" = yes ] || continue
    case "$t" in feature*|bug*) ;; *) continue;; esac
    [ -n "$tests" ] ||
      say "LINT WARNING: $id ($t) lists no Tests: name its behaviors (places_order_when_stock_is_enough, does_not_charge_when_payment_fails); done checks each exists. Nothing to test first? Test-First: no (why)." >&2
  done 3< "$TXROOT/lint-tests"
}
# A task whose Next step or Acceptance names a function or a file that the code map places outside its Paths will
# need a Paths amend after the first claim. A warning, never an error; no map yet is silent; 5 warnings per task at
# most. $1 = the backlog to read (uak plan passes the plan file). A function name counts when it looks like code
# (an underscore or an inner capital): "claim" and "handler" in plain prose are not mentions. Why (v6.1.0 session): 4
# of 16 tasks needed a Paths amend because the function they changed lived in another file.
lint_paths_hint() {
  local bl=${1:-$BACKLOG} mapdir=
  [ -s "$bl" ] || return 0
  # UAK-461: a skeleton that held web/package-lock.json passed lint and plan --check but could not be
  # claimed. This check needs no code map. Include rows the plan itself would publish (plan_mutate).
  local id= paths= entry= token= shown= patterns=
  # check_owners covers npm-shrinkwrap.json and lockfiles and accepts the kit's own scripts without
  # a row. test_lint_shared_owners compares this list with the claim's patterns.
  local shared='/package-lock.json/ /npm-shrinkwrap.json/ /pnpm-lock.yaml/ .lock/ .lockb/ /go.sum/ /gradle.lockfile/ /lockfiles/ /migrations/ /db/migration/ /contracts/ /types/ /shared-types/ /.github/workflows/ /.gitlab-ci.yml/ /azure-pipelines.yml/'
  patterns=$({
    owner_rows
    if [ "$#" -gt 0 ]; then
      grep -E '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$bl" > "$TXROOT/lint-plan-owners" || :
      OWNERS="$TXROOT/lint-plan-owners" owner_rows
    fi
  } | cut -d'|' -f1)
  normalize_paths "$patterns" > "$TXROOT/lint-owned" 2>/dev/null || :
  # Skip ordinary tasks in one pass (UAK-268). Use the claim's own normalization and overlap test for
  # candidates, including brace lists, globs, directory owners and regions. A wrong owner is reported separately.
  LINT_SHARED=$shared awk '
    BEGIN { n = split(ENVIRON["LINT_SHARED"], part, " "); for (i = 1; i <= n; i++) gsub(/^\/|\/$/, "", part[i]) }
    /^## / { id = ($2 ~ /^[A-Z][A-Z0-9]*-[0-9]/ ? $2 : ""); next }
    id != "" {
      s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s); sub(/^[[:space:]]*/, "", s)
      if (s !~ /^Paths:/) next
      sub(/^Paths:[[:space:]]*/, "", s); p = tolower(s); gsub(/`/, "", p)
      for (i = 1; i <= n; i++) if (index(p, part[i]) || p ~ /[{}\\]|\/\/|\/\.\//) { print id "\n" s; break }
      id = ""
    }
  ' "$bl" > "$TXROOT/lint-shared"
  while IFS= read -r id <&3 && IFS= read -r paths <&3; do
    normalize_paths "$paths" > "$TXROOT/lint-paths" 2>/dev/null || :
    while IFS= read -r entry; do
      for token in $shared; do
        case "/$entry/" in *"$token"*) ;; *) continue;; esac
        if [ -s "$TXROOT/lint-owned" ]; then
          printf '%s\n' "$entry" > "$TXROOT/lint-one"
          overlaps "$TXROOT/lint-one" "$TXROOT/lint-owned" && break
        fi
        shown=${entry/$'\t'/#}
        say "LINT WARNING: $id holds $shown, a shared resource (lock file, workflow, migration) with no OWNERS row: the claim will refuse it; add the row ($shown | $id) to .uak/OWNERS.md" >&2
        break
      done
    done < "$TXROOT/lint-paths"
  done 3< "$TXROOT/lint-shared"
  mapdir=$(git -C "$ROOT" rev-parse --absolute-git-dir 2>/dev/null)/uak-map
  [ -s "$mapdir/symbols.tsv" ] && [ -s "$mapdir/files.tsv" ] || return 0
  awk -v syms="$mapdir/symbols.tsv" -v files="$mapdir/files.tsv" '
    function flush(   n, a, i, t, k, w, f, cnt, seen) {
      if (id == "") return
      n = split(text, a, /[^A-Za-z0-9_.\/-]+/); cnt = 0
      for (i = 1; i <= n && cnt < 5; i++) {
        t = a[i]; sub(/^[.-]+/, "", t); sub(/[.-]+$/, "", t)
        if (t == "" || (id SUBSEP t) in seen) continue
        seen[id, t] = 1
        if (t in isfile) {
          if (!inside(t)) { printf "LINT HINT: %s mentions %s, outside its Paths\n", id, t; cnt++ }
        } else if ((t ~ /_/ || t ~ /[a-z][A-Z]/) && (t in def)) {
          split(def[t], w, "\n"); k = 0
          for (f in w) if (w[f] != "" && inside(w[f])) k = 1
          if (!k) { printf "LINT HINT: %s mentions %s (%s), outside its Paths\n", id, t, w[2]; cnt++ }
        }
      }
    }
    function inside(f,   i, p, re) {
      for (i = 1; i <= np; i++) {
        p = P[i]
        if (p == f) return 1
        if (((p ~ /\/$/) ? index(f, p) : index(f, p "/")) == 1) return 1
        if (p ~ /\*/) { re = p; gsub(/\./, "\\.", re); gsub(/\*\*/, "@@", re); gsub(/\*/, "[^/]*", re); gsub(/@@/, ".*", re); if (f ~ ("^" re "$")) return 1 }
      }
      return 0
    }
    BEGIN {
      FS = "\t"
      while ((getline l < syms) > 0) { split(l, c, "\t"); if (c[1] == "") continue; if (!(c[1] in def)) def[c[1]] = "\n"; if (index(def[c[1]], "\n" c[3] "\n") == 0) def[c[1]] = def[c[1]] c[3] "\n" }
      while ((getline l < files) > 0) { split(l, c, "\t"); isfile[c[1]] = 1 }
      FS = " "
    }
    /\r$/ { sub(/\r$/, "") }
    /^## [A-Z][A-Z0-9]*-[0-9]/ { flush(); id = $2; text = ""; np = 0; mode = ""; next }
    id != "" {
      s = $0; gsub(/\*\*/, "", s); gsub(/`/, "", s)
      if (s ~ /^-[ \t]*[A-Za-z][A-Za-z ]*:/) {
        mode = ""
        if (s ~ /^-[ \t]*Paths:/) {
          sub(/^-[ \t]*Paths:[ \t]*/, "", s); n = split(s, q, ",")
          for (i = 1; i <= n; i++) { x = q[i]; gsub(/^[ \t]+|[ \t]+$/, "", x); sub(/^\.\//, "", x); if (x != "") P[++np] = x }
        } else if (s ~ /^-[ \t]*Reads:/) {
          # What a task reads (UAK-207) is declared: naming it is not a hint. The file of a PATH#NAME.
          sub(/^-[ \t]*Reads:[ \t]*/, "", s); n = split(s, q, ",")
          for (i = 1; i <= n; i++) { x = q[i]; gsub(/^[ \t]+|[ \t]+$/, "", x); sub(/#.*$/, "", x); sub(/^\.\//, "", x); if (x != "") P[++np] = x }
        } else if (s ~ /^-[ \t]*Next step:/ || s ~ /^-[ \t]*Acceptance:/) { mode = "t"; sub(/^-[ \t]*[A-Za-z ]+:[ \t]*/, "", s); text = text " " s }
      } else if (mode == "t" && s ~ /^[ \t]/) text = text " " s
      else if (s !~ /^[ \t]*$/) mode = ""
    }
    END { flush() }
  ' "$bl" 2>/dev/null | while IFS= read -r line; do say "$line" >&2; done
}
# `Reads:` (UAK-207) is a field of a task, not a criterion: files, directories or PATH#NAME inside the repository, never a
# new: region (a read names what exists). Only a Reads that `plan` would refuse is an error; no Reads, nothing to check.
lint_reads() {
  [ -s "$BACKLOG" ] || return 0
  local id= rd=
  # One pass (UAK-268), read as task_field reads: two lines per task that has a Reads: the ID, its Reads.
  awk '
    /^## / { cur = $2; seen = 1 }
    /^## [A-Z][A-Z0-9]*-[0-9]/ { order[++n] = $2 }
    seen {
      s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s); sub(/^[[:space:]]*/, "", s)
      if (!(cur in done) && index(s, "Reads:") == 1) { sub(/^[^:]*:[[:space:]]*/, "", s); v[cur] = s; done[cur] = 1 }
    }
    END { for (i = 1; i <= n; i++) if (v[order[i]] != "") print order[i] "\n" v[order[i]] }
  ' "$BACKLOG" > "$TXROOT/lint-reads-all"
  while IFS= read -r id <&3 && IFS= read -r rd <&3; do
    if ! normalize_paths "$rd" > "$TXROOT/lint-reads" 2>/dev/null; then
      say "LINT: $id's Reads does not parse: a read is a file, a directory or PATH#NAME inside the repository." >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
    elif grep -q "$(printf '\t')new:" "$TXROOT/lint-reads"; then
      say "LINT: $id's Reads names a new: region: a task reads what exists; what it creates goes in its Paths." >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
  done 3< "$TXROOT/lint-reads-all"
}
lint_verify_scaffold() {
  [ -s "$BACKLOG" ] || return 0
  local id= v= dir= need= f= t= dep= creators= rest=
  # One pass (UAK-268; the task-by-task loop started a process per PAIR of tasks: 25 minutes on Git Bash with 134 tasks),
  # read as task_field reads. $TXROOT/lint-scaffold: three lines per task that has a Verify: the ID, its Verify (backticks
  # out), its Depends on (commas and parentheses to spaces). $TXROOT/lint-creators: "path<TAB>ID", the first two tasks, in
  # backlog order, whose Paths list a project file (what a Verify can need): the first one that is not the task asking.
  : > "$TXROOT/lint-creators"
  awk -v cf="$TXROOT/lint-creators" '
    /^## / { cur = $2; seen = 1 }
    /^## [A-Z][A-Z0-9]*-[0-9]/ { order[++n] = $2 }
    seen {
      s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s); sub(/^[[:space:]]*/, "", s)
      k = ""
      if (index(s, "Verify:") == 1) k = "V"; else if (index(s, "Depends on:") == 1) k = "D"; else if (index(s, "Paths:") == 1) k = "P"
      if (k != "" && !((cur, k) in done)) { sub(/^[^:]*:[[:space:]]*/, "", s); val[cur, k] = s; done[cur, k] = 1 }
    }
    END {
      for (i = 1; i <= n; i++) {
        id = order[i]; v = val[id, "V"]; gsub(/`/, "", v)
        if (v != "") { d = val[id, "D"]; gsub(/[,()]/, " ", d); print id "\n" v "\n" d }
        p = val[id, "P"]; gsub(/`/, "", p); m = split(p, q, ",")
        for (j = 1; j <= m; j++) {
          x = q[j]; sub(/^[[:space:]]+/, "", x); sub(/[[:space:]]+$/, "", x); sub(/^\.\//, "", x)
          if (x !~ /(^|\/)(pyproject\.toml|package\.json|go\.mod|pom\.xml|Cargo\.toml)$/ || index(x, "\t")) continue
          if (!(x in first)) { first[x] = id; print x "\t" id > cf }
          else if (!(x in second) && id != first[x]) { second[x] = id; print x "\t" id > cf }
        }
      }
    }
  ' "$BACKLOG" > "$TXROOT/lint-scaffold"
  creators=$(cat "$TXROOT/lint-creators"); creators=$'\n'"$creators"$'\n'
  while IFS= read -r id <&3 && IFS= read -r v <&3 && IFS= read -r dep <&3; do
    dir=
    case "$v" in "cd "*" && "*) dir=${v#cd }; dir=${dir%% &&*}; dir=${dir%/}/; v=${v#*&& };; esac
    case "$v" in "uv run"*|pytest*|"python -m pytest"*|"python3 -m pytest"*|"poetry run"*) need=pyproject.toml;;
      npm\ *|pnpm\ *|yarn\ *|npx\ *|bun\ *) need=package.json;; "go test"*|"go run"*|"go build"*) need=go.mod;;
      mvn*|./mvnw*) need=pom.xml;; cargo\ *) need=Cargo.toml;; *) continue;; esac
    f="$dir$need"
    git -C "$ROOT" cat-file -e "refs/remotes/$REMOTE/$BASE:$f" 2>/dev/null || [ -f "$ROOT/$f" ] && continue
    dep=" $dep "
    rest=${creators#*$'\n'"$f"$'\t'}
    [ "$rest" != "$creators" ] || continue
    t=${rest%%$'\n'*}
    if [ "$t" = "$id" ]; then
      # The task asking is the first creator: the second one answers (its line is somewhere after the first's).
      rest=$'\n'${rest#*$'\n'}
      [ "${rest#*$'\n'"$f"$'\t'}" != "$rest" ] || continue
      rest=${rest#*$'\n'"$f"$'\t'}; t=${rest%%$'\n'*}
    fi
    case "$dep" in *" $t "*) ;; *) say "LINT WARNING: $id's Verify needs $f, which $t creates; add Depends on: $t (or its Verify runs on someone's local merge of $t)." >&2;; esac
  done 3< "$TXROOT/lint-scaffold"
}
budget() {
  [ -f "$1" ] || { say "LINT: missing $1" >&2; LINT_ERRORS=$((LINT_ERRORS + 1)); return; }
  lines=$(awk 'END {print NR+0}' "$1"); words=$(awk '{n+=NF} END {print n+0}' "$1")
  say "BUDGET $(basename "$1"): $lines lines / $words words (max $2 / $3)"
  if [ "$lines" -gt "$2" ] || [ "$words" -gt "$3" ]; then LINT_ERRORS=$((LINT_ERRORS + 1)); fi
}
lint_all() {
  LINT_ERRORS=0; adopted_p=no
  # UAK-343: an adopted project's AGENTS.md and PR template are the team's; the kit's rules are in .uak/AGENTS.kit.md.
  [ ! -f "$ROOT/.uak/ADOPTED" ] || [ -L "$ROOT/.uak/ADOPTED" ] || adopted_p=yes
  if [ "$adopted_p" = yes ]; then budget "$ROOT/.uak/AGENTS.kit.md" 100 1300; else budget "$ROOT/AGENTS.md" 100 1300; fi
  state_file="$TX/STATE.md"; [ -f "$state_file" ] || state_file="$ROOT/STATE.md"
  [ ! -f "$state_file" ] || budget "$state_file" 60 700
  pr_template="$ROOT/.github/pull_request_template.md"
  kit_tpl=yes
  if [ "$adopted_p" = yes ]; then   # only a template that is a version the kit shipped (its blob hash is in known-files.txt)
    kit_tpl=no
    if [ -f "$pr_template" ] && [ ! -L "$pr_template" ] && [ -f "$ROOT/.uak/settings/known-files.txt" ]; then
      for h in $(git -c core.fsmonitor= hash-object --no-filters --stdin < "$pr_template" 2>/dev/null) \
               $(tr -d '\r' < "$pr_template" | git -c core.fsmonitor= hash-object --no-filters --stdin 2>/dev/null); do
        ! grep -qx "$h" "$ROOT/.uak/settings/known-files.txt" || kit_tpl=yes
      done
    fi
  fi
  if [ "$kit_tpl" = yes ] && { [ ! -f "$pr_template" ] || [ "$(awk 'END {print NR+0}' "$pr_template")" -ne 5 ]; }; then
    say "LINT: PR template must have 5 lines" >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
  fi
  for w in "$TX"/worklog/*.md; do
    [ -f "$w" ] || continue
    summary_lines=$(awk '/^## Live summary$/ {on=1;next} /^## History$/ {on=0} on {n++} END {print n+0}' "$w")
    if [ "$summary_lines" -gt 15 ] || [ "$(grep -c '^## Live summary$' "$w")" -ne 1 ] ||
       [ "$(grep -c '^## History$' "$w")" -ne 1 ]; then
      say "LINT: invalid live summary: $(basename "$w")" >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
    if ! awk '/^## History$/ {on=1;next} on && NF && $0 !~ /^- [0-9]+ \| (AVAILABLE|CLAIMED|BLOCKED|REVIEW|INTEGRATED|CANCELLED) \| / {bad=1} END {exit bad}' "$w"; then
      say "LINT: history must have one line per event: $(basename "$w")" >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
    rel="worklog/$(basename "$w")"
    if git -C "$TX" show "HEAD^:$rel" > "$TXROOT/previous" 2>/dev/null; then
      awk '/^## History$/ {on=1;next} on {print}' "$TXROOT/previous" > "$TXROOT/history-old"
      awk '/^## History$/ {on=1;next} on {print}' "$w" > "$TXROOT/history-new"
      n=$(awk 'END {print NR+0}' "$TXROOT/history-old")
      head -n "$n" "$TXROOT/history-new" > "$TXROOT/history-prefix"
      if ! cmp -s "$TXROOT/history-old" "$TXROOT/history-prefix"; then
        say "LINT: history modified, must be append-only: $rel" >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
      fi
    fi
  done
  for f in "$TX"/tasks/*.md; do
    [ -f "$f" ] || continue
    state=$(field "$f" State); id=$(field "$f" ID)
    case "$state" in AVAILABLE|CLAIMED|BLOCKED|REVIEW|INTEGRATED|CANCELLED) ;; *)
      say "LINT: invalid state in $id" >&2; LINT_ERRORS=$((LINT_ERRORS + 1));; esac
    reserved=no; is_reserved "$state" && reserved=yes
    if { [ "$reserved" = yes ] && [ ! -f "$TX/claims/$id.md" ]; } ||
       { [ "$reserved" = no ] && [ -f "$TX/claims/$id.md" ]; }; then
      say "LINT: state and claim inconsistent in $id" >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
    wl=$(field "$f" Worklog)
    if ! valid_worklog "$wl" || [ ! -f "$TX/$wl" ]; then
      say "LINT: missing valid worklog $id" >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
  done
  for f in "$TX"/claims/*.md; do
    [ -f "$f" ] || continue
    id=$(field "$f" ID)
    [ -f "$TX/tasks/$id.md" ] || { say "LINT: orphan claim $id" >&2; LINT_ERRORS=$((LINT_ERRORS + 1)); }
    if [ -f "$TX/tasks/$id.md" ]; then
      for key in State Owner Branch Worktree Lease-Until Worklog; do
        if [ "$(field "$f" "$key")" != "$(field "$TX/tasks/$id.md" "$key")" ]; then
          say "LINT: claim and task differ in $id/$key" >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
        fi
      done
    fi
  done
  owner_rows > "$TXROOT/owners"
  # No backlog yet (before /uak-plan): the template's owner rows name tasks the plan will create.
  [ -s "$BACKLOG" ] || : > "$TXROOT/owners"
  # One line per missing owner, with its rows. Why (Oct 2026): the template's rows name HACK-001; a plan with another
  # prefix got 12 identical "owner not in TASKS" lines and no hint of the fix.
  awk -F'|' 'NF >= 2 && $2 != "" { n[$2]++; if (n[$2] <= 3) ex[$2] = ex[$2] (ex[$2] == "" ? "" : ", ") $1 }
             END { for (o in n) print o "|" n[o] "|" ex[o] (n[o] > 3 ? ", ..." : "") }' "$TXROOT/owners" | sort > "$TXROOT/owners-by"
  while IFS='|' read -r owner count examples; do
    if ! awk -v id="$owner" '/^## / && $2==id {found=1} END {exit !found}' "$BACKLOG"; then
      say "LINT: owner not in TASKS: $owner owns $count row(s) of OWNERS.md ($examples). Point them to the task that sets those files up, or delete the rows for files this project does not have." >&2
      LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
  done < "$TXROOT/owners-by"
  while IFS='|' read -r id pat owner; do
    [ -n "$id" ] || continue
    say "LINT: $id can never be claimed: its Paths fall under '$pat', owned by $owner in OWNERS.md. Drop the path from $id (uak plan FILE --amend), give the row to $id, or make $owner depend on $id." >&2
    LINT_ERRORS=$((LINT_ERRORS + 1))
  done <<EOF_OC
$( [ ! -s "$BACKLOG" ] || owner_conflicts )
EOF_OC
  # A Verify that needs a project file (pyproject.toml, package.json…) another task creates: that task belongs in
  # Depends on. Why (Hacktoberfest): 12 backend tasks said "Depends on: None" while their `uv run pytest` needed the
  # scaffold's pyproject; agents verified on local merges of it, stacked branches and clashed with its ruff config.
  lint_verify_scaffold
  lint_verify_syntax
  lint_reads
  lint_tests_named
  lint_paths_hint
  lint_design
  # sprint without a freeze = features until the last minute (Hack-Nation: 8 PRs, incl. a product rename, in the last 6 h).
  if [ -f "$ROOT/.uak/PROJECT.md" ] && case "$(uak_cfg "$ROOT/.uak/PROJECT.md" Mode)" in sprint*) true;; *) false;; esac &&
     case "$(uak_cfg "$ROOT/.uak/PROJECT.md" Freeze-Epoch)" in [1-9]*) false;; *) true;; esac; then
    say "LINT: Mode sprint without Freeze-Epoch in .uak/PROJECT.md" >&2; LINT_ERRORS=$((LINT_ERRORS + 1))
  fi
  # Execution graph: cycles and unknown dependencies make tasks unclaimable forever.
  if [ -s "$BACKLOG" ] && [ -f "$UAK_BIN/graph" ]; then
    bash "$UAK_BIN/graph" --file "$BACKLOG" > "$TXROOT/graph" 2>&1 ||
      { grep -E '^(CYCLE|MISSING|DUPLICATE)' "$TXROOT/graph" | sed 's/^/LINT: /' >&2; LINT_ERRORS=$((LINT_ERRORS + 1)); }
  fi
  if [ "$LINT_SECRETS" = yes ]; then secrets_lint || LINT_ERRORS=$((LINT_ERRORS + 1)); fi
  [ "$LINT_ERRORS" -eq 0 ] || { say "LINT_FAILED $LINT_ERRORS"; return 1; }
  say "LINT_OK"
}
lint_run() { ATTEMPT=1; fresh_state; lint_all; }
# No remote (before the first push, a fresh clone, CI): the local files only.
lint_local() { TX="$TXROOT/local"; mkdir -p "$TX/worklog" "$TX/tasks" "$TX/claims"; lint_all; }
