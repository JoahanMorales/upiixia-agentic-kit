# plan: publish tasks on claims without a PR, or amend published ones before their review.
# Sourced by .uak/bin/uak (docs/ARCHITECTURE.md: where to change what). Bash 3.2+, POSIX tools.

# The pilot (UAK-340): `Pilot-Paths:` in PROJECT.md lists where a plan's tasks may write, in the syntax of Paths (folders end
# in `/`). Its value is read here, as written, from the line the key reader picks in the base tip's PROJECT.md (coord-source,
# so who may widen it is who may change any key): only spaces, tabs and carriage returns at its two ends are dropped, and a
# closing `**` of a bold key (`**Pilot-Paths:** server/`). Every sentence quotes that value, never another reading of it.
# One decision, made once per transaction (PILOT_FOR) and shared by plan check, publish, amend, claim and extend, sets
# PILOT_STATE: `all` (no key, or exactly `-`: nothing is limited, and no process runs to say so), `list` (every entry a clean
# folder or file that exists in the base: nothing can be inside a folder that is not there) or `bad` (with the one reason
# in PILOT_WHY, said the same way by every caller, which then never says "outside"). Names compare as Paths compare them
# (folded); a link inside the pilot that points outside is not followed.
# $1 ID, $2 the Paths as the kit reads them, $3 a file whose `## $1` section holds them as written (none: $2 is as written).
# Returns 0, or 1 with one sentence per problem in PILOT_OUT; an entry is shown as written, plus what it is read as when that
# differs. A Paths entry with a tab inside its name is refused with or without a pilot (the kit reads a tab as the end of a
# file name and the start of a region).
plan_pilot_check() {
  local line= pre= v= e= w= rest= why= p= n= r= d= rd= x= shown= path= q= cut= inside= bad= nl=$'\n' tab=$'\t' sp=$' \t\r' soh=$'\001'
  PILOT_OUT= PILOT_OUTSIDE=
  if [ "${PILOT_FOR-@}" != "${TX:-}|${TXROOT:-}" ]; then
    PILOT_FOR="${TX:-}|${TXROOT:-}"; PILOT_STATE=all; PILOT_RAW=; PILOT_WHY=
    if [ -f "${TXROOT:-/nonexistent}/coord-source" ]; then
      while IFS= read -r line || [ -n "$line" ]; do
        # kit-lint: ok (UAK-340: the key reader's line, kept whole: uak_cfg drops the stars and backticks the pilot judges)
        pre=${line%%[!-* ]*}; line=${line#"$pre"}
        case "$line" in Pilot-Paths:*) ;; *) continue;; esac
        v=${line#Pilot-Paths:}
        case "$pre" in *'**'*) v=${v#'**'};; esac
        v=${v#"${v%%[!$sp]*}"}; v=${v%"${v##*[!$sp]}"}
        case "$v" in -|\`-\`) ;; *) PILOT_STATE=list; PILOT_RAW=$v;; esac
        break
      done < "$TXROOT/coord-source"
    fi
    if [ "$PILOT_STATE" = list ]; then
      : > "$TXROOT/pilot-paths"; v=$PILOT_RAW
      case "$v" in
        '') why="it is empty: write the folders, or - for the whole repository";;
        \"*\"|\'*\') why="it is wrapped in quotes: write it bare";;
        \<*\>) why="it is wrapped in angle brackets: write it bare";;
        \(*\)) why="it is wrapped in parentheses: write it bare";;
        *[{}]*) why="it holds a brace: a pilot entry is one folder or file, not a set of them";;
        \`*\`) e=${v#\`}; e=${e%\`}; case "$e" in *\`*) ;; *) v=$e;; esac;;
      esac
      rest=$v
      while [ -z "$why" ]; do
        e=${rest%%,*}; e=${e#"${e%%[!$sp]*}"}; e=${e%"${e##*[!$sp]}"}
        w=$e; case "$w" in \`*\`) w=${w#\`}; w=${w%\`};; esac
        case "$e" in
          '') why="it has an empty entry (a comma with nothing on one side)";;
          -|\`-\`) why="\"-\" (the whole repository) stands among other entries: write - alone, or only the folders";;
          \"*\"|\'*\') why="the entry $e is wrapped in quotes: write it bare";;
          \<*\>) why="the entry $e is wrapped in angle brackets: write it bare";;
          \(*\)) why="the entry $e is wrapped in parentheses: write it bare";;
        esac
        [ -n "$why" ] && break
        case "$w" in
          *[[:space:]]*) why="\"$e\" holds a blank: entries are separated by commas, and a folder or file name with a space or a tab cannot be a pilot entry";;
          *[[:cntrl:]]*) why="\"$e\" holds a control character";;
          *\`*) why="\"$e\" holds a backtick inside it: write the name bare";;
          *'#'*) why="\"$e\" holds a #: a pilot entry is a whole folder or file, never a region or a comment";;
          *[*?[]*) why="\"$e\" is a pattern (* ? [): a pilot entry is one folder or file, and - alone is the whole repository";;
          *[\"\'\<\>\(\)]*) why="\"$e\" holds a quote, an angle bracket or a parenthesis: write the name bare";;
          *\\*) why="\"$e\" holds a backslash: write / between folders";;
        esac
        [ -n "$why" ] && break
        normalize_paths "$w" > "$TXROOT/pilot-one" 2>/dev/null || : > "$TXROOT/pilot-one"
        n=0; p=; while IFS= read -r line; do n=$((n + 1)); p=$line; done < "$TXROOT/pilot-one"
        if [ "$n" = 0 ]; then why="\"$e\" is read by Paths as no path of the repository (an absolute path, a drive or ..): write it from the repository's top folder"
        elif [ "$p" = . ]; then why="\"$e\" is read as the whole repository: write - alone for that"
        else printf '%s\n' "$p" >> "$TXROOT/pilot-paths"; fi # one line at most: braces and # are refused above
        [ -n "$why" ] && break
        case "$rest" in *,*) rest=${rest#*,};; *) break;; esac
      done
      # Each entry exists in the base: the tree folded as Paths fold (names beyond ASCII through normalize_paths itself).
      if [ -z "$why" ]; then
        if git -C "$TX" ls-tree -r -t --name-only -z refs/uak/config > "$TXROOT/pilot-tree-z" 2>/dev/null; then
          tr '\000' '\n' < "$TXROOT/pilot-tree-z" | LC_ALL=C tr '[:upper:]' '[:lower:]' > "$TXROOT/pilot-tree"
          if LC_ALL=C grep -q "$(printf '[\200-\377]')" "$TXROOT/pilot-paths"; then
            tr '\000' '\n' < "$TXROOT/pilot-tree-z" | LC_ALL=C grep "$(printf '[\200-\377]')" | LC_ALL=C grep -v '[],{}#*?[\\`]' |
              LC_ALL=C grep -v "$(printf '[\001-\037]')" | paste -sd, - > "$TXROOT/pilot-wide"
            normalize_paths "$(cat "$TXROOT/pilot-wide")" >> "$TXROOT/pilot-tree" 2>/dev/null || :
          fi
          rest=$v
          while IFS= read -r p; do
            e=${rest%%,*}; e=${e#"${e%%[!$sp]*}"}; e=${e%"${e##*[!$sp]}"}; rest=${rest#*,}
            grep -qxF -- "$p" "$TXROOT/pilot-tree" ||
              { why="it names \"$e\", which does not exist in the base (${BASE:-main}): nothing can be inside a folder or file that is not there"; break; }
          done < "$TXROOT/pilot-paths"
        else
          why="the base (${BASE:-main}) could not be read to see that its entries exist there"
        fi
      fi
      [ -z "$why" ] || { PILOT_STATE=bad; PILOT_WHY=$why; }
    fi
  fi
  case "$PILOT_STATE" in
    bad) PILOT_OUT="$1 cannot be checked against Pilot-Paths in .uak/PROJECT.md (\"$PILOT_RAW\"): $PILOT_WHY. A human fixes it there, or sets it to - for the whole repository."
         return 1;;
    all) case "$2" in *"$tab"*) ;; *) return 0;; esac;;
  esac
  # The Paths as written: the line task_field reads, with the `**` it drops kept; used only when, read the same way, it
  # gives what the kit read (else the reading is shown).
  r=$2
  if [ -n "${3:-}" ] && [ -f "$3" ]; then
    r=$(awk -v id="$1" '/^## / { on = ($2 == id) }
      on { s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s); sub(/^[[:space:]]*/, "", s)
        if (index(s, "Paths:") == 1) { i = index($0, "Paths:"); if (!i) exit
          v = substr($0, i + 6); if (index(substr($0, 1, i - 1), "**") && substr(v, 1, 2) == "**") v = substr(v, 3)
          print v; exit } }' "$3")
    x=$r; while case "$x" in *'**'*) true;; *) false;; esac; do x=${x%%'**'*}${x#*'**'}; done
    x=${x#"${x%%[!$sp]*}"}; d=${2#"${2%%[!$sp]*}"}
    [ "$x" = "$d" ] || r=$2
  fi
  # Entry by entry, raw and read side by side (commas inside braces join, as Paths read them; the two have the same commas
  # and braces, since the raw one gives the read one when its `**` are dropped).
  UAK_PP_R=$r UAK_PP_D=$2 awk 'function cut(s, out,   i, c, d, n, t) { d = 0; n = 0; t = ""
        for (i = 1; i <= length(s); i++) { c = substr(s, i, 1)
          if (c == "{") d++; else if (c == "}" && d > 0) d--
          if (c == "," && d == 0) { out[++n] = t; t = "" } else t = t c }
        out[++n] = t; return n }
    BEGIN { a = cut(ENVIRON["UAK_PP_R"], R); b = cut(ENVIRON["UAK_PP_D"], D)
      for (i = 1; i <= b; i++) printf "%s\001%s\n", R[i], D[i] }' > "$TXROOT/pilot-entries"
  while IFS= read -r line; do
    r=${line%%"$soh"*}; d=${line#*"$soh"}
    r=${r#"${r%%[!$sp]*}"}; r=${r%"${r##*[!$sp]}"}; rd=${d#"${d%%[!$sp]*}"}; rd=${rd%"${rd##*[!$sp]}"}
    case "$rd" in ''|'#'*) continue;; esac
    # A tab inside a name (a trailing `(note)` is no part of it, as Paths read it): refused, never read as a region.
    cut=${rd%%#*}; case "$cut" in *[[:space:]]\(*\)) cut=${cut%\(*};; esac; cut=${cut%"${cut##*[!$sp]}"}
    case "$cut" in
      *"$tab"*) PILOT_OUT="$PILOT_OUT$1 writes \"$r\", which holds a tab inside a name: write the entries separated by commas (the kit reads a tab as the end of a file name).$nl"
                bad=1; continue;;
    esac
    [ "$PILOT_STATE" = list ] || continue
    x=${r//\`/}; case "$x" in *[[:space:]]\(*\)) x=${x%\(*};; esac; x=${x%"${x##*[!$sp]}"}; x=${x%/}
    normalize_paths "$rd" > "$TXROOT/pilot-req" 2>/dev/null || : > "$TXROOT/pilot-req"
    if [ ! -s "$TXROOT/pilot-req" ]; then
      shown=$r; [ "$rd" = "$r" ] || shown="$r (read as $rd)"
      PILOT_OUT="$PILOT_OUT$1 writes $shown, which cannot be read as a path inside Pilot-Paths ($PILOT_RAW): Paths reads it as no path of the repository (an absolute path, a drive or ..); write a folder or file from the repository's top folder.$nl"
      bad=1; continue
    fi
    while IFS= read -r path; do
      q=${path%%"$tab"*}; inside=
      while IFS= read -r p; do
        [ "$q" = "$p" ] && { inside=1; break; }
        case "$q" in "$p"/*) inside=1; break;; esac
      done < "$TXROOT/pilot-paths"
      [ -z "$inside" ] || continue
      p=$q; [ "$q" = "$path" ] || p="$q#${path#*"$tab"}"
      shown=$r; [ "$p" = "$x" ] || shown="$r (read as $p)"
      PILOT_OUT="$PILOT_OUT$1 writes $shown, outside Pilot-Paths ($PILOT_RAW): keep it inside, or a human widens Pilot-Paths in .uak/PROJECT.md$nl"
      PILOT_OUTSIDE=1; bad=1
    done < "$TXROOT/pilot-req"
  done < "$TXROOT/pilot-entries"
  PILOT_OUT=${PILOT_OUT%"$nl"}
  [ -z "$bad" ]
}
# The regions a plan names (UAK-204) exist in the base branch as the remote has it: every PATH#NAME is a function, class,
# method or marked block of that file there; PATH#new:NAME is not; a file with no parser takes only marked blocks. One
# sentence per problem, with the names the file does have. A Paths with no # starts nothing (no fetch, no Python).
plan_regions_check() { # $1 ID, $2 its Paths (or its Reads), $3 the field name (default Paths)
  # UAK-340: before the early return below, a Paths with no # is checked against the pilot too, in this shell (no process
  # when there is no pilot); the plan file holds the Paths as written.
  if [ "${3:-Paths}" = Paths ] && ! plan_pilot_check "$1" "$2" "${PLAN_FILE:-}"; then
    local pilot_line=
    printf '%s\n' "$PILOT_OUT" > "$TXROOT/pilot-out"
    while IFS= read -r pilot_line; do die "$pilot_line"; done < "$TXROOT/pilot-out"
  fi
  case "$2" in *'#'*) ;; *) return 0;; esac
  local out= what="$1 names" field=${3:-Paths}
  [ "$field" = Paths ] || what="$1's $field names"
  # The reason normalize_paths gives (a name it cannot hold, UAK-234) is part of the sentence, so `plan --check` lists it.
  normalize_paths "$2" > "$TXROOT/plan-regions-all" 2> "$TXROOT/plan-regions-err" ||
    { die "Invalid $field for $1: $(head -n 3 "$TXROOT/plan-regions-err" | sed 's/^uak: //' | tr '\n' ' ')"; return 0; }
  grep "$(printf '\t')" "$TXROOT/plan-regions-all" > "$TXROOT/plan-regions" || return 0
  # UAK-241: one name written in two forms (`ñ` as one code point, `n` + U+0303) is two regions, since the file's bytes
  # decide; a plan that holds both in one file is told in one line, a note. Only names beyond ASCII ask, and only where
  # Python is found (its unicodedata knows the forms); this is the one place that sees every task of the plan.
  if [ "$field" = Paths ] && LC_ALL=C grep -q "$(printf '[\200-\377]')" "$TXROOT/plan-regions"; then
    local names="$TXROOT/plan-names.${TX##*/}" p=
    awk -v id="$1" '{ print id "\t" $0 }' "$TXROOT/plan-regions" >> "$names"
    [ -n "${UAK_REGIONS_PY:-}" ] || for p in python3 python py; do
      "$p" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1 && { UAK_REGIONS_PY=$p; break; }
    done
    [ -z "${UAK_REGIONS_PY:-}" ] || "$UAK_REGIONS_PY" -c 'if 1:
      import sys, unicodedata
      rows = [l.rstrip("\n").split("\t") for l in open(sys.argv[1], encoding="utf-8", errors="surrogateescape")]
      said = set()
      for i, (t, p, s) in enumerate(rows):
          for u, q, z in rows[:i] if t == sys.argv[2] else []:
              if q == p and z != s and (u, z, s) not in said and unicodedata.normalize("NFC", z) == unicodedata.normalize("NFC", s):
                  said.add((u, z, s))
                  k = 0
                  while k < min(len(z), len(s)) and z[k] == s[k]:
                      k += 1
                  e = 0
                  while e < min(len(z), len(s)) - k and z[-1 - e] == s[-1 - e]:
                      e += 1
                  cps = lambda x: " ".join("U+%04X" % ord(c) for c in x)
                  sys.stdout.buffer.write(("PLAN NOTE: `%s#%s` (%s, %s) and `%s#%s` (%s, %s) are one name in two forms (composed and decomposed): uak compares the bytes of the file, so they are two regions; write them one way if they are one.\n" % (
                      p, z, u, cps(z[k:len(z) - e]), p, s, t, cps(s[k:len(s) - e]))).encode("utf-8", "surrogateescape"))' "$names" "$1"
  fi
  git -C "$TX" fetch -q origin "refs/heads/$BASE:refs/uak/plan-base" 2>/dev/null || { conflict "Could not read the base branch $BASE to check the regions of $1."; return 0; }
  out=$(regions_py plan --repo "$TX" --rev refs/uak/plan-base --rev-name "$BASE" --specs "$TXROOT/plan-regions") ||
    conflict "$what regions that cannot be found in the base ($BASE): $(printf '%s\n' "$out" | head -n 8 | tr '\n' ' ')Regions are names in the base, never line numbers; a new one is PATH#new:NAME."
}
# The read footprint (UAK-207): `Reads:` (optional) is checked like Paths, region by region in the base, and a read names
# what exists: PATH#new:NAME is refused there (what a task creates goes in its Paths). Reads never take part in a claim.
plan_reads_check() { # $1 ID, $2 its Reads
  [ -n "$2" ] || return 0
  local err=
  err=$(normalize_paths "$2" 2>&1 >/dev/null) || { die "Invalid Reads for $1: $(printf '%s' "$err" | head -n 2 | tr '\n' ' ')A read is a file, a directory or PATH#NAME inside the repository."; return 0; }
  err=$(normalize_paths "$2" 2>/dev/null | awk -F'\t' '$2 ~ /^new:/ { printf "%s%s#%s", (n++ ? ", " : ""), $1, $2 }')
  if [ -n "$err" ]; then
    die "$1's Reads names a new region ($err): a task reads what exists in the base; what it creates goes in its Paths (PATH#new:NAME)."; return 0
  fi
  plan_regions_check "$1" "$2" Reads
}
# `plan FILE --amend`: new Paths, Verify or criteria for tasks already published, before their review.
# The amended section replaces the old one wherever the backlog is read (claims backlog/AMEND.md, last one wins);
# a claimed task's record and claim take the new Paths and Verify, so the merge gate checks the new scope.
# Why (MLB hackathon, v5 week): a fix had to touch fixtures and tests the plan missed, `uak plan` refused to
# republish the task, and the only way out was a new task or edits outside Paths.
plan_amend_mutate() {
  # A plan written on Windows is CRLF: "## PB-030\r" was an invalid ID and a list-form Verify kept a \r that broke
  # the gate's bash -c (portability audit, Oct 2026). Read an LF copy.
  [ "$PLAN_FILE" = "$TXROOT/plan-lf.md" ] || { tr -d '\r' < "$PLAN_FILE" > "$TXROOT/plan-lf.md" && coord_fold_backlog "$TXROOT/plan-lf.md" && PLAN_FILE="$TXROOT/plan-lf.md"; }
  local id= st= c= e= old_p= new_p= old_v= new_v= changes= back=
  for id in $plan_ids; do
    valid_id "$id" || die "Invalid ID in plan: $id"
    [ "$(awk -v id="$id" '/^## / && $2==id {n++} END {print n+0}' "$BACKLOG")" -eq 1 ] || conflict "$id is not in the backlog: publish it with uak plan FILE (no --amend)."
    [ "$(awk -v id="$id" '/^## / && $2==id {n++} END {print n+0}' "$PLAN_FILE")" -eq 1 ] || die "$id appears more than once in $PLAN_FILE."
    for key in Priority "Paths" "Depends on" "Verify"; do
      [ -n "$(ID=$id BACKLOG=$PLAN_FILE task_field "$key")" ] || die "$id needs $key."
    done
    ! e=$(verify_parse_error "$(ID=$id BACKLOG=$PLAN_FILE task_field Verify)") ||
      die "$id's Verify does not parse ($e): check its quotes. The merge gate runs it with bash -c."
    plan_reads_check "$id" "$(ID=$id BACKLOG=$PLAN_FILE task_field Reads)"
    st=$(field "$TX/tasks/$id.md" State); st=${st:-AVAILABLE}; back=no
    case "$st" in
      AVAILABLE|CLAIMED|BLOCKED) ;;
      # A REVIEW task whose current SHA was rejected may be amended: it goes back to CLAIMED and its owner runs done
      # again. Why (Hacktoberfest): "a reviewer rejects it first" never made amend possible (a reject kept REVIEW),
      # so the human merged on GitHub over the reject instead.
      REVIEW) [ "$(field "$TX/reviews/$id.md" Verdict)" = reject ] && [ -n "$(field "$TX/tasks/$id.md" Task-Tip)" ] &&
                [ "$(field "$TX/reviews/$id.md" SHA)" = "$(field "$TX/tasks/$id.md" Task-Tip)" ] ||
                conflict "$id is in REVIEW: its review covers the old criteria. Once a reviewer rejects its current SHA, amend moves it back to CLAIMED; more work after INTEGRATED is uak followup $id."
              back=yes;; # CLAIMED after the overlap check: it reads what the task holds in REVIEW (UAK-240)
      *) conflict "$id is $st: more work on it is uak followup $id --title TEXT.";;
    esac
    new_p=$(ID=$id BACKLOG=$PLAN_FILE task_field Paths); new_v=$(ID=$id BACKLOG=$PLAN_FILE task_field Verify)
    plan_regions_check "$id" "$new_p"
    old_p=$(ID=$id task_field Paths); old_v=$(ID=$id task_field Verify)
    # New Paths must not take files of other live claims or of OWNERS rows (same checks as a claim). Only the Paths
    # the amend adds are checked against the claims: an amend that keeps them (Depends, criteria) passes a claim under
    # them. Why (UAK-019): UAK-006's new Depends waited for UAK-008, claimed under the same Paths, to integrate.
    ( ID=$id; normalize_paths "$new_p" > "$TXROOT/paths-request" || die "Invalid Paths for $id."
      check_owners
      normalize_paths "$old_p" > "$TXROOT/paths-old" 2>/dev/null || : > "$TXROOT/paths-old"
      grep -vxF -f "$TXROOT/paths-old" "$TXROOT/paths-request" > "$TXROOT/paths-added" || :
      [ -s "$TXROOT/paths-old" ] || cp "$TXROOT/paths-request" "$TXROOT/paths-added"
      # A task narrowed at its hand-in and rejected holds what held_paths gives (lib/done.sh), not its old Paths: an entry
      # it keeps but does not hold now (another task took it after the hand-in freed it) is checked too. Why (UAK-240):
      # an amend that kept the Paths checked nothing and moved the task to CLAIMED, so two tasks held one region.
      : > "$TXROOT/paths-lost"
      if [ -s "$TXROOT/paths-old" ] && [ -f "$TX/claims/$id.md" ] && [ -n "$(field "$TX/claims/$id.md" Narrowed)" ]; then
        held_norm "$TX/claims/$id.md" > "$TXROOT/paths-held" 2>/dev/null || :
        grep -xF -f "$TXROOT/paths-old" "$TXROOT/paths-request" | grep -vxF -f "$TXROOT/paths-held" > "$TXROOT/paths-lost" || :
      fi
      [ -s "$TXROOT/paths-added" ] || [ -s "$TXROOT/paths-lost" ] || exit 0
      for c in "$TX"/claims/*.md; do
        [ -f "$c" ] && [ "$(field "$c" ID)" != "$id" ] || continue
        # A task amended in the same file counts with its NEW Paths, so an amend that drops a file frees it for another
        # in the file whatever their order. Why (v6.1.0 session): four amends had to run in a fixed order.
        # Another live task counts with what it holds now (held_paths, lib/done.sh): a handed-in task freed the rest.
        other=$(field "$c" ID); other_p=$(held_paths "$c")
        if printf '%s\n' "$plan_ids" | grep -qx "$other"; then other_p=$(ID=$other BACKLOG=$PLAN_FILE task_field Paths); fi
        normalize_paths "$other_p" > "$TXROOT/other-paths" || continue
        while IFS= read -r e; do
          printf '%s\n' "$e" > "$TXROOT/paths-lost-one"
          overlaps "$TXROOT/paths-lost-one" "$TXROOT/other-paths" || continue
          e=$(printf '%s\n' "$e" | held_value)
          conflict "The Paths of $id name $e, which $other (claimed by $(field "$c" Owner)) took after the hand-in of $id freed it: an amend does not give it back. Drop $e from the Paths of $id in the amend, or wait for $other to free it (uak wait $other --for free $e) and amend again. Nothing was written: $id stays in $st."
        done < "$TXROOT/paths-lost"
        ! overlaps "$TXROOT/paths-added" "$TXROOT/other-paths" || {
          # An AVAILABLE task holds no reservation: its amend publishes and its claim waits (the claim gate decides).
          # Why (v6.1.0 session): UAK-038 (AVAILABLE) was refused twice for tasks only waiting for review.
          [ "$st" != AVAILABLE ] || { say "$id's new Paths overlap $other (CLAIMED/REVIEW): its claim will wait for it"; continue; }
          conflict "The new Paths of $id overlap $other (claimed by $(field "$c" Owner)): split the work or ask them."; }
      done ) || exit $?
    [ "$back" != yes ] || { put "$TX/tasks/$id.md" State CLAIMED; [ ! -f "$TX/claims/$id.md" ] || put "$TX/claims/$id.md" State CLAIMED; }
    [ "$PLAN_CHECKING" != yes ] || continue
    if [ -f "$TX/tasks/$id.md" ] && [ "$st" != AVAILABLE ]; then
      put "$TX/tasks/$id.md" Paths "$(one_line "$new_p")"; put "$TX/tasks/$id.md" Verify "$(one_line "$new_v")"
      [ ! -f "$TX/claims/$id.md" ] || { put "$TX/claims/$id.md" Paths "$(one_line "$new_p")"; put "$TX/claims/$id.md" Verify "$(one_line "$new_v")"; }
      # A task narrowed at its hand-in (UAK-226) keeps in Holds only what its new Paths hold (UAK-236): an entry the amend
      # removed is dropped; of an entry and a new one that overlap, the one inside the other is kept (a whole file it held
      # that the new Paths hold by a region is held by that region, a directory by the file), else the new one (a block
      # and a function of one file).
      if [ -n "$(field "$TX/tasks/$id.md" Narrowed)" ]; then
        normalize_paths "$(field "$TX/tasks/$id.md" Holds)" > "$TXROOT/amend-holds" 2>/dev/null || : > "$TXROOT/amend-holds"
        normalize_paths "$new_p" > "$TXROOT/amend-paths" 2>/dev/null || : > "$TXROOT/amend-paths"
        : > "$TXROOT/amend-kept"
        while IFS= read -r e; do
          [ -n "$e" ] || continue
          printf '%s\n' "$e" > "$TXROOT/amend-one"
          while IFS= read -r c; do
            printf '%s\n' "$c" > "$TXROOT/amend-new"
            overlaps "$TXROOT/amend-one" "$TXROOT/amend-new" || continue
            cat "$TXROOT/amend-one" "$TXROOT/amend-new" | awk -F'\t' 'NR == 1 { h = $0; hp = $1; hs = $2; hn = NF } NR == 2 { p = $0; pp = $1; ps = $2; pn = NF }
              END { if (hp != pp) k = (pp == "." || index(hp, pp "/") == 1)
                    else if (hn == 1) k = 0
                    else if (pn == 1) k = 1
                    else k = (hs == ps || index(hs, ps ".") == 1 || (index(hs, ps ":") == 1 && hs ~ /:(new:)?item:/))
                    print (k ? h : p) }' >> "$TXROOT/amend-kept"
          done < "$TXROOT/amend-paths"
        done < "$TXROOT/amend-holds"
        e=$(LC_ALL=C sort -u "$TXROOT/amend-kept" | awk -F'\t' 'NF == 1 { w[$1] = 1; print; next } !($1 in w)' | held_value)
        put "$TX/tasks/$id.md" Holds "$e"; [ ! -f "$TX/claims/$id.md" ] || put "$TX/claims/$id.md" Holds "$e"
      fi
    fi
    changes="$changes $id"
    [ "$old_p" = "$new_p" ] || changes="$changes Paths: $old_p → $new_p;"
    [ "$old_v" = "$new_v" ] || changes="$changes Verify changed;"
    msg_append "task:$id" info "$id" "$id amended by $HUMAN: Paths $(one_line "$new_p") · Verify $(one_line "$new_v"). uak status --task $id; the merge gate checks the new Paths."
  done
  [ "$PLAN_CHECKING" != yes ] || return 0
  # Why (UAK-050): a first amend of tasks that live only in main's TASKS.md found no backlog/ directory and wrote nothing.
  mkdir -p "$TX/backlog"
  [ -f "$TX/backlog/AMEND.md" ] || printf '%s\n' '# Amended tasks (uak plan --amend)' '' \
    'Append-only; the last section of an ID replaces its section in the backlog. Why: Paths can grow before review.' '' > "$TX/backlog/AMEND.md"
  awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {on=1} /^# / {on=0} on {print}' "$PLAN_FILE" >> "$TX/backlog/AMEND.md"
  if grep -Eq '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE"; then
    [ -f "$TX/backlog/OWNERS.md" ] || printf '%s\n' '# Owners published on claims' '' '| Pattern | Owner task |' '|---|---|' > "$TX/backlog/OWNERS.md"
    grep -E '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE" >> "$TX/backlog/OWNERS.md"
  fi
  ID=
  [ -f "$TX/DECISIONS.md" ] || printf "# DECISIONS\n\nCoordination decisions on the claims branch.\n" > "$TX/DECISIONS.md"
  printf '%s\n' "- $NOW | plan --amend | $HUMAN/$AGENT | amended:$(one_line "$changes" | tr '|' '/') | Why: scope or criteria fixed before review" >> "$TX/DECISIONS.md"
}
# `plan FILE --check` (UAK-125): the publish's own validations, run to the end with die/conflict recording their
# message instead of exiting, and nothing written: the writes after them return early while PLAN_CHECKING is yes.
# Why (2026-11-20 and 21): a plan failed at publish twice for one error each, and publishing is the human's step.
plan_check_run() {
  local n= problems="$TXROOT/plan-problems"
  : > "$problems"; rm -f "$TXROOT/plan-waits.out"
  die() { printf 'ERROR: %s\n' "$*" >> "$problems"; }
  conflict() { printf 'CONFLICT: %s\n' "$*" >> "$problems"; }
  PLAN_CHECKING=yes
  plan_mutate
  plan_ids=$(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$PLAN_FILE")
  for ID in $plan_ids; do
    for dep in $(BACKLOG=$PLAN_FILE task_field "Depends on" | grep -Eo '[A-Z][A-Z0-9]*-[0-9]+'); do
      awk -v id="$dep" '/^## / && $2==id {f=1} END {exit !f}' "$BACKLOG" "$PLAN_FILE" ||
        printf "ERROR: %s's Depends on names %s, which is neither in the backlog nor in this file.\n" "$ID" "$dep" >> "$problems"
    done
  done
  [ -z "${DONE_HINT:-}" ] || say "$DONE_HINT"
  n=$(wc -l < "$problems" | tr -d ' ')
  [ "$n" -gt 0 ] || [ ! -s "$TXROOT/plan-waits.out" ] || cat "$TXROOT/plan-waits.out"
  if [ "$n" -gt 0 ]; then
    cat "$problems" >&2
    say "PLAN CHECK FAILED: $n problem(s); nothing was written. The publish stops at its first one." >&2
    exit 2
  fi
  say "OK plan --check | $(printf '%s\n' $plan_ids | wc -l | tr -d ' ') tasks would be published"
  say "Not promised: the board can change between this check and the publish (a claim, another plan); nothing was written."
  exit 0
}
# UAK-224: which tasks of the plan will wait for which, what to write instead, how long the plan takes. The reader is the
# agent that has just written the plan: every line says what will happen and what to write, ready to paste. Notices only:
# the plan is still published and the exit code does not change. Two of the plan, or one of the plan and one live on the
# board (CLAIMED, BLOCKED, REVIEW), that hold the same file or region and are not ordered by `Depends on`. The paths are
# normalized by the shell like every claim, the graph and the regions are one Python run (each shared file read once from
# the base, never once per pair). A FIX entry is printed only after the kit reads it back (plan_waits_readback): a
# region uak would read as another file, refuse, or find on other lines is named with uak's own words and left out, and
# a task left with the whole file is told it still waits. UAK_PLAN_AGENTS=N adds the hours with N agents; `uak --json plan FILE --check` (or
# UAK_PLAN_JSON=1) adds one line PLAN_JSON {...} with the same as fields.
# An entry is offered only after the kit reads it back (UAK-224, second reject: `u.py#ñandú` pasted meant a FILE of that
# name, `t.md#row:Ünï` was refused by the publish, `r1.sh#foo:bar` was not valid Paths). The waits' Python asks, this
# answers with the code the publish and the claims run, never a copy of it: $1 the directory. rt.e1 and rt.e2 hold
# entries, one a line (in one file no two entries expect the same line), rt.x1 and rt.x2 "N<TAB>line" for each line
# entry N must read as. Every entry of a file is read by ONE call of normalize_paths; only an entry whose line is
# missing from that reading is read again alone, for the kit's own words (rt.B.N.out, .err, .rc). rt.ov holds
# "ID<TAB>PX<TAB>SX<TAB>PY<TAB>SY", answered in rt.ova "ID<TAB>1" when the overlap rule of `overlaps` says they
# overlap: that rule is read from backlog.sh and run by one awk for every pair; when it cannot be read there, by one
# call of overlaps per pair (slower, the same answer).
plan_waits_readback() {
  local d=$1 b= i= rule= line= id= x= y= tab=
  tab=$(printf '\t')
  for b in 1 2; do
    [ -s "$d/rt.e$b" ] || continue
    normalize_paths "$(cat "$d/rt.e$b")" > "$d/rt.o$b" 2>/dev/null || :
    awk 'NR == FNR { seen[$0] = 1; next } { t = index($0, "\t"); if (!(substr($0, t + 1) in seen)) print substr($0, 1, t - 1) }' \
      "$d/rt.o$b" "$d/rt.x$b" | sort -u -n | while IFS= read -r i; do
        normalize_paths "$(sed -n "${i}p" "$d/rt.e$b")" > "$d/rt.$b.$i.out" 2> "$d/rt.$b.$i.err"
        printf '%s\n' "$?" > "$d/rt.$b.$i.rc"
      done
  done
  [ -s "$d/rt.ov" ] || return 0
  # The rule is taken from ent(), the first of the functions region_overlap calls, and only when its end is found inside
  # overlaps(); an awk that still fails says nothing (the fallback answers).
  rule=$(awk '/^overlaps\(\)/ { f = 1 } f && /^}/ { exit } f && /function ent\(/ { p = 1 } p && /^    }'\''/ { printf "%s    }\n", b; exit } p { b = b $0 "\n" }' "$UAK_BIN/lib/backlog.sh")
  case "$rule" in
    *'function region_overlap('*)
      awk -F'\t' "$rule"'
        { x = ($3 == "") ? $2 : $2 "\t" $3; y = ($5 == "") ? $4 : $4 "\t" $5; print $1 "\t" (region_overlap(x, y) ? 1 : 0) }' "$d/rt.ov" > "$d/rt.ova" 2>/dev/null && return 0;;
  esac
  : > "$d/rt.ova"
  while IFS= read -r line; do
    id=${line%%"$tab"*}; line=${line#*"$tab"}
    x=${line%%"$tab"*}; line=${line#*"$tab"}; [ -z "${line%%"$tab"*}" ] || x="$x$tab${line%%"$tab"*}"; line=${line#*"$tab"}
    y=${line%%"$tab"*}; line=${line#*"$tab"}; [ -z "$line" ] || y="$y$tab$line"
    printf '%s\n' "$x" > "$d/rt.ox"; printf '%s\n' "$y" > "$d/rt.oy"
    if overlaps "$d/rt.ox" "$d/rt.oy"; then printf '%s\t1\n' "$id"; else printf '%s\t0\n' "$id"; fi >> "$d/rt.ova"
  done < "$d/rt.ov"
}
plan_waits_notice() {
  local d="$TXROOT/plan-waits" id= c= st= live=0 want=0 py= rt=0 rc=0
  case "${UAK_JSON_META:-}${UAK_PLAN_JSON:-}" in '') ;; *) want=1;; esac
  rm -rf "$d"; mkdir -p "$d"; : > "$d/live.tsv"
  for id in $plan_ids; do
    normalize_paths "$(ID=$id BACKLOG=$PLAN_FILE task_field Paths)" > "$d/p.$id" 2>/dev/null || rm -f "$d/p.$id"
  done
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] || continue
    id=$(field "$c" ID); st=$(field "$c" State)
    case "$st" in CLAIMED|BLOCKED|REVIEW) ;; *) continue;; esac
    printf '%s\n' "$plan_ids" | grep -qx "$id" && continue
    # What it holds now (held_norm, lib/done.sh): a task handed in holds what it changed, so a plan waits for no more.
    held_norm "$c" > "$d/l.$id" 2>/dev/null || continue
    printf '%s\t%s\t%s\n' "$id" "$(field "$c" Owner)" "$st" >> "$d/live.tsv"; live=$((live + 1))
  done
  # A task already INTEGRATED is satisfied: whoever depends on it is not waiting for it, and what it depends on is no order.
  : > "$d/integrated"
  for c in "$TX"/tasks/*.md; do
    [ -f "$c" ] || continue
    [ "$(field "$c" State)" = INTEGRATED ] || continue
    c=${c##*/}; printf '%s\n' "${c%.md}" >> "$d/integrated"
  done
  [ "$(printf '%s\n' $plan_ids | wc -l | tr -d ' ')" -gt 1 ] || [ "$live" -gt 0 ] || [ "$want" = 1 ] || return 0
  # The interpreter is found here, not by regions_py, and regions.py is named in the environment and not in the command
  # line: a plan of bare paths never starts regions.py (test_region_claims), and this run only needs it for a shared file.
  if [ -z "${UAK_REGIONS_PY:-}" ]; then
    for py in python3 python py; do
      "$py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1 && { UAK_REGIONS_PY=$py; break; }
    done
  fi
  [ -n "${UAK_REGIONS_PY:-}" ] || { say "PLAN: no Python 3.8+ found, so the waits and the hours of this plan were not computed."; return 0; }
  # A check with problems says only the problems (a plan that stops at its first one has no waits worth reading yet).
  [ "${PLAN_CHECKING:-no}" != yes ] || exec 3>&1 1>"$TXROOT/plan-waits.out"
  # Exit 3: the Python has entries to read back before it offers them (plan_waits_readback), and runs again with the
  # answers; it prints only on its last run. A plan where no task gets an entry runs it once, as before.
  while :; do
  UAK_WAITS_REGIONS="$UAK_BIN/lib/regions.py" "$UAK_REGIONS_PY" - "$PLAN_FILE" "$BACKLOG" "$d" "$TX" "$BASE" "$UAK_REGIONS_PY" "${UAK_PLAN_AGENTS:-}" "$want" "$rt" <<'PY'
