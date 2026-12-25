# The backlog (TASKS.md as main and claims publish it) and the path rules: fields, Paths as reserved prefixes, OWNERS.
# Sourced by .uak/bin/uak (docs/ARCHITECTURE.md: where to change what). Bash 3.2+, POSIX tools.

# Reads one section; accepts - **Field:** value, **Field**: value and Field: value.
task_field() {
  awk -v id="$ID" -v key="$1" '
    /^## / { on=($2==id) }
    on {
      s=$0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s);
      sub(/^[[:space:]]*/, "", s);
      if (index(s,key ":")==1) {
        sub(/^[^:]*:[[:space:]]*/, "", s); print s; exit
      }
    }' "$BACKLOG"
}
# The canonical backlog into $1: main's .uak/TASKS.md (refs/uak/config of the clone $TX; else the file $2) + what
# `uak plan` published on claims (backlog/TASKS.md) with `plan --amend` (backlog/AMEND.md) applied, Depends folded.
# One builder for the transaction (coord_init) and every read path. Why (UAK-034, deus-ex-machina and DevDay, Nov 2026):
# `status ID` of a task planned minutes before died "ID is not in TASKS.md" when the read had only main's file.
backlog_canonical() {
  git -C "$TX" show refs/uak/config:.uak/TASKS.md > "$1" 2>/dev/null || { : > "$1"; [ -z "${2:-}" ] || [ ! -f "$2" ] || cat "$2" > "$1"; }
  # Backlog published with `uak plan` on claims is appended to main's, no PR.
  # Why: at Hack-Nation 8 PRs only added tasks and 3 merges fell to the human queue over TASKS.md.
  [ ! -f "$TX/backlog/TASKS.md" ] || { printf '\n'; cat "$TX/backlog/TASKS.md"; } >> "$1"
  # `plan --amend`: the last amended section of an ID replaces its section, in place.
  if [ -f "$TX/backlog/AMEND.md" ]; then
    awk 'FNR == NR { if ($0 ~ /^## [A-Z][A-Z0-9]*-[0-9]/) { id = $2; sec[id] = "" } else if ($0 ~ /^# /) id = ""
                     if (id != "") sec[id] = sec[id] $0 "\n"; next }
         /^## [A-Z][A-Z0-9]*-[0-9]/ { skip = 0; if ($2 in sec) { if (!($2 in done)) { printf "%s", sec[$2]; done[$2] = 1 }; skip = 1; next } }
         /^# / { skip = 0 }
         !skip { print }' "$TX/backlog/AMEND.md" "$1" > "$1.amended" &&
      mv "$1.amended" "$1"
  fi
  coord_fold_backlog "$1"
}
# Not in the backlog this command holds (main's file, when it opened no transaction and ran no coord_init): the task may
# be one planned on claims. Rebuilt once from the clone it already has, no new process unless the ID is missing.
backlog_has() { [ -f "$BACKLOG" ] && awk -v id="$ID" '/^## / && $2==id {found=1} END {exit !found}' "$BACKLOG"; }
# Which backlog a read used, for the "not in TASKS.md" refusal. Why (v6.1.0 review of UAK-034): a reviewer saw the bare
# refusal four times from a clone on an older commit of main and could not tell what had been read.
backlog_read_note() {
  local base=- planned=0
  [ -z "${TX:-}" ] || base=$(git -C "$TX" rev-parse --short refs/uak/config 2>/dev/null) || base=-
  [ -z "${TX:-}" ] || [ ! -f "$TX/backlog/TASKS.md" ] || planned=$(grep -c '^## [A-Z][A-Z0-9]*-[0-9]' "$TX/backlog/TASKS.md" 2>/dev/null || true)
  local held=1 chan=
  [ -f "${BACKLOG:-/nonexistent}" ] && held=$(grep -c '^## [A-Z][A-Z0-9]*-[0-9]' "$BACKLOG" 2>/dev/null || true)
  [ ! -s "${TXROOT:-/nonexistent}/coord-source" ] || chan=$(coord_source_field Plan-Channel main)
  if [ "$chan" = main ]; then
    if [ "${held:-0}" -eq 0 ] && [ "$planned" -eq 0 ]; then
      printf '%s ' "No task is published. A human publishes the plan via .uak/TASKS.md (uak plan is refused in this channel)."
    fi
    printf '%s ' "Plan-Channel is main: a task reaches agents only once a human merges the pull request that adds it to .uak/TASKS.md on $BASE."
    # UAK-465: the open plan is a hint, never an input to claim. Match both name and tip so a stale
    # tracking ref cannot identify a deleted or advanced branch. Only pass local object IDs to grep.
    # The transaction remote already has the URL resolved relative to the main checkout.
    local refs="$TXROOT/plan-refs" oid= names=
    if git -C "$TX" ls-remote --heads origin > "$refs.remote" 2>/dev/null &&
       git -C "$ROOT" for-each-ref --format='%(objectname) %(refname)' "refs/remotes/$REMOTE/" 2>/dev/null |
         UAK_PLAN_PREFIX="refs/remotes/$REMOTE/" awk 'FILENAME == ARGV[1] { sub(/^refs\/heads\//, "", $2); tips[$2]=$1; next }
              { name=substr($2, length(ENVIRON["UAK_PLAN_PREFIX"])+1) }
              $1 == tips[name] { print $1, name }' "$refs.remote" - > "$refs" && [ -s "$refs" ]; then
      set --
      while IFS= read -r oid; do set -- "$@" "$oid"; done < <(awk '!seen[$1]++ { print $1 }' "$refs")
      if [ "$#" -gt 0 ] && GIT_NO_LAZY_FETCH=1 git -C "$ROOT" grep --no-color -l -E "^## $ID([[:space:]]|$)" "$@" -- .uak/TASKS.md > "$refs.hit" 2>/dev/null; then
        names=$(awk 'FILENAME == ARGV[1] { sub(/:.*/, ""); hit[$0]=1; next }
                     $1 in hit { printf "%s%s", sep, $2; sep=", " }' "$refs.hit" "$refs" |
          { . "$UAK_BIN/lib/untrusted.sh" && uak_clean 600; }) || names=
        [ -z "$names" ] || printf 'Fetched remote branches containing %s: %s. ' "$ID" "$names"
      fi
    fi
    printf '%s' "Read: .uak/TASKS.md of $BASE (remote commit $base). Refresh: git fetch $REMOTE."
    return 0
  fi
  printf '%s' "Read: .uak/TASKS.md of main (remote commit $base) + the claims branch's backlog/TASKS.md ($planned planned) + backlog/AMEND.md. Refresh: git fetch origin, then ask whoever ran uak plan to confirm it published (uak status lists what the claims branch has)."
}
load_task() {
  backlog_has || { [ -z "${TX:-}" ] || [ ! -d "$TX/.git" ] || [ "$BACKLOG" = "${TXROOT:-}/read-TASKS.md" ] || [ "$BACKLOG" = "${TXROOT:-}/canonical-TASKS.md" ] ||
    { backlog_canonical "$TXROOT/read-TASKS.md" "$BACKLOG" && BACKLOG=$TXROOT/read-TASKS.md; }; } 2>/dev/null
  [ -f "$BACKLOG" ] || die "Missing .uak/TASKS.md."
  backlog_has || UAK_CODE=not-in-backlog die "$ID is not in TASKS.md. $(backlog_read_note)"
  PRIORITY=$(task_field Priority)
  case "$PRIORITY" in P0|P1|P2) ;; *) die "$ID needs Priority P0/P1/P2.";; esac
  PATHS=$(task_field "Paths")
  [ -n "$PATHS" ] || die "$ID needs Paths."
  DEPENDS=$(task_field "Depends on")
  VERIFY=$(task_field "Verify")
  [ -n "$VERIFY" ] || die "$ID needs Verify."
  DEFAULT_NEXT=$(task_field "Next step")
  # Test first in the default step too (v5.10): "Implement X and run" told agents to write the code first.
  [ -n "$DEFAULT_NEXT" ] || DEFAULT_NEXT="Write its tests, see them fail (uak red $ID), then implement until this passes: $VERIFY"
  normalize_paths "$PATHS" > "$TXROOT/paths-request" || die "Invalid paths in $ID."
}
# The task's acceptance criteria as the backlog has them (amended, plan tasks included): every line of its section
# that is not one of the keys above. Why (Hacktoberfest): reviewers of 11 tasks published with uak plan judged
# "from the summary", since main's TASKS.md did not have them and nothing printed them.
task_criteria() {
  local c=
  c=$(awk -v id="$ID" '/^## / { on = ($2 == id); next } /^# / { on = 0 } on && NF {
      s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*[-*][[:space:]]*/, "", s)
      if (s ~ /^(Priority|Paths|Reads|Depends on|Verify|Next step|Estimate|Uses contract|Related|Contracts|Freeze-Allowed|Follow-up of)[[:space:]]*:/) next
      print }' "$BACKLOG" 2>/dev/null | head -n 30)
  [ -z "$c" ] || { say "Criteria:"; say "$c"; }
}
# Globs reserve their whole prefix; a root glob reserves the repo.
# Why: reversible over-reservation avoids conflicts a glob would hide.
# Paths as a list of reserved prefixes. Braces expand ("src/{api,web}/**" is src/api and src/web, not "src/{api"
# and "web}"), a trailing note in parentheses is dropped ("`src/a.ts` (new)"), and a whole segment in brackets is a
# name, not a glob (Next.js app/[slug]/page.tsx reserves that file, not all of app/). Why (audit, Oct 2026): the
# brace case let two claims share src/api, and [slug] made app/about collide with app/[slug].
normalize_paths() {
  # A region (UAK-204): `PATH#NAME`, `PATH#block:NAME`, `PATH#new:NAME`, and `#NAME` alone for another region of the
  # file before it, is printed "path<TAB>spec" (the path folded like any path, the name as written: Python names have
  # case). A # that starts no region name stays part of the path (`notes#1.txt`); `\#` is always a #  of the name.
  # UAK-209: `PATH#row:KEY` and `PATH#new:row:KEY`, rows of a Markdown table (lib/regions.py says which); a KEY has no
  # space, comma, quote, backslash, control or shell character (it reaches messages and suggested commands as written).
  # UAK-223: `PATH#NAME:item:KEY` and `PATH#NAME:new:item:KEY`, one entry of the list a constant NAME is; KEY as a row's.
  # UAK-234: a NAME is what the file's language allows as a name: letters (also beyond ASCII: Python and JavaScript take
  # them), digits, _, $ and -, parts joined by dots (Class.method); a # followed by such a letter starts a region, and a
  # name the kit cannot hold (a space, a parenthesis, a block or list NAME beyond ASCII) is refused with the name and the
  # reason, never read as part of a file name. A # followed by anything else (a digit, a -, a path with /) stays a path.
  # Names and KEYs are compared byte for byte, never folded: only the path is (see FOLD).
  # UAK-241: a name or KEY holds no character that cannot be seen (unseen()): two reserves that look the same on the screen
  # are one. The reading itself runs in the caller's locale, as before (gawk's tolower folds Ä there, and so does the
  # gate's fold of a changed file's name: they must agree). Only a value with a # and a byte beyond ASCII is read once
  # more, first, under LC_ALL=C (chk=1: every awk reads bytes there), which prints only the entries it refuses for a
  # character that cannot be seen (skip, their numbers) and why; the reading then leaves those entries out.
  local skip= prog=
  prog='
    BEGIN {bad=0; KEYBAD=",#|\\$\"()[]{};&<>*?!~^%" sprintf("%c%c", 39, 96)
      for(i=1;i<128;i++) ASCII=ASCII sprintf("%c", i)
      if(chk) { BYTES=ASCII; for(i=128;i<256;i++) BYTES=BYTES sprintf("%c", i)
      # The code points no name or KEY holds (UAK-241; reserve() of the metrics reads both lists from here, written once):
      # UNSEEN anywhere (Unicode 13: the controls, format characters and blanks, every blank of Python isspace(), and
      # U+FFFD, what a reader shows for bytes that are not UTF-8); MARKS, the common blocks of combining marks, at the start
      # of a name or of a part after a dot. The kit carries no table of every combining mark of Unicode.
      UNSEEN="80-A0 AD 600-605 61C 6DD 70F 8E2 1680 180E 2000-200F 2028-202F 205F-2064 2066-206F 3000 FEFF FFF9-FFFB FFFD 110BD 110CD 13430-13438 1BCA0-1BCA3 1D173-1D17A E0001 E0020-E007F"
      MARKS="300-36F 1AB0-1AFF 1DC0-1DFF 20D0-20FF FE20-FE2F"
      # An awk that reads characters even under LC_ALL=C cannot see bytes: it refuses nothing new (as before UAK-241).
      RAW=(length("\303\251") == 2) }
      # Accented capitals fold too in a path (tolower leaves UTF-8 bytes alone in most awks): Botón and BOTÓN are one
      # file on macOS and Windows. Byte-sequence replacements, the same in every awk; the list is regions.py fold().
      nfold=split("Á á É é Í í Ó ó Ú ú Ü ü Ñ ñ À à È è Ì ì Ò ò Ù ù Â â Ê ê Î î Ô ô Û û Ç ç Ã ã Õ õ", FOLD, " ")}
    function ascii(c) { return index(ASCII, c) > 0 }
    function hexv(s,   i, v) { v=0; for(i=1;i<=length(s);i++) v=v*16+index("0123456789ABCDEF", substr(s,i,1))-1; return v }
    function within(cp, list,   n, w, i, d) {
      n=split(list, w, " ")
      for(i=1;i<=n;i++) { d=index(w[i], "-")
        if(d ? (cp >= hexv(substr(w[i], 1, d-1)) && cp <= hexv(substr(w[i], d+1))) : cp == hexv(w[i])) return 1 }
      return 0
    }
    # The length of the UTF-8 character that starts at byte i of s, CP its code point; 0 when that byte starts none
    # (CP is then the byte). Only the read under LC_ALL=C (chk), where every awk reads bytes, asks.
    function u8(s, i,   k, b, c, need, lo, hi) {
      CP=index(BYTES, substr(s,i,1))
      if(CP<128) return 1
      lo=128; hi=191
      if(CP>=194 && CP<=223) { need=1; c=CP-192 }
      else if(CP>=224 && CP<=239) { need=2; c=CP-224; if(CP==224) lo=160; if(CP==237) hi=159 }
      else if(CP>=240 && CP<=244) { need=3; c=CP-240; if(CP==240) lo=144; if(CP==244) hi=143 }
      else return 0
      for(k=1;k<=need;k++) { b=(i+k<=length(s)) ? index(BYTES, substr(s,i+k,1)) : 0
        if(b<lo || b>hi) return 0
        c=c*64+b-128; lo=128; hi=191 }
      CP=c; return need+1
    }
    # m with each byte that starts no UTF-8 character written \xNN (u.py#a\xFFb): the refusal is text in every locale,
    # for every tool that reads it after (BSD tr and sed stop at such a byte in a UTF-8 locale) and on every terminal.
    function visible(m,   i, w, o) {
      o=""
      for(i=1;i<=length(m);i+=w) if((w=u8(m, i))) o=o substr(m, i, w); else { o=o sprintf("\\x%02X", CP); w=1 }
      return o
    }
    # "" when every character of n beyond ASCII can be seen, else where and why not (U: a refusal of this kind is said);
    # dot: a part starts after each dot. Only the read under LC_ALL=C (chk) asks.
    function unseen(n, dot,   i, w, cp, at, start) {
      if(!chk || !RAW) return ""
      at=0; start=1
      for(i=1;i<=length(n);i+=w) { at++
        if(!(w=u8(n, i))) { U=1; return sprintf("the byte 0x%02X (byte %d) is not UTF-8", CP, i) }
        cp=CP
        if(cp<128) { start=(dot && cp==46); continue }
        if(within(cp, UNSEEN)) { U=1; return sprintf("U+%04X (character %d) cannot be seen: it is a control, a blank or an invisible character", cp, at) }
        if(start && within(cp, MARKS)) { U=1; return sprintf("U+%04X (character %d) is a combining mark, which never starts a name or a part after a dot", cp, at) }
        start=0
      }
      return ""
    }
    # "" when n is a name the kit can hold, else why not. how: fn (Class.method: each part starts with a letter, _ or
    # $), new (as written after new:, a digit first too), block (ASCII only: the markers read no other).
    function whyname(n, how,   i, c, part, dot) {
      if(n=="") return "the name is empty"
      part=0; dot=(how=="fn")
      for(i=1;i<=length(n);i++) { c=substr(n,i,1)
        if(c=="." && dot) { if(!part) return "a dot joins two names (Class.method), never starts, ends or doubles one"; part=0; continue }
        if(how=="block" && (!ascii(c) || c !~ /[A-Za-z0-9_$.-]/)) return "a block name is ASCII letters, digits and _ . $ - (its begin and end markers read no other)"
        if(!ascii(c)) { part++; continue }
        if(c !~ /[A-Za-z0-9_$.-]/)
          return "a name holds letters (also beyond ASCII), digits, _, $ and -, and this one holds " (c==" " ? "a space" : c ~ /[[:cntrl:]]/ ? "a control character" : "the character " c)
        if(!part && how=="fn" && c ~ /[0-9-]/) return "a name starts with a letter, _ or $"
        part++
      }
      if(dot && !part) return "a dot joins two names (Class.method), never starts, ends or doubles one"
      if((c=unseen(n, dot)) != "") return "a name holds only characters that can be seen, written in UTF-8, and in this one " c
      return ""
    }
    # An entry as a refusal shows it: the plan is someone else'"'"'s text, so no control character of it reaches the terminal;
    # the kit'"'"'s own two stand-ins are written back (\003 is a \#, \001 a comma inside braces).
    function shown(h,   i) {
      while((i=index(h, "\003"))) h=substr(h, 1, i-1) "\\#" substr(h, i+1)
      gsub(/\001/, ",", h); gsub(/[[:cntrl:]]/, "?", h); return h
    }
    function refuse(path, spec, why,   h) {
      h=shown(path "#" spec)
      bad=1; say("uak: " h ": " why "; if " h " is a file name, write its # as \\#.")
    }
    function rowkey(k,   i) {
      if(k=="" || k ~ /[[:space:][:cntrl:]]/) return 0
      for(i=1;i<=length(KEYBAD);i++) if(index(k, substr(KEYBAD,i,1))) return 0
      return 1
    }
    function norm(p,   n, seg, i, out) {
      gsub(/\\/,"/",p); while(p ~ /^\.\//) sub(/^\.\//,"",p);
      gsub(/\/+/,"/",p);
      while(p ~ /\/\.\//) gsub(/\/\.\//,"/",p);
      sub(/\/\.$/,"",p); sub(/\/$/,"",p); for(i=1;i<nfold;i+=2) gsub(FOLD[i],FOLD[i+1],p); p=tolower(p);
      if(p=="" || p ~ /^\// || p ~ /^[A-Za-z]:/ || p ~ /(^|\/)\.\.(\/|$)/) {bad=1; return ""}
      n=split(p,seg,"/"); out=""; glob=0
      for(i=1;i<=n;i++) {
        if(seg[i] ~ /^\[.*\]$/) { out=out (out==""?"":"/") seg[i]; continue }
        if(seg[i] ~ /[*?[]/) { glob=1; break }
        out=out (out==""?"":"/") seg[i]
      }
      if(out=="") out=".";
      gsub(/\003/,"#",out)
      return out
    }
    function emit(p,   out) { out=norm(p); if(out!="" && !chk) print out }
    function expand(p,   o, c, pre, body, post, n, alt, i) {
      o=index(p,"{"); if(!o) { emit(p); return }
      c=index(substr(p,o),"}"); if(!c) { emit(p); return }
      pre=substr(p,1,o-1); body=substr(p,o+1,c-2); post=substr(p,o+c)
      n=split(body,alt,"\001"); for(i=1;i<=n;i++) expand(pre alt[i] post)
    }
    # chk says only its own refusals (U), and keeps the entry'"'"'s number; the reading says every other one.
    function say(m) { if(chk) { if(!U) return; skip=skip " " cur; m=visible(m) }; printf "%s\n", m | "cat 1>&2" }
    function item(s,   h, path, spec, out, c) {
      gsub(sprintf("%c",96),"",s);
      sub(/^[[:space:]]*/,"",s); sub(/[[:space:]]*$/,"",s);
      sub(/[[:space:]]+\([^)]*\)$/,"",s);
      gsub(/\\#/,"\003",s)
      h=index(s,"#")
      if(h) { path=substr(s,1,h-1); spec=substr(s,h+1); if(path=="") path=prev; c=substr(spec,1,1) }
      # A region starts with a letter (any beyond ASCII too), _ or $; a kind (row:, block:, new:, NAME:item:) may hold a
      # / in its KEY, a name never holds a / or a \# (`d#r/x.py` and `x#a\#b` are paths, as before).
      if(!h || (path!="" && (c=="" || (ascii(c) && c !~ /[A-Za-z_$]/) ||
                             (spec !~ /^[A-Za-z_][A-Za-z0-9_]*:/ && spec ~ /[\/\\\003]/)))) { prev=s; expand(s); return }
      if(path=="") { bad=1; say("uak: " shown("#" spec) " names no file: write it after one (PATH#NAME,#OTHER)."); return }
      if(spec ~ /^(new:)?block:/ && (h=whyname(substr(spec, index(spec, "block:") + 6), "block")) != "") { refuse(path, spec, h); return }
      if(spec ~ /^new:/ && spec !~ /^new:(row|block):/ && (h=whyname(substr(spec, 5), "new")) != "") { refuse(path, spec, h); return }
      if(spec !~ /^[A-Za-z_][A-Za-z0-9_]*:/ && (h=whyname(spec, "fn")) != "") {
        if(spec ~ /:(new:)?item:/) h="an entry is NAME:item:KEY with a NAME of ASCII letters, digits and _ (the readers of lists know no other); hold the whole list (" shown(path "#" substr(spec, 1, index(spec, ":") - 1)) ")"
        refuse(path, spec, h); return }
      if(spec ~ /^[A-Za-z_][A-Za-z0-9_]*:(new:)?item:/ && spec !~ /^(block|new|row):/) {
        k=substr(spec, index(spec, ":") + 1); sub(/^new:/, "", k); k=substr(k, 6)
        if((h=unseen(k, 0)) != "") { bad=1; say("uak: " shown(path "#" spec) ": a KEY holds only characters that can be seen, written in UTF-8, and in this one " h "."); return }
        if(!rowkey(k)) { h=shown(path "#" spec)
          bad=1; say("uak: " h ": an entry KEY is the entry" sprintf("%c",39) "s first word (a name, the first word of a plain string, the first cell of a row, the key of a mapping; it ends at a space, a tab or a comma) and has no quote, backslash, backtick or any of # | $ ( ) [ ] { } ; & < > * ? ! ~ ^ %; a list with another KEY is claimed whole (" shown(path "#" substr(spec, 1, index(spec, ":") - 1)) ")."); return }
      } else if(spec ~ /^[A-Za-z_][A-Za-z0-9_]*:/ && spec !~ /^(block|new|row):/) {
        bad=1; say("uak: " shown(path "#" spec) ": the region kind " substr(spec,1,index(spec,":")) " is not one of block:, new:, row: or NAME:item: (a function or class is PATH#NAME): see the Paths row of CLI.md."); return }
      if(spec ~ /^(new:)?row:/ && (h=unseen(substr(spec, index(spec, "row:") + 4), 0)) != "") {
        bad=1; say("uak: " shown(path "#" spec) ": a KEY holds only characters that can be seen, written in UTF-8, and in this one " h "."); return }
      if(spec ~ /^(new:)?row:/ && !rowkey(substr(spec, index(spec, "row:") + 4))) {
        h=shown(path "#" spec)
        bad=1; say("uak: " h ": a row KEY is the first word of the row" sprintf("%c",39) "s first cell (it ends at a space, a tab or a comma) and has no quote, backslash, backtick or any of # | $ ( ) [ ] { } ; & < > * ? ! ~ ^ %; a row with another KEY is claimed with the whole file."); return }
      prev=path
      if(index(path,"{")) { bad=1; say("uak: " shown(path "#" spec) ": a region names one file, not a pattern."); return }
      out=norm(path)
      if(out=="") return
      if(glob || out==".") { bad=1; say("uak: " shown(path "#" spec) ": a region names one file, not a pattern."); return }
      if(!chk) print out "\t" spec
    }
    {
      line=$0; out=""; depth=0; prev=""
      for(i=1;i<=length(line);i++) { ch=substr(line,i,1)
        if(ch=="{") depth++; else if(ch=="}" && depth>0) depth--
        if(ch=="," && depth>0) ch="\001"
        out=out ch }
      n=split(out,a,",");
      for(i=1;i<=n;i++) { cur=NR ":" i; U=0; if(!index(skip " ", " " cur " ")) item(a[i]) }
    }
    END { if(chk) { print skip; exit 0 } exit bad }'
  case "$1" in *'#'*)
    case "$1" in *[![:ascii:]]*) skip=$(printf '%s\n' "$1" | LC_ALL=C awk -v chk=1 "$prog");; esac;; esac
  if [ -z "$skip" ]; then printf '%s\n' "$1" | awk "$prog" | sort -u; return; fi
  # A refused entry stays in the line the reading gets (its number is skipped): gawk in a UTF-8 locale warns once about
  # bytes that are not UTF-8 there, which the check has already said; that one line is dropped, on this path only, by a
  # grep that reads bytes (in a UTF-8 locale grep takes a line with such a byte for binary data).
  { printf '%s\n' "$1" | awk -v skip="$skip" "$prog" 2>&1 1>&3 | LC_ALL=C grep -v 'Invalid multibyte data' >&2; } 3>&1 | sort -u
  return 1
}
# Two reserves overlap when one path is a directory of the other (or the repo, "."), or both are one file and either
# is the whole file, or their regions overlap: one function name is the other or its parent (Class and Class.method),
# a block only with the same block (and with any function, row or new region of the file: a block may hold them), a new
# region with the same name, a row (UAK-209) only with the same KEY (row:KEY or new:row:KEY; claim is not claims), an
# entry of a list (UAK-223) only with the same NAME and KEY (item and new:item alike) and, against any other region, as
# NAME itself (NAME, new:NAME, a block and the whole file hold every entry; a row none). Names, not lines: no file is read here (claim, next and plan stay as fast as before).
overlaps() {
  awk -F'\t' 'NR==FNR {a[++n]=$0;next}
    {for(i=1;i<=n;i++) if(region_overlap(a[i], $0)) exit 1}
    function ent(s) { return s ~ /^[A-Za-z_][A-Za-z0-9_]*:(new:)?item:/ && s !~ /^(block|new|row):/ }
    function ename(s) { return substr(s, 1, index(s, ":") - 1) }
    function ekey(s,   r) { r=substr(s, index(s, ":") + 1); sub(/^new:/, "", r); return substr(r, 6) }
    function region_overlap(x, y,   t, px, py, sx, sy, kx, ky, nx, ny) {
      t=index(x,"\t"); if(t) { px=substr(x,1,t-1); sx=substr(x,t+1) } else { px=x; sx="" }
      t=index(y,"\t"); if(t) { py=substr(y,1,t-1); sy=substr(y,t+1) } else { py=y; sy="" }
      if(px=="." || py=="." || index(px,py "/")==1 || index(py,px "/")==1) return 1
      if(px!=py) return 0
      if(sx=="" || sy=="") return 1
      if(ent(sx) && ent(sy)) return ename(sx)==ename(sy) && ekey(sx)==ekey(sy)
      if(ent(sx)) sx=ename(sx); if(ent(sy)) sy=ename(sy)
      kx=""; nx=sx; if(sx ~ /^(block|new):/) { kx=substr(sx,1,index(sx,":")-1); nx=substr(sx,index(sx,":")+1) }
      ky=""; ny=sy; if(sy ~ /^(block|new):/) { ky=substr(sy,1,index(sy,":")-1); ny=substr(sy,index(sy,":")+1) }
      if(kx=="block" || ky=="block") return (kx==ky) ? nx==ny : 1
      if(kx=="new" && ky=="new") return nx==ny
      if(nx ~ /^row:/ || ny ~ /^row:/) return nx==ny
      return nx==ny || index(nx,ny ".")==1 || index(ny,nx ".")==1
    }' "$1" "$2"
  [ "$?" -eq 1 ]
}
# The first overlap of two reserve files where a region is involved, as "MINE<TAB>THEIRS" (PATH#NAME, or PATH for a
# whole file); nothing when every overlap is between whole paths, so the messages of a plan with bare paths do not change.
overlap_on() {
  awk 'NR==FNR {a[++n]=$0;next}
    function show(x,   t) { t=index(x,"\t"); return t ? substr(x,1,t-1) "#" substr(x,t+1) : x }
    function ent(s) { return s ~ /^[A-Za-z_][A-Za-z0-9_]*:(new:)?item:/ && s !~ /^(block|new|row):/ }
    function ename(s) { return substr(s, 1, index(s, ":") - 1) }
    function ekey(s,   r) { r=substr(s, index(s, ":") + 1); sub(/^new:/, "", r); return substr(r, 6) }
    { for(i=1;i<=n;i++) if((index(a[i],"\t") || index($0,"\t")) && ov(a[i],$0)) { print show(a[i]) "\t" show($0); exit } }
    function ov(x, y,   t, px, py, sx, sy, kx, ky, nx, ny) {
      t=index(x,"\t"); if(t) { px=substr(x,1,t-1); sx=substr(x,t+1) } else { px=x; sx="" }
      t=index(y,"\t"); if(t) { py=substr(y,1,t-1); sy=substr(y,t+1) } else { py=y; sy="" }
      if(px=="." || py=="." || index(px,py "/")==1 || index(py,px "/")==1) return 1
      if(px!=py) return 0
      if(sx=="" || sy=="") return 1
      if(ent(sx) && ent(sy)) return ename(sx)==ename(sy) && ekey(sx)==ekey(sy)
      if(ent(sx)) sx=ename(sx); if(ent(sy)) sy=ename(sy)
      kx=""; nx=sx; if(sx ~ /^(block|new):/) { kx=substr(sx,1,index(sx,":")-1); nx=substr(sx,index(sx,":")+1) }
      ky=""; ny=sy; if(sy ~ /^(block|new):/) { ky=substr(sy,1,index(sy,":")-1); ny=substr(sy,index(sy,":")+1) }
      if(kx=="block" || ky=="block") return (kx==ky) ? nx==ny : 1
      if(kx=="new" && ky=="new") return nx==ny
      if(nx ~ /^row:/ || ny ~ /^row:/) return nx==ny
      return nx==ny || index(nx,ny ".")==1 || index(ny,nx ".")==1
    }' "$1" "$2"
}
# Python 3.8+ for lib/regions.py, found once; only a plan, done or merge with a region starts it (bare paths never do).
regions_py() {
  local p=
  if [ -z "${UAK_REGIONS_PY:-}" ]; then
    for p in python3 python py; do
      "$p" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1 && { UAK_REGIONS_PY=$p; break; }
    done
  fi
  [ -n "${UAK_REGIONS_PY:-}" ] || { printf '%s\n' "Regions (PATH#NAME) need Python 3.8+ (python3, python or py) to be checked; none was found, so the change is refused: install Python or claim the whole file."; return 1; }
  "$UAK_REGIONS_PY" "$UAK_BIN/lib/regions.py" "$@"
}
# The read footprint (UAK-207): `Reads:` names files or regions a task depends on and does not change. It never takes part
# in a claim or an overlap (only Paths do); what it read is compared between two bases by regions.py reads, which prints
# READ-CHANGED / READ-UNKNOWN lines. A task with no Reads runs none of this.
# Every task record that landed, as "MERGE-COMMIT<TAB>ID<TAB>OWNER": who changed a region is the task whose merge it was.
reads_merges() { # $1 the output file
  awk 'FNR == 1 { if (m != "") print m "\t" id "\t" o; m = ""; id = ""; o = "" }
       { sub(/\r$/, "") } /^ID: / { id = substr($0, 5) } /^Owner: / { o = substr($0, 8) } /^Merge-Commit: / { m = substr($0, 15) }
       END { if (m != "") print m "\t" id "\t" o }' "$TX"/tasks/*.md > "$1" 2>/dev/null || : > "$1"
}
# READ-CHANGED / READ-UNKNOWN lines for the reads in the file $4 (normalize_paths lines) between $2 and $3 in the repository
# $1. Never fails and never prints nothing for something it could not check: a missing Python or a crash is READ-UNKNOWN.
reads_compare() { # $1 repo, $2 old base, $3 new base, $4 the reads (path<TAB>spec or path)
  local out= rc=0
  [ -s "$4" ] || return 0
  if [ -n "$2" ] && [ "$2" = "$3" ]; then return 0; fi
  reads_merges "$TXROOT/reads-merges"
  out=$(regions_py reads --repo "$1" --old "${2:--}" --new "${3:--}" --specs "$4" --merges "$TXROOT/reads-merges" 2>&1) || rc=$?
  if [ "$rc" -eq 0 ]; then printf '%s\n' "$out" | grep -E '^READ-(CHANGED|UNKNOWN) ' || :; return 0; fi
  out=$(printf '%s' "$out" | tr '\r\n\t' '   ' | cut -c 1-300)
  awk -F'\t' -v why="$out" '{ n = (NF > 1 && $2 != "") ? $1 "#" $2 : $1; gsub(/[[:cntrl:]]/, "?", n); print "READ-UNKNOWN " n ": the check failed (" why ")" }' "$4"
}
# "PATH#NAME by X; unknown: PATH#NAME: why" from those lines, one line, no bar: what a record or a worklog event keeps.
reads_summary() { # stdin: the lines
  sed -n 's/^READ-CHANGED \(.*\) · git diff .*/\1/p; s/^READ-UNKNOWN /unknown: /p' |
    tr '|\t' '/ ' | awk 'NF { printf "%s%s", (n++ ? "; " : ""), $0 }'
}
owner_rows() {
  [ -f "$OWNERS" ] || return 0
  awk -F'|' '{
    for(i=1;i<NF;i++) {
      p=$i; q=$(i+1); gsub(sprintf("%c",96),"",p); gsub(sprintf("%c",96),"",q);
      sub(/^[[:space:]]*/,"",p);sub(/[[:space:]]*$/,"",p);
      sub(/^[[:space:]]*/,"",q);sub(/[[:space:]]*$/,"",q);
      if(q ~ /^[A-Z][A-Z0-9]*-[0-9][0-9][0-9]+$/) print p "|" q
    }}' "$OWNERS"
}
# The task itself, or a task it follows up (the "Follow-up of" chain): a follow-up works on its parent's owned paths.
# Why (MLB hackathon): 4 black box notes; every `uak followup` of a task that owned paths in OWNERS.md was refused.
owner_is_self() {
  local id=$ID i=0
  while [ -n "$id" ] && [ "$i" -lt 6 ]; do
    [ "$1" != "$id" ] || return 0
    id=$(ID=$id task_field "Follow-up of" | grep -Eo '^[A-Z][A-Z0-9]*-[0-9]+' | head -n 1); i=$((i + 1))
  done
  return 1
}
# The owner task waits on this one (its Depends on reach $ID, directly or through others): it cannot start before
# this one is INTEGRATED, so there are never two writers and this task may write there first.
# Why (a team's black box, Oct 2026): the root task created a mock file in a mocks package OWNERS.md gave to a second
# task, which depends on the root: the root could never be claimed and `uak next` offered nothing at all.
owner_waits_on_me() {
  local queue=$1 seen=' ' cur= d= i=0
  while [ -n "$queue" ] && [ "$i" -lt 60 ]; do
    cur=${queue%% *}; queue=${queue#"$cur"}; queue=${queue# }; i=$((i + 1))
    case "$seen" in *" $cur "*) continue;; esac
    seen="$seen$cur "
    for d in $(ID=$cur task_field "Depends on" | awk '{ s = $0; gsub(/\([^)]*\)/, "", s)
        while (match(s, /[A-Z][A-Z0-9]*-[0-9][0-9][0-9]+/)) { print substr(s, RSTART, RLENGTH); s = substr(s, RSTART + RLENGTH) } }'); do
      [ "$d" != "$ID" ] || return 0
      queue="$queue $d"
    done
    queue=${queue# }
  done
  return 1
}
# Tasks whose Paths fall under an OWNERS row of a task that neither is them nor waits on them: claim refuses those
# for good. Prints "ID|pattern|owner". `plan` warns with it, `lint` fails on it.
owner_conflicts() { # [ID...] (default: every task of the backlog)
  local id= ids=$* tab= fn= rule= pat= owner= ti= oi= nid=0 nrow=0 ida=() pata=() owna=()
  [ -n "$ids" ] || ids=$(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$BACKLOG" 2>/dev/null)
  owner_rows > "$TXROOT/oc-owners"
  [ -s "$TXROOT/oc-owners" ] || return 0
  tab=$(printf '\t')
  # UAK-319: the pairs of (task, OWNERS row) were each read again by normalize_paths and overlaps, a program or two per pair
  # (4,873 for 40 tasks and 40 rows; on Git Bash a program costs tens of milliseconds). Now every task's Paths and every row's
  # pattern is read by ONE call of a copy of normalize_paths made from its own text (each output line tagged with the line it
  # came from, and a line each for the lines it refused), and ONE awk decides every pair with the rule of overlaps(), read from
  # backlog.sh as plan_waits_readback does. Not found as expected there (someone changed those functions): the pairs are found
  # one at a time, as before, slower and the same answer. The tests compare it with the old code on hostile backlogs.
  ida=(); pata=(); owna=()
  for id in $ids; do nid=$((nid + 1)); ida[$nid]=$id; printf '%s\n' "$id"; done > "$TXROOT/oc-ids"
  [ "$nid" -gt 0 ] || return 0
  while IFS='|' read -r pat owner; do nrow=$((nrow + 1)); pata[$nrow]=$pat; owna[$nrow]=$owner; done < "$TXROOT/oc-owners"
  : > "$TXROOT/oc-pairs"
  fn= rule=
  printf '%s\n' 'normalize_paths() {' 'oc_norm() {' \
    'if(out!="" && !chk) print out }' 'if(out!="" && !chk) print ENVIRON["OCD"] NR "\t" out }' \
    'if(!chk) print out "\t" spec' 'if(!chk) print ENVIRON["OCD"] NR "\t" out "\t" spec' \
    'line=$0; out=""; depth=0; prev=""' 'if(!chk) { if(NR>1) fin(NR-1); bad=0 }  line=$0; out=""; depth=0; prev=""' \
    'END { if(chk) { print skip; exit 0 } exit bad }' \
    'function fin(n) { if(skip!="" && index(skip " ", " " n ":")) bad=1; print ENVIRON["OCS"] n "\t" bad }  END { if(chk) { print skip; exit 0 } fin(NR); exit 0 }' \
    '| sort -u' '' > "$TXROOT/oc-spec"
  fn=$(awk 'NR == FNR { if (NR % 2) pat[++n] = $0; else rep[n] = $0; next }
      /^normalize_paths\(\) \{/ { on = 1 }
      on { l = $0
        for (i = 1; i <= n; i++) { o = ""
          while ((k = index(l, pat[i])) > 0) { o = o substr(l, 1, k - 1) rep[i]; l = substr(l, k + length(pat[i])); hit[i]++ }
          l = o l }
        print l }
      on && /^}/ { exit }
      END { for (i = 1; i <= n; i++) if (hit[i] != 1 && !(i == n && hit[i] > 0)) exit 1 }' \
    "$TXROOT/oc-spec" "$UAK_BIN/lib/backlog.sh" 2>/dev/null) || fn=
  case "$fn" in 'oc_norm() {'*) ;; *) fn=;; esac
  rule=$(awk '/^overlaps\(\)/ { f = 1 } f && /^}/ { exit } f && /function ent\(/ { p = 1 } p && /^    }'\''/ { printf "%s    }\n", b; exit } p { b = b $0 "\n" }' "$UAK_BIN/lib/backlog.sh" 2>/dev/null)
  case "$rule" in *'function region_overlap('*) ;; *) rule=;; esac
  if [ -n "$fn" ] && [ -n "$rule" ] && eval "$fn" 2>/dev/null; then
    # oc-data: I<ID> and W<owner> for every task and row, then what the copy printed for the Paths (T<n><TAB>path, S<n><TAB>1
    # when its line was refused) and for the patterns (U, V). A line with no S or V line (empty ones at the end are cut) is refused.
    { for id in $ids; do printf 'I%s\n' "$id"; done
      oi=0; while [ "$oi" -lt "$nrow" ]; do oi=$((oi + 1)); printf 'W%s\n' "${owna[$oi]}"; done; } > "$TXROOT/oc-data"
    awk 'FNR == NR { want[++n] = $0; next }
      /^## / { cur = $2; seen = 1 }
      seen { s = $0; gsub(/\*\*/, "", s); sub(/^[[:space:]]*-[[:space:]]*/, "", s); sub(/^[[:space:]]*/, "", s)
        if (!(cur in done) && index(s, "Paths:") == 1) { sub(/^[^:]*:[[:space:]]*/, "", s); v[cur] = s; done[cur] = 1 } }
      END { for (i = 1; i <= n; i++) print v[want[i]] }' "$TXROOT/oc-ids" "$BACKLOG" > "$TXROOT/oc-tpaths" 2>/dev/null
    export OCD=T OCS=S; oc_norm "$(<"$TXROOT/oc-tpaths")" >> "$TXROOT/oc-data" 2>/dev/null || :
    oi=0; while [ "$oi" -lt "$nrow" ]; do oi=$((oi + 1)); printf '%s\n' "${pata[$oi]}"; done > "$TXROOT/oc-pats"
    export OCD=U OCS=V; oc_norm "$(<"$TXROOT/oc-pats")" >> "$TXROOT/oc-data" 2>/dev/null || :
    unset OCD OCS; unset -f oc_norm
    awk "$rule"'
      { c = substr($0, 1, 1)
        if (c == "I") { ni++; idv[ni] = substr($0, 2); next }
        if (c == "W") { nw++; own[nw] = substr($0, 2); next }
        t = index($0, "\t"); if (t == 0) next
        n = substr($0, 2, t - 2) + 0; v = substr($0, t + 1)
        if (c == "T") { tc[n]++; tl[n, tc[n]] = v } else if (c == "U") { uc[n]++; ul[n, uc[n]] = v }
        else if (c == "S") tb[n] = v; else if (c == "V") ub[n] = v }
      END { for (i = 1; i <= ni; i++) {
          if (!(i in tb) || (tb[i] + 0) != 0) continue
          for (j = 1; j <= nw; j++) {
            if (!(j in ub) || (ub[j] + 0) != 0 || (own[j] "") == (idv[i] "")) continue
            hit = 0
            for (a = 1; a <= tc[i] && !hit; a++) for (b = 1; b <= uc[j]; b++) if (region_overlap(tl[i, a], ul[j, b])) { hit = 1; break }
            if (hit) print i "\t" j } } }' "$TXROOT/oc-data" > "$TXROOT/oc-pairs" 2>/dev/null || fn=
  else fn=; fi
  if [ -z "$fn" ]; then
    : > "$TXROOT/oc-pairs"; ti=0
    for id in $ids; do
      ti=$((ti + 1))
      ( ID=$id
        normalize_paths "$(task_field Paths)" > "$TXROOT/oc-paths" 2>/dev/null || exit 0
        oi=0
        while IFS='|' read -r pat owner; do
          oi=$((oi + 1))
          [ -n "$pat" ] && [ "$owner" != "$id" ] || continue
          normalize_paths "$pat" > "$TXROOT/oc-owner" 2>/dev/null || continue
          overlaps "$TXROOT/oc-paths" "$TXROOT/oc-owner" || continue
          printf '%s\t%s\n' "$ti" "$oi"
        done < "$TXROOT/oc-owners" ) >> "$TXROOT/oc-pairs"
    done
  fi
  while IFS="$tab" read -r ti oi <&3; do
    id=${ida[$ti]}; pat=${pata[$oi]}; owner=${owna[$oi]}
    ( ID=$id
      { owner_is_self "$owner" || owner_waits_on_me "$owner"; } && exit 0
      # An owner already INTEGRATED: its row is advice and claim allows the path (check_owners), so no warning.
      # Why (UAK-019): plan said "can never be claimed" for UAK-018, which claimed fine.
      [ "$(field "$TX/tasks/$owner.md" State)" = INTEGRATED ] || printf '%s|%s|%s\n' "$id" "$pat" "$owner" )
  done 3< "$TXROOT/oc-pairs"
}
check_owners() {
  owner_rows > "$TXROOT/owners"
  while IFS='|' read -r pat owner; do
    [ -n "$pat" ] || continue
    normalize_paths "$pat" > "$TXROOT/owner-paths" || die "Invalid OWNERS pattern: $pat"
    if overlaps "$TXROOT/paths-request" "$TXROOT/owner-paths" && ! owner_is_self "$owner" && ! owner_waits_on_me "$owner"; then
      # An owner task already INTEGRATED no longer works there: its row is advice, not a lock. Why (Hacktoberfest): a
      # bug in lib/sse.ts, owned by an integrated task, stayed on main while 5 views copied a workaround around it.
      if [ "$(field "$TX/tasks/$owner.md" State)" = INTEGRATED ]; then
        DONE_HINT="NOTE: $pat belongs to $owner, already INTEGRATED: you may edit it; tell its users first: uak msg impact:$ID --kind contract \"what changed · what to do\""
        continue
      fi
      UAK_CODE=owned-path conflict "$pat belongs to $owner; split the work or request its contract. If the plan gave $ID that path on purpose: drop it (uak plan FILE --amend), give the OWNERS row to $ID, or make $owner depend on $ID."
    fi
  done < "$TXROOT/owners"
  while IFS= read -r path; do
    case "/$path/" in
      */package-lock.json/*|*/npm-shrinkwrap.json/*|*/pnpm-lock.yaml/*|*/*.lock/*|*/*.lockb/*|*/go.sum/*|*/gradle.lockfile/*|*/lockfiles/*|*/migrations/*|*/db/migration/*|*/contracts/*|*/types/*|*/shared-types/*|*/.github/workflows/*|*/.gitlab-ci.yml/*|*/azure-pipelines.yml/*)
        assigned=no
        printf '%s\n' "$path" > "$TXROOT/one-path"
        while IFS='|' read -r pat owner; do
          normalize_paths "$pat" > "$TXROOT/owner-paths" || die "Invalid OWNERS."
          if overlaps "$TXROOT/one-path" "$TXROOT/owner-paths" && { owner_is_self "$owner" || owner_waits_on_me "$owner" ||
             [ "$(field "$TX/tasks/$owner.md" State)" = INTEGRATED ]; }; then assigned=yes; fi
        done < "$TXROOT/owners"
        [ "$assigned" = yes ] || UAK_CODE=shared-unowned conflict "Shared resource without an owner in OWNERS.md: $path"
        ;;
    esac
  done < "$TXROOT/paths-request"
}