import atexit, contextlib, io, json, os, re, shlex, subprocess, sys, tempfile
plan_file, backlog_file, d, tx, base_ref, regions_py, agents, want_json, round_ = sys.argv[1:10]
regions_script = os.environ.get("UAK_WAITS_REGIONS", "")
LAST = int(round_) >= 2  # the third run never asks again: what is still not read back is not offered
_real = sys.stdout
try:
    _real.reconfigure(encoding="utf-8", newline="\n")
except (AttributeError, ValueError):
    pass
sys.stdout, _keep = io.StringIO(), [True]


@atexit.register
def _flush():
    if _keep[0]:
        _real.write(sys.stdout.getvalue())
        _real.flush()


# what earlier runs of this check learned: the base's names and regions, and the kit's answers (plan_waits_readback)
CACHE = os.path.join(d, "rt.cache.json")
try:
    cache = json.load(open(CACHE, encoding="utf-8"))
except (OSError, ValueError):
    cache = {}
for k in ("norm", "ov", "pub", "regions"):
    cache.setdefault(k, {})


def _lines(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return None


def ingest():
    """The answers of plan_waits_readback to the last run's questions, into the cache; the question files are removed."""
    for b in ("1", "2"):
        ents, exp, out = _lines(os.path.join(d, "rt.e" + b)), _lines(os.path.join(d, "rt.x" + b)), _lines(os.path.join(d, "rt.o" + b))
        if ents is None or exp is None or out is None:
            continue
        want_ = {}
        for ln in exp:
            i, _, line = ln.partition("\t")
            want_.setdefault(int(i), []).append(line)
        for i, ent in enumerate(ents, 1):
            rc = _lines(os.path.join(d, "rt.%s.%d.rc" % (b, i)))
            if rc is None:  # every line it should read as was in the one reading of all of them
                cache["norm"][ent] = [0, sorted(want_.get(i, [])), ""]
            else:
                o, e = _lines(os.path.join(d, "rt.%s.%d.out" % (b, i))), _lines(os.path.join(d, "rt.%s.%d.err" % (b, i)))
                cache["norm"][ent] = [int((rc or ["1"])[0] or 1), o or [], " ".join(l.strip() for l in (e or []) if l.strip())]
    q, a = _lines(os.path.join(d, "rt.ov")), _lines(os.path.join(d, "rt.ova"))
    if q is not None and a is not None:
        ans = dict(l.split("\t", 1) for l in a if "\t" in l)
        for ln in q:
            i, _, key = ln.partition("\t")
            if i in ans:
                cache["ov"][key] = ans[i] == "1"
    for n in os.listdir(d):
        if n.startswith("rt.") and n != "rt.cache.json":
            os.remove(os.path.join(d, n))


ingest()
KEYS = ("Priority", "Paths", "Reads", "Depends on", "Verify", "Next step", "Estimate", "Acceptance", "Tests", "Type")


def parse(path):
    out, cur, key = {}, None, None
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().replace("\r", "").split("\n")
    except OSError:
        return out
    for ln in lines:
        m = re.match(r"^## ([A-Z][A-Z0-9]*-\d+)", ln)
        if m:
            cur, key = m.group(1), None
            out[cur] = {}
            continue
        if re.match(r"^#{1,2} ", ln):
            cur = None
            continue
        if cur is None:
            continue
        m = re.match(r"^ {0,1}-\s+([A-Za-z][A-Za-z -]*?):\s*(.*)$", ln.replace("**", ""))
        if m and m.group(1) in KEYS:
            key = m.group(1)
            out[cur][key] = m.group(2)
        elif key and key != "Estimate":  # Estimates end on their own line, even before a field outside KEYS.
            out[cur][key] += "\n" + ln
    return out


plan, board = parse(plan_file), parse(backlog_file)
order = list(plan)
live = {}
for ln in open(os.path.join(d, "live.tsv"), encoding="utf-8", errors="replace").read().splitlines():
    f = ln.split("\t")
    if len(f) >= 3 and f[0] not in plan:
        live[f[0]] = {"owner": f[1], "state": f[2]}


def entries(tid, kind):
    p = os.path.join(d, kind + "." + tid)
    if not os.path.exists(p):
        return []
    out = []
    for ln in open(p, encoding="utf-8", errors="replace").read().splitlines():
        if ln:
            out.append(tuple(ln.split("\t", 1)) if "\t" in ln else (ln, ""))
    return out


held = {t: entries(t, "p") for t in order}
held.update({t: entries(t, "l") for t in live})
sect = lambda t: plan.get(t) or board.get(t) or {}
integrated = set(open(os.path.join(d, "integrated"), encoding="utf-8", errors="replace").read().split())
dep_cache = {}


def deps_of(t):
    """What t depends on, whoever t is: a task of the plan, a live one or any other task of the board; an integrated one depends on nothing now."""
    if t not in dep_cache:
        dep_cache[t] = set() if t in integrated else set(re.findall(r"[A-Z][A-Z0-9]*-\d+", re.sub(r"\([^)]*\)", "", sect(t).get("Depends on", ""))))
    return dep_cache[t]


def ov(x, y):
    (px, sx), (py, sy) = x, y
    if px == "." or py == "." or px.startswith(py + "/") or py.startswith(px + "/"):
        return True
    if px != py:
        return False
    if sx == "" or sy == "":
        return True
    ent = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(?:new:)?item:(.*)$")  # UAK-223: an entry, by NAME and KEY
    ex, ey = ent.match(sx), ent.match(sy)
    ex = ex.groups() if ex and ex.group(1) not in ("block", "new", "row") else None
    ey = ey.groups() if ey and ey.group(1) not in ("block", "new", "row") else None
    if ex and ey:
        return ex == ey
    sx, sy = ex[0] if ex else sx, ey[0] if ey else sy
    kx = ky = ""
    nx, ny = sx, sy
    if re.match(r"(block|new):", sx):
        kx, nx = sx.split(":", 1)
    if re.match(r"(block|new):", sy):
        ky, ny = sy.split(":", 1)
    if kx == "block" or ky == "block":
        return nx == ny if kx == ky else True
    if kx == "new" and ky == "new":
        return nx == ny
    if nx.startswith("row:") or ny.startswith("row:"):
        return nx == ny
    return nx == ny or nx.startswith(ny + ".") or ny.startswith(nx + ".")


def where(x, y):
    (px, _), (py, _) = x, y
    if px == py or py == ".":
        return px
    if px == ".":
        return py
    return px if px.startswith(py + "/") else py


closure = {}


def above(t):
    """Every task t waits for, through tasks of the plan, live ones and any other of the board; an integrated task is neither waited for nor a way through."""
    if t not in closure:
        out, stack = set(), list(deps_of(t))
        while stack:
            u = stack.pop()
            if u in out or u in integrated:
                continue
            out.add(u)
            stack.extend(deps_of(u))
        closure[t] = out
    return closure[t]


def ordered(a, b):
    return a in above(b) or b in above(a)


groups, pair_rows = {}, []
every = order + list(live)
for i, a in enumerate(every):
    for b in every[i + 1:]:
        if a in live and b in live or ordered(a, b):
            continue
        files = {}
        for x in held[a]:
            for y in held[b]:
                if ov(x, y):
                    files.setdefault(where(x, y), []).append((x, y))
        for fl, hits in files.items():
            g = groups.setdefault(fl, {"tasks": [], "pairs": [], "hits": []})
            g["pairs"].append((a, b))
            g["hits"].extend((a, b, x, y) for x, y in hits)
            for t in (a, b):
                if t not in g["tasks"]:
                    g["tasks"].append(t)
            pair_rows.append((a, b, fl))


# ---- the base: real names, the regions of each shared file (read once per file)
tree = None


def base_tree():
    global tree
    if tree is None and "tree" in cache:
        tree = cache["tree"]
    if tree is None:
        tree = cache["tree"] = {}
        try:
            subprocess.run(["git", "-C", tx, "fetch", "-q", "origin", "refs/heads/%s:refs/uak/plan-base" % base_ref], check=True, capture_output=True, timeout=120)
            r = subprocess.run(["git", "-C", tx, "ls-tree", "-r", "--name-only", "-z", "refs/uak/plan-base"], check=True, capture_output=True, timeout=120)
            for n in r.stdout.decode("utf-8", "surrogateescape").split("\0"):
                if n:
                    tree[n.lower()] = n
        except Exception:
            tree = cache["tree"] = {}
    return tree


def real_of(fl):
    t = base_tree()
    if fl in t:
        return t[fl], "file"
    if any(k.startswith(fl.rstrip("/") + "/") for k in t):
        return fl, "dir"
    return fl, ("new" if t else "unread")


def regions_of(fl):
    """(real, regions[(name)], why): why is empty when the file can be held by region (read once per check)."""
    if fl not in cache["regions"]:
        cache["regions"][fl] = list(_regions_of(fl))
    return tuple(cache["regions"][fl][:3])


_regs = {}


def regs_of(fl):
    """{name: [(start, end), ...]} of the file in the base, as regions.py finds them (rows included)."""
    if fl not in _regs:
        regions_of(fl)
        _regs[fl] = {k: [tuple(se) for se in v] for k, v in cache["regions"][fl][3].items()}
    return _regs[fl]


def _regions_of(fl):
    real, kind = real_of(fl)
    if kind == "dir":
        return real, [], "it is a directory", {}
    if kind == "new":
        return real, [], "it does not exist in %s yet" % base_ref, {}
    if kind == "unread":
        return real, [], "the base branch %s could not be read" % base_ref, {}
    try:
        data = subprocess.run(["git", "-C", tx, "show", "refs/uak/plan-base:" + real], check=True, capture_output=True, timeout=60).stdout
    except Exception:
        return real, [], "it could not be read from %s" % base_ref, {}
    if b"\0" in data:
        return real, [], "it is not text", {}
    m = kit_regions()  # regions.py's own reading (what `regions.py list` prints), in this process
    try:
        regs = m.find_regions(real, data.decode("utf-8", "surrogateescape"), True)[0]
    except m.Refused as exc:
        return real, [], "it does not parse: %s" % clip(("%s %s" % (real, exc)).rstrip(".")), {}
    except Exception as exc:  # noqa: BLE001 - never a traceback, never an entry
        return real, [], "it does not parse: %s" % clip("regions.py could not check this (%s: %s)" % (type(exc).__name__, exc)), {}
    names = sorted(regs, key=lambda n: (regs[n][0][0], n))
    if not names:
        return real, [], "it has no function, class, block or table row to hold", {}
    return real, names, "", regs


def show(spec):
    return "#" + spec


def pathw(name):
    """A file name as Paths must have it: the # of a name is written \\#."""
    return name.replace("#", "\\#")


def writable(name):
    """Paths splits at a comma, expands braces, drops backticks and reads a backslash as a slash: no entry can spell such a name."""
    return not re.search(r"[,{}`\\]|\s\([^)]*\)$", name)


def clip(text, n=160):
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0] if " " in text[:n] else text[:n]
    return cut.rstrip(" ,;:(") + "\u2026"


def entry(real, names):
    return pathw(real) + ",".join(show(n) for n in names)


def named(tid, names):
    text = "\n".join(sect(tid).get(k, "") for k in ("Acceptance", "Next step"))
    have, out = set(names), []
    for tok in re.findall(r"`([^`\n]+)`", text):
        t = tok.strip().lstrip("#")
        t = re.sub(r"\(\)$", "", t)
        if not t or " " in t:
            continue
        for c in (t, "row:" + t, "block:" + t):
            if c in have and c not in out:
                out.append(c)
                break
    return out


def raw_entry(tid, fl):
    """The entry of the task's own Paths that holds fl, as the plan has it (None when it is a pattern or a list in braces), and whether it is broader than the file."""
    raw = sect(tid).get("Paths", "")
    parts, depth, cur = [], 0, ""
    for ch in raw.split("\n")[0]:
        if ch == "{":
            depth += 1
        if ch == "}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    for p in parts:
        q = re.sub(r"\s+\([^)]*\)$", "", p.strip().strip("`"))
        n = q.replace("\\#", "\x03").replace("\\", "/")
        n = re.sub(r"^(\./)+", "", n).rstrip("/").lower().replace("\x03", "#")
        if "#" in q.replace("\\#", "") and (n, "") not in held[tid]:
            continue  # PATH#NAME, a region; a # that the kit reads as part of the name (`notes#1.txt`, held whole) is kept
        if n == fl or fl.startswith(n + "/") or n == ".":
            return p.strip(), n != fl
    return None, False


def own_entry(tid, fl):
    """(the entry the task holds fl through, as written; whether it is broader than the file)."""
    if tid in plan:
        raw, broad = raw_entry(tid, fl)
        if raw:
            return raw, broad
    for x in held[tid]:
        if ov(x, (fl, "")) and x[0] != fl:
            return pathw(real_of(x[0])[0]) + "/", True
    return pathw(real_of(fl)[0]), False


def holds_text(tid, fl):
    whole = [x for x in held[tid] if ov(x, (fl, "")) and x[1] == ""]
    if whole:
        return "whole"
    return ",".join(show(x[1]) for x in held[tid] if x[0] == fl and x[1]) or "whole"


def say(s):
    print(s)


# ---- the read-back: an entry is offered only when the kit, reading it as the publish and the claims do, finds (a) it
# accepted, (b) the same file as the task's own entry, (c) each region on the lines of the region it was built from and
# (d) by the rule of `overlaps`, no overlap with what the other tasks of the file hold or are offered, and an overlap
# with the whole file. normalize_paths and overlaps are asked through the shell (plan_waits_readback: one reading for
# all the entries of a check); the publish's region check and the regions' lines are regions.py's own functions.
NEED = object()
need = {"1": {}, "2": {}, "ov": {}}
R = None


def kit_regions():
    global R
    if R is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("uak_regions", regions_script)
        R = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(R)
    return R


def publish_says():
    """What the publish's region check (regions.py plan, in this process) says of every region line uak has read back
    so far: one run for all of them, its sentence per line ("" when it finds the region)."""
    lines = sorted({l for rc, out, err in cache["norm"].values() for l in out if "\t" in l} - set(cache["pub"]))
    if not lines:
        return
    m = kit_regions()
    with tempfile.TemporaryDirectory(prefix="uak-waits-") as tmp:
        p = os.path.join(tmp, "specs")
        open(p, "w", encoding="utf-8", newline="\n").write("".join(l + "\n" for l in lines))
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                m.plan(tx, "refs/uak/plan-base", p, base_ref)
            said = buf.getvalue().splitlines()
        except Exception as exc:  # noqa: BLE001 - not checked is not offered
            said = None
            why = "the publish's region check could not run (%s: %s)" % (type(exc).__name__, exc)
    for l in lines:
        fl_, spec = l.split("\t", 1)
        if said is None:
            cache["pub"][l] = why
            continue
        pre = m.show(fl_, spec) + ": "
        cache["pub"][l] = next((s for s in said if s.startswith(pre)), "")


def lines_of(fl, spec):
    return kit_regions().spans_for(spec, regs_of(fl))


def spans_text(spans):
    return ", ".join("%d-%d" % se for se in spans) or "none"


def as_read(l):
    p, t, s = l.partition("\t")
    return "`%s#%s`" % (p, s) if t else "the file `%s`" % p


def norm_of(batch, ent, lines):
    """uak's reading of the entry ent (rc, lines, its words), or NEED (asked for, unless this is the last run)."""
    got = cache["norm"].get(ent)
    if got is None and not LAST:
        need[batch][ent] = lines
        return NEED
    return got


def readback(fl, real, n):
    """(None, spec as read) when uak reads `real#n` back as the region n of the same file, else (a sentence, None);
    NEED when it has not been asked yet."""
    ent = entry(real, [n])
    got = norm_of("1", ent, [fl + "\t" + n])
    if got is NEED:
        return NEED
    if got is None:
        return "uak could not read it back in this check", None
    rc, out, err = got
    if rc or err:
        return "uak refuses `%s`: %s" % (ent, re.sub(r"^uak: ", "", err) or "exit %d" % rc), None
    if len(out) != 1 or "\t" not in out[0]:
        return "uak reads `%s` as %s, not as a region of `%s`" % (ent, " and ".join(as_read(l) for l in out) or "nothing", pathw(real)), None
    if out[0].partition("\t")[0] != fl:  # uak folds A-Z and some accented capitals, not Ä: the base's `Ärbol.py` is not `ärbol.py`
        return "uak reads `%s` as a region of the file `%s`, which is not `%s`, the file the task holds" % (ent, pathw(out[0].partition("\t")[0]), pathw(fl)), None
    rb = out[0].split("\t", 1)[1]
    said = "" if rb == n else "uak reads `%s` as `%s#%s`" % (ent, pathw(real), rb)
    if out[0] not in cache["pub"]:
        publish_says()
    if cache["pub"].get(out[0]):
        return (said + "; the publish refuses that: " if said else "the publish refuses it: ") + cache["pub"][out[0]], None
    try:
        a, b = lines_of(fl, rb), lines_of(fl, n)
    except Exception as exc:  # noqa: BLE001
        return (said + "; " if said else "") + "its lines could not be read (%s)" % exc, None
    if a != b:
        return (said + ", which is" if said else "it is") + " lines %s of the base, not lines %s (`#%s`)" % (spans_text(a), spans_text(b), n), None
    return None, rb


def kit_overlap(x, y):
    """The rule of `overlaps` (backlog.sh) on two read lines (path, spec): True, False, or NEED."""
    key = "%s\t%s\t%s\t%s" % (x[0], x[1], y[0], y[1])
    if key in cache["ov"]:
        return cache["ov"][key]
    if LAST:
        return None
    need["ov"][key] = True
    return NEED


def offer(fl, real, tasks, wholes, picks):
    """{task: [names offered]}, {task: [(name, why, kind)]}: the regions each task's entry may hold after the read-back,
    in the order of the plan (a later task never takes what an earlier one is offered)."""
    taken = [((fl, x[1]), u, "holds") for u in tasks if u not in wholes for x in held[u] if x[0] == fl and x[1]]
    got, refused = {}, {}
    for t in wholes:
        mine, lines = [], []
        for n in picks[t]:
            v = readback(fl, real, n)
            if v is not NEED and v[0]:
                refused.setdefault(t, []).append((n, v[0], "write"))
                continue
            x = (fl, n if v is NEED else v[1])
            whole = kit_overlap(x, (fl, ""))
            ovs = [(y, u, how, kit_overlap(x, y)) for y, u, how in taken if u != t]
            if v is NEED or whole is NEED or any(o is NEED for _, _, _, o in ovs):
                mine.append(n)  # asked for: this run prints nothing, the next one knows
                lines.append(x)
                continue
            if whole is None or any(o is None for _, _, _, o in ovs):
                refused.setdefault(t, []).append((n, "uak could not read it back in this check", "write"))
                continue
            if not whole:
                refused.setdefault(t, []).append((n, "uak's overlap rule (overlaps) does not find `%s#%s` overlapping the whole file `%s`" % (
                    pathw(real), x[1], pathw(real)), "write"))
                continue
            hits = [(y, u, how) for y, u, how, o in ovs if o]
            if hits:
                y, u, how = hits[0]
                refused.setdefault(t, []).append((n, "uak's overlap rule (overlaps) finds `%s#%s` overlaps `%s#%s`, which %s %s" % (
                    pathw(real), x[1], pathw(real), y[1], u, "holds" if how == "holds" else "is offered above"), "overlap"))
                continue
            mine.append(n)
            lines.append(x)
        if len(mine) > 1:  # the entry as it will be written, read back whole
            ent = entry(real, mine)
            want_ = sorted("%s\t%s" % x for x in lines)
            v = norm_of("2", ent, want_)
            if v is None:
                v = (1, [], "uak could not read it back in this check")
            if v is not NEED and (v[0] or v[2] or sorted(v[1]) != want_):
                why = v[2] or "uak reads `%s` as %s, not as the regions it names" % (ent, " and ".join(as_read(l) for l in v[1]) or "nothing")
                refused.setdefault(t, []).extend((n, why, "write") for n in mine)
                mine, lines = [], []
        got[t] = mine
        taken += [(x, t, "offered") for x in lines]
    return got, refused


def why_not(items):
    """`#a` cannot be written in Paths (in uak's words: ...); `#b` is not offered (...)."""
    return "; ".join("`%s` %s (in uak's words: %s)" % (show(n), "cannot be written in Paths" if kind == "write" else "is not offered", why.rstrip(".").rstrip())
                     for n, why, kind in items)


def examples_of(fl, real, free):
    """Up to five regions of the file that uak reads back as written (shown as syntax, never as an answer)."""
    out = []
    for n in free[:10]:
        v = readback(fl, real, n)
        if v is not NEED and not v[0]:
            out.append(n)
    return out[:5]


try:
    listing = "%s %s" % (os.path.basename(regions_py), shlex.quote(os.path.relpath(regions_script).replace("\\", "/")))
except ValueError:
    listing = "%s %s" % (os.path.basename(regions_py), shlex.quote(regions_script))
fixes = []
CAVEAT = "check these are what it edits"
ORDER = "one of them must wait, or order them with `Depends on`"
for fl, g in groups.items():
    tasks = sorted(g["tasks"], key=lambda t: every.index(t))
    real, names, why = regions_of(fl)
    if not why and not writable(real):
        names, why = [], "its name has a comma, a brace, a backtick or a backslash, which no entry of Paths can spell"
    wr = pathw(real)
    mine = [t for t in tasks if t not in live]
    hold = {t: holds_text(t, fl) for t in tasks}
    ent = {t: own_entry(t, fl) for t in tasks}
    broad = any(ent[t][1] for t in tasks)
    if broad:  # a task holds a directory of the file: each one is named by what it wrote
        for t in tasks:
            if hold[t] == "whole":
                hold[t] = "`%s`" % ent[t][0]
    pp = [p for p in g["pairs"] if p[0] not in live and p[1] not in live]
    side = [t for t in mine if any(t in p for p in pp)]

    def phrase(h, plural=False):
        return "%s %s" % ("hold" if plural else "holds", h if h.startswith("`") else "it " + h)
    parts = []
    if pp:
        kinds = []
        for h in [hold[t] for t in side]:
            if h not in kinds:
                kinds.append(h)
        said_ = []
        for h in kinds:
            ts = [t for t in side if hold[t] == h]
            said_.append("%s %s" % (", ".join(ts) if len(ts) <= 4 else "%s, ... (%d tasks)" % (", ".join(ts[:3]), len(ts)), phrase(h, len(ts) != 1)))
        parts.append("; ".join(said_) + "; none depends on another, so they are built one after the other, in the order of the plan (%d pair%s)" % (len(pp), "" if len(pp) == 1 else "s"))
    on_board = []
    for l in [t for t in tasks if t in live]:
        who = [t for t in mine if any(l in p and t in p for p in g["pairs"])]
        on_board.append("%s (live, %s, %s) %s, so %s will wait for it" % (l, live[l]["owner"], live[l]["state"], phrase(hold[l]), ", ".join(who)))
    say("WAIT %s: %s" % (wr, "; ".join(parts + on_board)))
    taken = set(x[1] for t in tasks for x in held[t] if x[0] == fl and x[1] and not x[1].startswith("new:"))
    wholes = [t for t in tasks if hold[t] == "whole" or hold[t].startswith("`")]
    # two tasks that hold the same region: there is nothing to narrow, one of them has to move
    said = set()
    for a_, b_, x, y in g["hits"]:
        if x[1] and y[1] and (a_, b_, x[1], y[1]) not in said:
            said.add((a_, b_, x[1], y[1]))
            spec = x[1] if x[1] == y[1] else "%s and #%s" % (show(x[1]), y[1])
            say("  FIX %s and %s%s both hold `%s%s`: one of them takes a function or block of its own (`%s#new:NAME` for what a task adds), or make one of them `Depends on` the other." % (a_, b_, " (live)" if b_ in live or a_ in live else "", wr, show(x[1]) if x[1] == y[1] else show(x[1]) + "` and `" + wr + show(y[1]), wr))
            fixes.append({"task": a_, "with_task": b_, "file": real, "replace": None, "with": None, "how": "same-region", "region": spec, "live": a_ in live or b_ in live})
    if not wholes:
        continue
    if why:
        say("  FIX %s: `%s` cannot be held by region (%s): give each task its own new file, or make one of them `Depends on` the other." % (", ".join(wholes), wr, why))
        for t in wholes:
            fixes.append({"task": t, "file": real, "replace": raw_entry(t, fl)[0] or wr, "with": None, "how": "not-holdable", "why": why, "live": t in live,
                          "other_ways": ["a new file per task", "Depends on"]})
        continue
    dirs = [t for t in wholes if ent[t][1]]
    if dirs:
        # the directory's task wrote no entry on this file: it is told about the directory it wrote, never about a path of its own
        for t in dirs:
            others = [u for u in tasks if u != t and any(t in p and u in p for p in g["pairs"])]
            say("  FIX %s%s holds the directory `%s`, which covers `%s` of %s: list the files of it that the task edits one by one in its Paths instead of `%s`%s, or order the tasks with `Depends on`." % (
                t, " (live, %s)" % live[t]["owner"] if t in live else "", ent[t][0], wr, ", ".join(others), ent[t][0], " (the human runs `uak plan FILE --amend` for a live task)" if t in live else ""))
            fixes.append({"task": t, "with_task": others, "file": real, "replace": ent[t][0], "with": None, "how": "directory", "why": "it holds the directory %s" % ent[t][0], "live": t in live})
        continue
    # what each task's own words name: a region named by two tasks (or held by another) is offered to none, so the entries offered never overlap
    want = {t: named(t, names) for t in wholes}
    picks, clash = {t: [] for t in wholes}, {t: [] for t in wholes}
    for t in wholes:
        for n in want[t]:
            b_ = None
            for u in tasks:
                if u == t:
                    continue
                theirs = want[u] if u in want else [x[1] for x in held[u] if x[0] == fl and x[1] and not x[1].startswith("new:")]
                hit = next((s_ for s_ in theirs if ov((fl, n), (fl, s_))), None)
                if hit is not None:
                    b_ = u
                    break
            if b_ is None:
                picks[t].append(n)
            else:
                clash[t].append((n, b_, hit))
    told = set()
    unnamed = []
    offered, refused = offer(fl, real, tasks, wholes, picks)
    for t in wholes:
        mine_n = offered.get(t, [])
        if not picks[t] and clash[t]:
            for b_ in sorted({b for _, b, _ in clash[t]}, key=tasks.index):
                items = [(n, s_) for n, bb, s_ in clash[t] if bb == b_]
                ns = ", ".join("`%s`" % show(n) for n, _ in items)
                same = all(n == s_ for n, s_ in items)
                key = (frozenset((t, b_)), frozenset([(t, n) for n, _ in items] + [(b_, s_) for _, s_ in items]))
                # two names that differ and still overlap for uak (`A` and `A.b`, a block and any region of its file)
                pairs_ = "; ".join("`%s` (%s) and `%s` (%s)" % (show(n), t, show(s_), b_) for n, s_ in items)
                if b_ in want and key not in told:
                    if same:
                        say("  FIX %s and %s: both name %s of `%s`: %s." % (tuple(sorted((t, b_), key=tasks.index)) + (ns, wr, ORDER)))
                    else:
                        say("  FIX %s and %s: %s of `%s` overlap by uak's rule (a region holds its methods, a block holds every region of its file): %s." % (
                            tuple(sorted((t, b_), key=tasks.index)) + (pairs_, wr, ORDER)))
                elif b_ not in want:
                    if same:
                        say("  FIX %s: %s of `%s` %s held by %s: %s." % (t, ns, wr, "is" if ns.count("`") == 2 else "are", b_, ORDER))
                    else:
                        say("  FIX %s: %s of `%s` overlap by uak's rule, and %s holds the second: %s." % (t, pairs_, wr, b_, ORDER))
                told.add(key)
                fixes.append({"task": t, "with_task": b_, "file": real, "replace": raw_entry(t, fl)[0] or wr, "with": None, "how": "same-named" if same else "overlapping",
                              "regions": [show(n) for n, _ in items], "their_regions": [show(s_) for _, s_ in items], "live": t in live})
            continue
        if not picks[t]:
            unnamed.append(t)
            continue
        rep, _ = raw_entry(t, fl)
        also = "".join((" `%s` is also %s %s: if both edit it, %s." % (show(n), "named by" if b_ in want else "held by", b_, ORDER)) if n == s_ else
                       (" `%s` overlaps `%s`, %s %s, by uak's rule: if both edit them, %s." % (show(n), show(s_), "named by" if b_ in want else "held by", b_, ORDER))
                       for n, b_, s_ in clash[t])
        no = refused.get(t, [])
        gone = [{"region": show(n), "why": why, "kind": kind} for n, why, kind in no]
        who = "%s (live, %s)" % (t, live[t]["owner"]) if t in live else t
        if not mine_n:  # every region its text names was refused by the kit's own reading
            say("  FIX %s: no entry to paste, it keeps `%s` whole: %s.%s" % (who, wr, why_not(no), also))
            fixes.append({"task": t, "file": real, "replace": rep or wr, "with": None, "how": "not-writable", "regions": [show(n) for n, _, _ in no],
                          "why": "; ".join("%s: %s" % (show(n), why) for n, why, _ in no), "refused": gone, "live": t in live})
            continue
        new = entry(real, mine_n)
        instead = "instead of `%s`" % rep if rep else "in place of the entry that holds `%s` (a pattern)" % wr
        left = (" %s; if it edits %s, it keeps `%s` whole instead." % (why_not(no), "it" if len(no) == 1 else "them", wr)) if no else ""
        if t in live:
            say("  FIX %s (live, %s): its Paths can be narrowed by an amend (the human runs `uak plan FILE --amend`): write `%s` %s (named in backticks in its text: ask %s whether these are what it edits).%s%s" % (t, live[t]["owner"], new, instead, live[t]["owner"], left, also))
        else:
            say("  FIX %s: in its Paths write `%s` %s (named in backticks in its text: %s).%s%s" % (t, new, instead, CAVEAT, left, also))
        fx = {"task": t, "file": real, "replace": rep, "with": new, "how": "regions", "regions": [show(n) for n in mine_n], "live": t in live, "amend": t in live}
        if gone:
            fx["refused"] = gone
        fixes.append(fx)
    if unnamed:
        free = [n for n in names if not any(ov((fl, n), (fl, s)) for s in taken) and not any(ov((fl, n), (fl, s)) for u in picks for s in picks[u])]
        examples = examples_of(fl, real, sorted(free, key=lambda n: "." in n))
        who = [("%s (live, %s)" % (t, live[t]["owner"])) if t in live else t for t in unnamed]
        say("  FIX %s: %s text names no region of `%s`, so there is no entry to paste. `%s` can be held by region (%d regions; `%s list %s` lists them): each task must name only the regions IT edits (in backticks in its Acceptance or Next step, or in its Paths), and %s must name different ones%s.%s" % (
            ", ".join(who) if len(who) <= 4 else "%s, ... (%d tasks)" % (", ".join(who[:3]), len(who)), "its" if len(who) == 1 else "their", wr, wr, len(names), listing, shlex.quote(real),
            "it and the others on this file" if len(who) == 1 else "the tasks of this file",
            "; a live task is narrowed by an amend (the human runs `uak plan FILE --amend`)" if any(t in live for t in unnamed) else "",
            " Syntax examples, NOT an answer for any task: %s." % ", ".join(show(n) for n in examples) if examples else ""))
        for t in unnamed:
            fixes.append({"task": t, "file": real, "replace": raw_entry(t, fl)[0] or wr, "with": None, "how": "none-named", "why": "its text names no region of the file; the file has %d" % len(names),
                          "regions_count": len(names), "live": t in live})
    # a task left with the whole file still waits for every task of the file that holds a region of it once pasted
    if any(offered.values()):
        holders = [u for u in tasks if offered.get(u) or (u not in wholes and any(x[0] == fl and x[1] for x in held[u]))]
        keep, by_wait = [t for t in wholes if not offered.get(t)], {}
        for k in keep:
            w = tuple(u for u in holders if u != k and any(k in p and u in p for p in g["pairs"]))
            if w:
                by_wait.setdefault(w, []).append(k)
                for x in fixes:
                    if x["task"] == k and x["file"] == real:
                        x["waits_for"] = list(w)
        for w, ks in by_wait.items():
            one = len(ks) == 1
            say("  FIX %s keep%s `%s` whole (no entry above for %s), so %s still wait%s for %s even once the entries above are pasted: %s." % (
                ", ".join(("%s (live)" % k) if k in live else k for k in ks), "s" if one else "", wr, "it" if one else "them", "it" if one else "they", "s" if one else "", ", ".join(w), ORDER))

if any(need.values()):  # entries not read back yet: ask (plan_waits_readback) and run again; this run prints nothing
    def _write(name, rows):
        open(os.path.join(d, name), "w", encoding="utf-8", newline="\n").write("".join(r + "\n" for r in rows))
    for b in ("1", "2"):
        if need[b]:
            ents = list(need[b])
            _write("rt.e" + b, ents)
            _write("rt.x" + b, ["%d\t%s" % (i, l) for i, e in enumerate(ents, 1) for l in need[b][e]])
    if need["ov"]:
        _write("rt.ov", ["%d\t%s" % (i, k) for i, k in enumerate(need["ov"], 1)])
    json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    _keep[0] = False
    sys.exit(3)

# ---- the time
def pair_doc(a, b, fl):
    r = real_of(fl)[0]
    first, second = (b, a) if (b in live or (a not in live and every.index(b) < every.index(a))) else (a, b)
    return {"file": r, "tasks": [a, b], "live": a in live or b in live, "waits": second, "for": first,
            "fix": [x for x in fixes if x["file"] == r and x["task"] in (a, b)]}


def hours(s):
    s = (s or "").strip().lower()
    m = re.match(r"^~?\s*([0-9]+(?:[.,][0-9]+)?)\s*(.*)$", s)
    if not m:
        return None
    n, u = float(m.group(1).replace(",", ".")), m.group(2).strip()
    if re.match(r"^(h|hr|hrs|hour|hours|hora|horas)\b", u):
        return n
    if re.match(r"^(d|day|days|dia|dias|día|días)\b", u):
        return n * 8
    if u == "" or re.match(r"^(m|min|mins|minute|minutes|minuto|minutos)\b", u):
        return n / 60.0
    return None


def fmt(x):
    return str(int(round(x))) if abs(x - round(x)) < 1e-9 else ("%.1f" % x).rstrip("0").rstrip(".")


n = len(order)
est, unknown = {}, []
for t in order:
    raw = (plan[t].get("Estimate") or "").strip()
    h = hours(raw) if raw else None
    est[t] = h
    if h is None:
        unknown.append((t, raw))
pairs_plan = [(a, b, fl) for a, b, fl in pair_rows if a in plan and b in plan]
want = want_json == "1"
ag = int(agents) if agents.isdigit() and int(agents) > 0 else 0
if n < 2 or not (pairs_plan or any(plan[t].get("Estimate") for t in order) or ag or want):
    if want:
        print("PLAN_JSON " + json.dumps({"v": 1, "tasks": n, "pairs": [pair_doc(a, b, fl) for a, b, fl in pair_rows], "fixes": fixes, "chain": None, "hours": None, "width": None}))
    sys.exit(0)

idx = {t: i for i, t in enumerate(order)}
preds = {t: {u for u in above(t) if u in plan} for t in order}
rank, left = [], set(order)
while left:
    ready = [t for t in order if t in left and not (preds[t] & left)]
    if not ready:
        break
    rank.append(ready[0])
    left.discard(ready[0])
cyc = bool(left)
doc = {"v": 1, "tasks": n}
if not cyc:
    pos = {t: i for i, t in enumerate(rank)}
    kind = {}
    for t in order:
        for u in preds[t]:
            kind[(u, t)] = ("dependency", None)
    for a, b, fl in pairs_plan:
        u, v = (a, b) if pos[a] < pos[b] else (b, a)
        if (u, v) not in kind:
            kind[(u, v)] = ("wait", real_of(fl)[0])
    into = {t: [u for (u, v) in kind if v == t] for t in order}
    best = {}
    for t in rank:
        h = est[t] or 0.0
        cand = [(best[u][0], best[u][1], u) for u in into[t]]
        top = max(cand, key=lambda c: (c[0], c[1])) if cand else (0.0, 0, None)
        best[t] = (top[0] + h, top[1] + 1, top[2])
    end = max(rank, key=lambda t: (best[t][0], best[t][1]))
    chain = []
    while end:
        chain.append(end)
        end = best[end][2]
    chain.reverse()
    hops = [(chain[i], chain[i + 1], kind[(chain[i], chain[i + 1])]) for i in range(len(chain) - 1)]
    known = not unknown
    work = sum(est[t] for t in order) if known else None
    atbest = sum(est[t] for t in chain) if known else None
    waitfiles = sorted({k[1] for _, _, k in hops if k[0] == "wait"})
    waith = sum(est[a] or 0 for a, _, k in hops if k[0] == "wait") if known else None
    only = bool(hops) and all(k[0] == "wait" for _, _, k in hops)
    # width: the most tasks no one of which has to wait for another (Dilworth: tasks minus the best matching)
    succ = {t: set() for t in order}
    for (u, v) in kind:
        succ[u].add(v)
    reach = {}
    for t in reversed(rank):
        s = set()
        for v in succ[t]:
            s |= {v} | reach[v]
        reach[t] = s
    match = {}

    def aug(u, seen):
        for v in reach[u]:
            if v in seen:
                continue
            seen.add(v)
            if v not in match or aug(match[v], seen):
                match[v] = u
                return True
        return False
    width = n - sum(1 for u in order if aug(u, set()))
    sim = None
    if ag and known:
        done, started, running, t_now = {}, set(), [], 0.0
        while len(done) < n:
            for fin, t in [r for r in running if r[0] <= t_now + 1e-9]:
                done[t] = fin
            running = [r for r in running if r[1] not in done]
            ready = [t for t in order if t not in started and all(p in done for p in {u for (u, v) in kind if v == t})]
            ready.sort(key=lambda t: (-est[t], idx[t]))  # the longest of the ready tasks first, then the order of the plan
            for t in ready[:max(0, ag - len(running))]:
                started.add(t)
                running.append((t_now + est[t], t))
            if running:
                t_now = min(r[0] for r in running)
        sim = max(done.values())
    why = "; ".join("%s has %s" % (t, ("'%s', which is not hours (h, hour, d, min)" % raw) if raw else "no Estimate") for t, raw in unknown)
    if known:
        s = "%s h of work, %s h at best with any number of agents; the chain is %s" % (fmt(work), fmt(atbest), (", ".join(chain) if len(chain) <= 8 else ", ".join(chain[:4]) + ", ... (%d tasks), " % len(chain) + ", ".join(chain[-2:])))
        if waith:
            s += "; %s h of it is the wait for %s" % (fmt(waith), waitfiles[0] if len(waitfiles) == 1 else "%d files" % len(waitfiles))
    else:
        s = "no hours can be told: %s. The longest chain by order is %s" % (why, ", ".join(chain) if len(chain) <= 8 else ", ".join(chain[:4]) + ", ... (%d tasks), " % len(chain) + ", ".join(chain[-2:]))
    say("PLAN: " + s)
    say("PLAN: at most %d task%s can be built at the same time (the widest point of the plan)." % (width, "" if width == 1 else "s"))
    if only:
        say("PLAN: that chain is made only of shared paths (a wait, not a dependency: no `Depends on` joins them): holding regions instead of whole files would cut it; see the FIX lines above.")
    elif waitfiles and hops:
        say("PLAN: %d hop%s of that chain %s a wait for a shared path, not a dependency." % (sum(1 for _, _, k in hops if k[0] == "wait"), "" if sum(1 for _, _, k in hops if k[0] == "wait") == 1 else "s", "is" if sum(1 for _, _, k in hops if k[0] == "wait") == 1 else "are"))
    if ag:
        if known:
            say("PLAN: with %d agent%s: %s h (an estimate: when more tasks are ready than agents, the longest start first; no task is ever late)." % (ag, "" if ag == 1 else "s", fmt(sim)))
        else:
            say("PLAN: with %d agent%s: not told, the hours above are not known." % (ag, "" if ag == 1 else "s"))
    doc.update({"chain": {"tasks": chain, "hours": atbest, "wait_hours": waith, "wait_files": waitfiles, "only_shared_paths": only,
                          "hops": [{"from": a, "to": b, "kind": k[0], "file": k[1]} for a, b, k in hops]},
                "hours": {"work": work, "at_best": atbest, "agents": ag or None, "with_agents": sim,
                          "unknown": [{"task": t, "estimate": raw or None} for t, raw in unknown]},
                "width": width})
else:
    say("PLAN: the Depends on of this plan make a cycle among %s: no hours can be told." % ", ".join(sorted(left)))
    doc.update({"chain": None, "hours": None, "width": None})
doc["pairs"] = [pair_doc(a, b, fl) for a, b, fl in pair_rows]
doc["fixes"] = fixes
if want:
    print("PLAN_JSON " + json.dumps(doc))
PY
  rc=$?
  [ "$rc" -eq 3 ] || break
  plan_waits_readback "$d"; rt=$((rt + 1))
  done
  [ "$rc" -eq 0 ] || say "PLAN: the waits and the hours of this plan could not be computed."
  [ "${PLAN_CHECKING:-no}" != yes ] || exec 1>&3 3>&-
}
plan_mutate() {
  # A plan written on Windows is CRLF: "## PB-030\r" was an invalid ID and a list-form Verify kept a \r that broke
  # the gate's bash -c (portability audit, Oct 2026). Read an LF copy.
  [ "$PLAN_FILE" = "$TXROOT/plan-lf.md" ] || { tr -d '\r' < "$PLAN_FILE" > "$TXROOT/plan-lf.md" && coord_fold_backlog "$TXROOT/plan-lf.md" && PLAN_FILE="$TXROOT/plan-lf.md"; }
  [ "$PLAN_CHECK" != yes ] || [ "${PLAN_CHECKING:-no}" = yes ] || plan_check_run
  [ "$(coord_source_field Plan-Channel main)" = claims ] ||
    conflict "Plan-Channel is not claims in .uak/PROJECT.md: publish the backlog by PR to $BASE."
  plan_ids=$(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$PLAN_FILE")
  [ -n "$plan_ids" ] || die "The file has no task sections: each starts with a line \"## PB-030 · Title\" (the ID as in TASKS.md, uppercase), then - **Priority:**, - **Paths:**, - **Verify:**."
  # Advisory hints (UAK-051): a task's own words that point outside its Paths. Never fails; absent until lint.sh has it.
  if type lint_paths_hint >/dev/null 2>&1; then lint_paths_hint "$PLAN_FILE" || true; fi
  if type lint_tests_named >/dev/null 2>&1; then lint_tests_named "$PLAN_FILE" || true; fi
  # UAK-206: what the tasks' own words name that their Paths do not hold, and the tasks that are too wide. Advisory.
  if type plan_scope_hints >/dev/null 2>&1; then plan_scope_hints "$PLAN_FILE" || true; fi
  if [ "$PLAN_AMEND" = yes ]; then plan_amend_mutate; return; fi
  local e=
  for ID in $plan_ids; do
    valid_id "$ID" || die "Invalid ID in plan: $ID"
    [ "$(awk -v id="$ID" '/^## / && $2==id {n++} END {print n+0}' "$BACKLOG" "$PLAN_FILE")" -eq 1 ] ||
      conflict "$ID already exists in the backlog or is duplicated. To change its Paths, Verify or criteria before review: uak plan FILE --amend."
    for key in Priority "Paths" "Depends on" "Verify"; do
      [ -n "$(BACKLOG=$PLAN_FILE task_field "$key")" ] || die "$ID needs $key."
    done
    ! e=$(verify_parse_error "$(BACKLOG=$PLAN_FILE task_field Verify)") ||
      die "$ID's Verify does not parse ($e): check its quotes. The merge gate runs it with bash -c."
    plan_regions_check "$ID" "$(BACKLOG=$PLAN_FILE task_field Paths)"
    plan_reads_check "$ID" "$(BACKLOG=$PLAN_FILE task_field Reads)"
  done
  # A task the claim would refuse for good (its Paths under another task's OWNERS row): said now, not at claim time.
  { cat "$BACKLOG"; printf '\n'; cat "$PLAN_FILE"; } > "$TXROOT/plan-backlog"
  { cat "$OWNERS" 2>/dev/null; grep -E '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE"; } > "$TXROOT/plan-owners"
  DONE_HINT=$(BACKLOG="$TXROOT/plan-backlog" OWNERS="$TXROOT/plan-owners" owner_conflicts $plan_ids | while IFS='|' read -r id pat owner; do
    printf 'PLAN WARNING: %s can never be claimed: its Paths fall under %s, owned by %s. Drop the path (uak plan FILE --amend), give the OWNERS row to %s, or make %s depend on %s.\n' "$id" "$pat" "$owner" "$id" "$owner" "$id"
  done)
  plan_waits_notice
  [ "$PLAN_CHECKING" != yes ] || return 0
  mkdir -p "$TX/backlog"
  [ -f "$TX/backlog/TASKS.md" ] || printf '%s\n' '# Backlog published on claims (uak plan)' '' \
    'Append-only; added to .uak/TASKS.md from main. Why: adding tasks never waits for a PR.' > "$TX/backlog/TASKS.md"
  awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {on=1} /^# / {on=0} on {print}' "$PLAN_FILE" >> "$TX/backlog/TASKS.md"
  if grep -Eq '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE"; then
    [ -f "$TX/backlog/OWNERS.md" ] || printf '%s\n' '# Owners published on claims' '' '| Pattern | Owner task |' '|---|---|' > "$TX/backlog/OWNERS.md"
    grep -E '^\|.*\|[[:space:]]*[A-Z][A-Z0-9]*-[0-9]+[[:space:]]*\|' "$PLAN_FILE" >> "$TX/backlog/OWNERS.md"
  fi
  ID=
  [ -f "$TX/DECISIONS.md" ] || printf "# DECISIONS\n\nCoordination decisions on the claims branch.\n" > "$TX/DECISIONS.md"
  printf '%s\n' "- $NOW | plan | $HUMAN/$AGENT | tasks added: $(printf '%s ' $plan_ids)| Why: backlog without PR (Plan-Channel: claims)" >> "$TX/DECISIONS.md"
  msg_append all info - "Backlog: new tasks $(printf '%s ' $plan_ids)published by $HUMAN. uak next shows them."
}
# `uak extend ID --add ENTRY --why TEXT` (UAK-278): the owner of a CLAIMED task adds ONE entry to its Paths by itself, when
# every check below passes; anything else stays a human's amend. Why (2026-12-01 to 03): five times an author found that
# its fix needed one more region its plan did not name (a row of a table, the function that prints a message), stopped
# and waited for the human to write and publish an amend; twice it ran out of context while it waited.
# extend_args: the arguments, read by bin/uak before the parsing every task command shares (EXTEND_ID, EXTEND_ADD,
# EXTEND_WHY, EXTEND_WAY); what needs no Git is refused here: a usage error exits 2, a folder, a pattern or a path only a
# human changes is refused (exit 3) before any fetch.
extend_args() {
  local usage="Usage: extend ID --add ENTRY --why TEXT (one region PATH#NAME, PATH#new:NAME, a row PATH#row:KEY, or one file of the base)."
  local a=no w=no e= id= norm= seg= rest= why=
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --add|--why)
        [ "$#" -gt 1 ] || UAK_CODE=invalid-option die "Missing value for $1. $usage"
        case "$1:$a:$w" in --add:yes:*|--why:*:yes) UAK_CODE=invalid-option die "extend takes one $1: it adds one entry for one reason. $usage";; esac
        if [ "$1" = --add ]; then EXTEND_ADD=$2; a=yes; else EXTEND_WHY=$2; w=yes; fi
        shift 2;;
      -*) UAK_CODE=invalid-option die "Invalid option $1 for extend. $usage";;
      *) [ -z "$EXTEND_ID" ] || UAK_CODE=invalid-option die "Unexpected argument: $1 (a --why of several words goes in quotes). $usage"
         EXTEND_ID=$1; shift;;
    esac
  done
  [ -n "$EXTEND_ID" ] || die "Missing ID. $usage"
  id=$(norm_id "$EXTEND_ID"); valid_id "$id" || bad_id "$EXTEND_ID"
  [ -n "$EXTEND_ADD" ] || die "extend needs --add ENTRY. $usage"
  why=$(one_line "$EXTEND_WHY"); why=${why#"${why%%[![:space:]]*}"}; why=${why%"${why##*[![:space:]]}"}; EXTEND_WHY=$why
  [ -n "$why" ] || die "extend needs --why TEXT: one sentence of why the fix needs $EXTEND_ADD (the human and the reviewer read it). $usage"
  [ "${#why}" -le 300 ] || die "--why is ${#why} characters, at most 300: one sentence of why the fix needs $EXTEND_ADD."
  e=$EXTEND_ADD
  # The entry is shown inside suggested commands ("uak msg human ..."): no character a shell reads there.
  rest=${e//\\#/}
  case "$rest" in
    *[[:space:]]*|*[[:cntrl:]]*|*'"'*|*"'"*|*'`'*|*'$'*|*'|'*|*';'*|*'&'*|*'<'*|*'>'*|*'\'*|*'!'*)
      die "--add takes one entry with no space, quote, backslash (but \\# for a # of a file name) or shell character: $e";;
    '#'*) die "--add $e names no file: write PATH#NAME.";;
  esac
  # The way out, in every refusal from here on (the why without what a shell would read inside double quotes).
  why=${why//\"/\'}; why=${why//\`/\'}; why=${why//\$/}; why=${why//\\//}
  EXTEND_WAY="The way out: ask the human for an amend: uak msg human \"$id needs $e in its Paths: $why\" (the human publishes it with uak plan FILE --amend)."
  case "$e" in
    */|.|./) conflict "$e is a folder: extend adds one file or one region of a file, never a folder (everything under it). $EXTEND_WAY";;
    *'*'*|*'?'*|*'{'*|*'}'*) conflict "$e is a pattern: extend adds one file or one region of a file, never a pattern of many. $EXTEND_WAY";;
  esac
  case "${e//\\#/}" in
    *,*) die "--add takes ONE entry, and $e names several: run extend once for each (Extend-Max bounds how many).";;
  esac
  # A [ outside a whole segment [name] (a route such as app/[id]/page.tsx) is a glob to the Paths reader.
  rest=${e%%#*}
  while [ -n "$rest" ]; do
    seg=${rest%%/*}
    case "$seg" in \[*\]) ;; *'['*|*']'*) conflict "$e is a pattern: extend adds one file or one region of a file, never a pattern of many. $EXTEND_WAY";; esac
    case "$rest" in */*) rest=${rest#*/};; *) rest=;; esac
  done
  # An absolute path or one with .. is refused by normalize_paths with no reason of its own (an empty reading): the
  # sentence then says it. Why (UAK-278 review): ../x printed "ERROR:  An entry is a file..." with nothing before it.
  if ! norm=$(normalize_paths "$e" 2>&1) || [ -z "$norm" ]; then
    norm=$(printf '%s\n' "$norm" | sed 's/^uak: //' | head -n 2 | tr '\n' ' ')
    case "$norm" in *[![:space:]]*) ;; *) norm="$e is not a path inside the repository (relative, without ..). ";; esac
    die "${norm}An entry is a file or PATH#NAME inside the repository."
  fi
  [ "$(printf '%s\n' "$norm" | wc -l | tr -d ' ')" = 1 ] || die "--add takes ONE entry, and $e names several: run extend once for each."
  [ "$norm" != . ] || conflict "$e is the whole repository: extend adds one file or one region of a file, never a folder. $EXTEND_WAY"
  if why=$(extend_human_path "${norm%%$'\t'*}"); then
    UAK_CODE=human-only conflict "$e is $why; extend never adds such an entry, only a human's amend does. $EXTEND_WAY"
  fi
  return 0
}
# A path that only a human changes, as the merge gate decides (rm_gate_scope): the gate's shared list (UAK_SHARED_RES, and
# what it adds under Merge-Engine ci: .github/ and the guard), matched as the gate matches it, on "/lower-case/path/", with
# test data under a fixtures directory let through as the gate lets it through; plus the backlog and the owners file. Two
# kinds of the gate's list go on to extend's other checks: the engine's own code (lib/, uak, uak-coordination: its merge is
# the human's, the reserve is the claims' business) and contracts and types (an OWNERS row decides: check_owners). With a
# tree of the base ($2, `ls-tree -r -t` lines) and its Generated: paths ($3, lower case): a symbolic link (the path or a
# folder above it) and a generated file. $1 is the path as normalize_paths prints it. Prints what it is, status 0; else 1.
# tests/test_extend.py runs every path the gate sends to a human through extend, so the two lists cannot drift.
# The principle (UAK-278, after the first review): extend adds only what the merge gate would STILL send to a human, or
# what configures nothing. A file whose edit changes what agents are allowed to do, or who they are, or who owns what,
# and that the gate would merge by itself once it is in Paths, is refused. Why (review, reproduced): `extend --add
# .claude/settings.json` passed, and the gate's scope check then said OK to an edit of the file that holds the guard's
# hooks and the deny list of an installed project; .uak-env, .env, CODEOWNERS, OWNERS.md and known-files.txt passed too.
# The list of such files is `deny` below, one row each: KIND PATTERN SAMPLE REASON. KIND root: the path is PATTERN at the
# root of the repository or under it (.uak/ is the kit's enforcement and state in this project; kit/.uak/ of a repository
# that holds the kit's SOURCE, as this one does, is not, and its engine goes to a human at the merge). KIND sub: "/PATTERN/"
# anywhere in "/path/", or a folder that holds it (kit/.uak holds kit/.uak/settings/). KIND seg: one folder or file name
# of the path, in any folder, matches the glob PATTERN. KIND bin: a program under some .uak/bin/ other than what the gate
# always sends to a human (bin/uak, bin/uak-coordination, lib/). Paths come folded to lower case, ./ and // removed
# (normalize_paths), so every spelling of a name is one; a region of a file is its path. SAMPLE is a path the row
# refuses: tests/test_extend.py reads this table and checks each row with it, in several spellings, and walks a fresh
# install: every file the installer writes that extend accepts must go to a human at the gate, or be listed there as
# ordinary with its reason. $4, when given, lists the .py and .html of lib/ that Merge-Engine ci merges without a human
# (rm_released_lib, the gate's own function): such a file is refused too.
extend_human_path() {
  local lp="/$1/" t= pre= why= fx=no kind= pat= sample= reason= seg= rest= pfx= deny='
    root .uak                 .uak/docs/CLI.md                  a file of the kit in this project (.uak/ at the root: its engine, guard, settings and hooks decide what an agent may do)
    sub  /.uak/settings/      kit/.uak/settings/settings.sprint.json  part of the harness settings and lists the installer writes (permissions, hooks, known-files.txt, which the gate regenerates)
    sub  /.uak/githooks/      kit/.uak/githooks/pre-push        a git hook the installer sets up
    bin  /.uak/bin/           kit/.uak/bin/wt                   a program of the kit (or a folder of them) that the merge gate would merge without a human (only bin/uak, bin/uak-coordination and lib/ go to a human)
    seg  .claude              .claude/settings.json             part of the configuration of Claude Code (.claude/: hooks, permissions, agents, commands, skills)
    seg  .claude-plugin       .claude-plugin/plugin.json        part of the manifest of a harness plugin (.claude-plugin/: what a harness installs and runs)
    seg  .codex               .codex/config.toml                part of the configuration of Codex (.codex/: config, hooks, agents)
    seg  .gemini              .gemini/settings.json             part of the configuration of Gemini CLI (.gemini/: settings, agents, commands)
    seg  .cursor              .cursor/hooks.json                part of the configuration of Cursor (.cursor/: hooks, rules, agents, MCP servers)
    seg  .agents              .agents/skills/uak-ship/SKILL.md  part of the skills the harnesses load (.agents/)
    seg  .windsurf            .windsurf/rules/uak.md            part of the configuration of Windsurf (.windsurf/)
    seg  .vscode              .vscode/settings.json             part of the editor settings, which can approve the tools of an agent or run a task when the folder opens (.vscode/)
    seg  agents.md            AGENTS.md                         a file of instructions every agent reads (AGENTS.md, in any folder)
    seg  agents.override.md   AGENTS.override.md                a file of instructions Codex reads first (AGENTS.override.md, in any folder)
    seg  claude.md            CLAUDE.md                         a file of instructions Claude Code reads (CLAUDE.md, in any folder)
    seg  gemini.md            GEMINI.md                         a file of instructions Gemini CLI reads (GEMINI.md, in any folder)
    seg  .cursorrules         .cursorrules                      a file of instructions Cursor reads (.cursorrules)
    seg  .windsurfrules       .windsurfrules                    a file of instructions Windsurf reads (.windsurfrules)
    seg  .clinerules          .clinerules                       a file of instructions Cline reads (.clinerules)
    seg  .mcp.json            .mcp.json                         the list of MCP servers a harness starts (.mcp.json)
    seg  .uak-env*            .uak-env                          the identity file of a worktree (.uak-env: its agent and port)
    seg  .env*                .env.local                        an environment file (.env*: where secrets live)
    seg  .npmrc               .npmrc                            where a package manager keeps credentials and its registry (.npmrc)
    seg  .pypirc              .pypirc                           where a package index keeps credentials (.pypirc)
    seg  .netrc               .netrc                            where credentials of hosts live (.netrc)
    seg  *.pem                certs/server.pem                  a key or certificate (*.pem)
    seg  *.key                certs/server.key                  a private key (*.key)
    seg  *.p12                certs/client.p12                  a key store (*.p12)
    seg  *.pfx                certs/client.pfx                  a key store (*.pfx)
    seg  id_rsa*              deploy/id_rsa                     a private SSH key (id_rsa*)
    seg  id_dsa*              deploy/id_dsa                     a private SSH key (id_dsa*)
    seg  id_ecdsa*            deploy/id_ecdsa                   a private SSH key (id_ecdsa*)
    seg  id_ed25519*          deploy/id_ed25519            a private SSH key (id_ed25519*)
    seg  codeowners           docs/CODEOWNERS                   a file that says who owns what (CODEOWNERS, in any folder)
    seg  owners.md            OWNERS.md                         a file that says who owns what (OWNERS.md, in any folder)
    seg  .gitattributes       .gitattributes                    where Git reads merge drivers and filters (.gitattributes)
    seg  .gitmodules          .gitmodules                       the list of submodules of the repository (.gitmodules)'
  for t in /fixtures/ /testdata/ /__fixtures__/ /test-fixtures/; do
    case "$lp" in *"$t"*) ;; *) continue;; esac
    pre=${lp%%"$t"*}/
    case "$pre" in */contracts/*|*/types/*|*/shared-types/*|*/migrations/*|*/db/migration/*|*/.github/*|*/.uak/*|*/.githooks/*) ;; *) fx=yes;; esac
  done
  if [ "$fx" = no ]; then
    for t in $UAK_SHARED_RES /.uak/bin/guard/ /.github/ /.uak/tasks.md/ /.uak/owners.md/; do
      case "$t" in /.uak/bin/uak/|/.uak/bin/lib/|/.uak/bin/uak-coordination/|/contracts/|/types/|/shared-types/) continue;; esac
      case "$lp" in *"$t"*) ;; *) continue;; esac
      case "$t" in
        /.uak/project.md/) why="the project's settings (.uak/PROJECT.md)";;
        /.uak/tasks.md/) why="the backlog (.uak/TASKS.md)";;
        /.uak/owners.md/) why="the owners file (.uak/OWNERS.md)";;
        /.github/*|/.gitlab-ci.yml/|/azure-pipelines.yml/) why="part of the CI (the workflows and the rest of .github/)";;
        /.githooks/) why="a git hook";;
        /.uak/bin/guard/) why="the guard";;
        /.uak/bin/smoke/|/.uak/bin/smoke-project/|/.uak/bin/.smoke-project.provenance/) why="part of the smoke";;
        /.uak/bin/secret-scan/) why="the secret scan";;
        /migrations/|/db/migration/) why="a migration";;
        /hackathon.md/) why="the event's file (hackathon.md)";;
        *lock*|/go.sum/) why="a lock file";;
        *) why="a shared resource the merge gate sends to a human";;
      esac
      break
    done
  fi
  # The deny table, whether or not a fixtures folder holds the path (a harness reads a CLAUDE.md or a .claude/ there too).
  [ -n "$why" ] || while read -r kind pat sample reason; do
    case "$kind" in
      root) case "$lp" in "/$pat/"*) why=$reason;; esac;;
      sub) case "$lp" in
             *"$pat"*) why=$reason;;
             # A folder that holds it: "/path/" ends with a leading part of PATTERN (kit/.uak for /.uak/settings/).
             *) pfx=${pat%/}; while pfx=${pfx%/*}; [ -n "$pfx" ]; do case "$lp" in *"$pfx/") why="a folder that holds $reason"; break;; esac; done;;
           esac;;
      bin) case "$lp" in
             */.uak/bin/uak/|*/.uak/bin/uak-coordination/|*/.uak/bin/lib/*) ;;
             *"$pat"*) why=$reason;;
           esac;;
      seg) rest=$1
           while [ -n "$rest" ]; do
             seg=${rest%%/*}
             case "$seg" in $pat) why=$reason; break;; esac
             case "$rest" in */*) rest=${rest#*/};; *) rest=;; esac
           done;;
    esac
    [ -z "$why" ] || break
  done <<< "$deny"
  # A .py or .html of lib/ that Merge-Engine ci would merge without a human (released: nothing the gate loads names it).
  if [ -z "$why" ] && [ -n "${4:-}" ] && [ -f "$4" ]; then
    case "/$1" in
      */.uak/bin/lib/*/*) ;;
      */.uak/bin/lib/*) grep -qxF -- "${1##*/}" "$4" &&
        why="a file of the engine (lib/) that Merge-Engine ci merges without a human: no file the gate loads names it";;
    esac
  fi
  if [ -z "$why" ] && [ -n "${2:-}" ] && [ -f "$2" ]; then
    UAK_EX_P=$1 awk -F'\t' 'BEGIN { p = ENVIRON["UAK_EX_P"] }
      substr($1, 1, 7) == "120000 " { q = tolower($2); if (q == p || index(p, q "/") == 1) { f = 1; exit } } END { exit !f }' "$2" &&
      why="a symbolic link in the base (or under one): what it points to is not what the Paths would name"
  fi
  if [ -z "$why" ] && [ -n "${3:-}" ] && [ -f "$3" ] && grep -qxF -- "$1" "$3"; then
    why="a generated file (Generated: in PROJECT.md: the gate accepts it when it matches its command, so it needs no entry; change what it is generated from)"
  fi
  [ -n "$why" ] || return 1
  printf '%s\n' "$why"
}
# The transaction (claims, like a claim: two agents extending into one free region at the same moment, one push wins and
# the other is judged again on the new state). Every refusal comes before the first write and names the way out.
extend_mutate() {
  local e=$EXTEND_ADD way=$EXTEND_WAY who= st= max= n= norm= path= spec= c= on= line= kind= out= code= old_p= new_p= tab=$'\t'
  DONE_HINT=
  [ -f "$CLAIM" ] && [ -f "$RECORD" ] || UAK_CODE=no-claim conflict "$ID has no live claim: extend widens the Paths of a task you hold (CLAIMED). $way"
  who=$(field "$CLAIM" Owner)
  [ "$who" = "$AGENT" ] || UAK_CODE=not-owner conflict "$ID belongs to $who: only its owner extends its Paths. $way"
  require_owner
  st=$(field "$RECORD" State)
  [ "$st" = CLAIMED ] && [ "$(field "$CLAIM" State)" = CLAIMED ] ||
    conflict "$ID is ${st:-AVAILABLE}: extend widens the Paths of a CLAIMED task only (a task in REVIEW is judged on the Paths it was handed in with). $way"
  [ -z "$(field "$CLAIM" Narrowed)" ] ||
    conflict "$ID's claim was narrowed at its hand-in to what its branch changed (Holds: $(field "$CLAIM" Holds)): extend does not widen a narrowed claim. $way"
  check_renewable
  uak_cfg_var "$TXROOT/coord-source" Extend-Max 3; max=$CFG
  case "$max" in ''|*[!0-9]*) UAK_CODE=extend-limit conflict "Extend-Max in PROJECT.md is '$max', not a whole number: extend stays off until the human fixes it. $way";; esac
  [ "${#max}" -le 4 ] || max=9999
  max=$((10#$max))
  [ "$max" -gt 0 ] || UAK_CODE=extend-limit conflict "extend is off in this project (Extend-Max: 0 in PROJECT.md): an author does not widen its own Paths here. $way"
  n=$(grep -c -- "^- [0-9]* | extend $ID | " "$TX/DECISIONS.md" 2>/dev/null) || n=0
  [ "$n" -lt "$max" ] ||
    UAK_CODE=extend-limit conflict "$ID already has $n extensions, the most Extend-Max allows ($max, PROJECT.md; 3 when absent): a fix that keeps growing is the human's to rescope. $way"
  normalize_paths "$e" > "$TXROOT/paths-request" 2>/dev/null || die "Invalid entry: $e."
  norm=$(cat "$TXROOT/paths-request"); path=${norm%%"$tab"*}; spec=
  case "$norm" in *"$tab"*) spec=${norm#*"$tab"};; esac
  old_p=$(field "$CLAIM" Paths)
  # Already held by its own Paths (the same entry, the whole file, a folder above it, Class for Class.method): nothing to do.
  normalize_paths "$old_p" > "$TXROOT/extend-mine" 2>/dev/null || : > "$TXROOT/extend-mine"
  if UAK_EX_P=$path UAK_EX_S=$spec awk -F'\t' 'BEGIN { p = ENVIRON["UAK_EX_P"]; s = ENVIRON["UAK_EX_S"] }
      $1 == "." || index(p, $1 "/") == 1 || ($1 == p && (NF == 1 || $2 == s || (s != "" && $2 !~ /:/ && index(s, $2 ".") == 1))) { f = 1; exit }
      END { exit !f }' "$TXROOT/extend-mine"; then
    MUTATE_NOOP=yes
    say "OK extend $ID | $e is already in its Paths: nothing added, nothing counted"
    say "Paths: $old_p"
    return 0
  fi
  # UAK-340: an entry outside Pilot-Paths is refused before the base is read (what the task already holds is no entry here).
  check_pilot "$e" ""
  # The base as the remote has it: a file (not a folder, a link or a generated file), and the region there.
  git -C "$TX" ls-tree -r -t -z --full-tree refs/uak/config > "$TXROOT/extend-tree-z" 2>/dev/null ||
    conflict "Could not read the base $BASE to check $e. Nothing was written; run extend again."
  tr '\n\000' '\001\n' < "$TXROOT/extend-tree-z" > "$TXROOT/extend-tree"
  uak_generated_list < "$TXROOT/coord-source" | cut -f 1 | tr '[:upper:]' '[:lower:]' > "$TXROOT/extend-gen"
  # What Merge-Engine ci releases of lib/, by the gate's own reading of the base (only for a .py or .html there).
  : > "$TXROOT/extend-libok"
  case "/$path" in
    */.uak/bin/lib/*.py|*/.uak/bin/lib/*.html) rm_released_lib "$TX" refs/uak/config > "$TXROOT/extend-libok" ||
      conflict "Could not read the base $BASE to check $e. Nothing was written; run extend again.";;
  esac
  if line=$(extend_human_path "$path" "$TXROOT/extend-tree" "$TXROOT/extend-gen" "$TXROOT/extend-libok"); then
    UAK_CODE=human-only conflict "$e is $line; extend never adds such an entry, only a human's amend does. $way"
  fi
  kind=$(UAK_EX_P=$path awk -F'\t' 'BEGIN { p = ENVIRON["UAK_EX_P"] } tolower($2) == p { split($1, m, " "); print m[1] " " m[2]; exit }' "$TXROOT/extend-tree")
  case "$kind" in
    '') conflict "$e is not a file of the base ($BASE): extend adds a file that exists, or a region of one (PATH#new:NAME for a function or block you create). A new file is a new reserve that could be a folder (everything under its name). $way";;
    *' tree') conflict "$e is a folder of the base: extend adds one file or one region of a file, never a folder (everything under it). $way";;
    *' blob') ;;
    *) conflict "$e is not a plain file of the base ($kind): extend adds a file or a region of one. $way";;
  esac
  if [ -n "$spec" ]; then
    printf '%s\n' "$norm" > "$TXROOT/extend-spec"
    out=$(regions_py plan --repo "$TX" --rev refs/uak/config --rev-name "$BASE" --specs "$TXROOT/extend-spec") || {
      out=$(printf '%s\n' "$out" | head -n 3 | tr '\n' ' ')
      case "$spec" in
        new:*|*:new:*) conflict "$e is not new in the base ($BASE): ${out}A region that exists is named without new:. $way";;
        *) conflict "$e is not in the base ($BASE) as written: ${out}Regions are names in the base; a function or block you create is PATH#new:NAME. $way";;
      esac; }
  fi
  # An OWNERS row of another task, or a shared resource (lock file, migration, contract) no row gives it: check_owners, the
  # claim's own check, its first sentence kept.
  rm -f "$TXROOT/extend-refusal"
  ( conflict() { printf '%s\t%s\n' "${UAK_CODE:-conflict}" "$*" > "$TXROOT/extend-refusal"; exit 3; }; check_owners ) || {
    c=$?; [ -s "$TXROOT/extend-refusal" ] || exit "$c"
    IFS="$tab" read -r code line < "$TXROOT/extend-refusal"
    UAK_CODE=$code conflict "${line%%;*}: extend does not add it to $ID. $way"
  }
  # Another live task (CLAIMED, BLOCKED or REVIEW) by what it holds now (held_norm: a narrowed reserve freed the rest).
  for c in "$TX"/claims/*.md; do
    [ -f "$c" ] && [ "$c" != "$CLAIM" ] || continue
    held_norm "$c" > "$TXROOT/other-paths" 2>/dev/null ||
      UAK_CODE=overlap conflict "The Paths of $(field "$c" ID) do not parse, so nothing says it does not hold $e. $way"
    overlaps "$TXROOT/paths-request" "$TXROOT/other-paths" || continue
    on=$(overlap_on "$TXROOT/paths-request" "$TXROOT/other-paths"); on=${on#*"$tab"}
    UAK_CODE=overlap conflict "$e overlaps what $(field "$c" ID) (claimed by $(field "$c" Owner)) holds now${on:+ ($on)}: extend never takes a part of another live task. To wait instead: uak wait $(field "$c" ID) --for free $e (once). $way"
  done
  # Every check passed: the record and the claim, the backlog (an amend section that differs only in its Paths), the
  # record's Extended: line (what UAK-279 shows the reviewer), the worklog, DECISIONS.md and one message to the human.
  new_p=${old_p:+$old_p, }$e
  UAK_EX_PATHS=$new_p awk -v id="$ID" 'BEGIN { P = ENVIRON["UAK_EX_PATHS"] }
    /^## [A-Z][A-Z0-9]*-[0-9]/ { if (on) exit; on = ($2 == id) }
    /^# / { if (on) exit }
    on && !d { s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-?[[:space:]]*/, "", s)
      if (index(s, "Paths:") == 1) { k = index($0, "Paths"); r = substr($0, k + 5); match(r, /^(\*\*)?:(\*\*)?/)
        $0 = substr($0, 1, k + 4) substr(r, 1, RLENGTH) " " P; d = 1 } }
    on { print }
    END { exit !d }' "$BACKLOG" > "$TXROOT/extend-section" ||
    conflict "$ID has no Paths line in the backlog to amend, so extend cannot carry $e there. Nothing was written. $way"
  put "$RECORD" Paths "$new_p"; put "$CLAIM" Paths "$new_p"
  printf 'Extended: %s | %s | %s | %s\n' "$e" "$AGENT" "$NOW" "$(printf '%s' "$EXTEND_WHY" | tr '|' '/')" >> "$RECORD"
  mkdir -p "$TX/backlog"
  [ -f "$TX/backlog/AMEND.md" ] || printf '%s\n' '# Amended tasks (uak plan --amend)' '' \
    'Append-only; the last section of an ID replaces its section in the backlog. Why: Paths can grow before review.' '' > "$TX/backlog/AMEND.md"
  { printf '\n'; cat "$TXROOT/extend-section"; } >> "$TX/backlog/AMEND.md"
  [ -f "$TX/DECISIONS.md" ] || printf "# DECISIONS\n\nCoordination decisions on the claims branch.\n" > "$TX/DECISIONS.md"
  printf '%s\n' "- $NOW | extend $ID | $AGENT | +$e | Why: $(printf '%s' "$EXTEND_WHY" | tr '|' '/')" >> "$TX/DECISIONS.md"
  STATE=CLAIMED; event "Paths extended: +$e · why: $EXTEND_WHY"
  msg_append human human "$ID" "$ID: Paths extended by $AGENT: $e · $EXTEND_WHY"
  DONE_HINT="Paths: $new_p"
  ! printf '%s\n' "$path" | grep -Eq "$TF_PROTECT" ||
    DONE_HINT="$DONE_HINT"$'\n'"NOTE: $e is an existing test file: extend let the task change it, and tests only grow still holds (add cases; changing or deleting its existing lines needs the human's allow --tests)."
  return 0
}
