# shellcheck shell=bash
# The guard's rule for credential files (UAK-376), read by guard_rule_credential_paths only for a command its first
# check does not clear. Sourcing it only defines functions. Bash 3.2+; one awk and one subshell. Why: WHY.md, UAK-376.
# THE RULE: a command that names a credential place of a home folder is REFUSED, unless its whole form is proven harmless.
# 1. A FINDING is looked for in the whole text, quoted text, comments and here-documents too, in three readings: every
#    quote and backslash deleted; every backslash a / and the quotes deleted; and, when the text holds $', its escapes
#    decoded wherever they stand. It is a home folder written out (the spellings: names, homes) followed by a place of
#    gr_list; /proc/…/environ; or a relative path that starts with a place, when it leads to the home folder from where the
#    guard runs. Letter case does not count. gr_cp_rest says whether a path names a place, and which files are public.
# 2. ONE READER goes through the text from its first character and takes out what is harmless; a finding in what is left
#    refuses. Two closed grammars, each over the WHOLE command: one character that is in neither, wherever it stands, and
#    nothing is taken out. In both: letters, digits, blanks, new lines, _ . / ~ - = : , + @ % * ?, ; && || and 2>&1.
#    a. A PLAIN command, with [ ] $HOME ${HOME}, a ! that is a word alone, a redirection to /dev/null, quoted text that
#       holds no $, backtick or backslash, and no word of TURN: its pieces whose first word, after a word of KW, is one of
#       SAFE; and those that are only NAME=VALUE, or a word of DECL and NAME=VALUE words.
#    b. A MESSAGE, with 2>/dev/null, text in single quotes, and text in double quotes where $ stands before a name (not _,
#       no [ after it) and a backslash before " \ $ or a backtick. EVERY piece is a command beside() knows, with options it
#       knows, and before uak only the UAK_ names listed there: lists of what may stand beside a message, all closed (nine
#       reviews: a list of what may not, or "any command of uak", always missed one).
#       The name of an option is written plain: a quote in it, or before it, and nothing is taken out (options()).
#       What is taken out is the value of a message option (git commit -m, gh --body, uak msg "…"), one whole quoted text.
# .env, as the file a command commits or sends (git -F, gh --body-file or release upload, curl -T, …), is looked for in the
# words of the same reader, as the shell builds them; where it gives up, anywhere in a text that names one of those
# programs (a mention too). An option whose name holds $, a backtick, a brace or a glob counts as the one that sends it.
# THE TEXT is read from the hook's payload (GR_RAW writes a new line and the letters \ and n alike). A payload that does
# not give GR_RAW again: read both ways, nothing taken out.
# TIME: linear. Over 131,072 characters, or past 3 s of the guard's run (the hook's 5 s let it run unread), it refuses.
# The functions read the locals of gr_credential_paths_full (dynamic scope); called any other way they fail.
# $1 a path under a home folder → gr_why when it names a place of the list.
gr_cp_rest() {
  [ -n "${gr_fp+set}" ] || return 1
  local IFS=/ c= np= e= ep= k= j= pc= ec= ok= P=()
  for c in $1; do case $c in ''|.) ;; ..) np=${np%/*};; *) np=$np/$c;; esac; done
  np=${np#/}
  set -- $np
  IFS=$gr_ifs
  for e in $gr_pl; do
    ep=${e#*:}; ep=${ep%%:*}; ok=
    case $np in
      "$ep"|"$ep"/*|"$ep"[!A-Za-z0-9._/-]*) ok=1;;
      "${ep%%/*}"/*[*?[{]*)
        # A later part of the place written as a glob or with a brace.
        IFS=/; P=($ep); IFS=$gr_ifs
        k=${#P[@]} j=1 ok=1
        [ "$#" -ge "$k" ] || continue
        while [ "$j" -lt "$k" ]; do
          ec=${P[$j]}; j=$((j + 1)); pc=${!j}
          case $pc in "$ec"|*'{'*) ;; "$ec"[!A-Za-z0-9._-]*) ;; *) case $ec in $pc) ;; *) ok=;; esac;; esac
        done;;
    esac
    [ -n "$ok" ] || continue
    # The files of ~/.ssh and ~/.gnupg that hold no secret, named as themselves (a name with $IFS in it is two words).
    if [ "$#" -eq 2 ]; then
      case $ep:$2 in
        *'$ifs'*|*'${ifs'*) ;;
        .ssh:*.pub|.ssh:known_hosts|.ssh:known_hosts.old|.ssh:config) continue;;
        .gnupg:pubring.kbx|.gnupg:pubring.gpg|.gnupg:gpg.conf|.gnupg:gpg-agent.conf|.gnupg:dirmngr.conf|.gnupg:trustdb.gpg) continue;;
      esac
    fi
    c=${e##*:}; c=${c//_/ }; [ "${e%%:*}" = f ] || ep=$ep/
    gr_why="~/$ep ($c) of a home folder"
    return 0
  done
}
# The reader and the search, one awk → gr_out: one line for each path to judge (under a home folder, as written there),
# E for /proc/…/environ, L past the deadline, V for .env given to an option that commits or sends it, and a last line ".".
gr_cp_read() {
  [ -n "${gr_fp+set}" ] || return 1
  local gr_rs=$'\036'
  gr_out=$(LC_ALL=C awk -v fp="$gr_fp" -v depth="$gr_depth" -v code="${swl:-1}" -v left="$((gr_dl - SECONDS))" '
    BEGIN {
      RS = sprintf("%c", 30); q = sprintf("%c", 39); D = "\""; b = "\\"; H = sprintf("%c", 2); nfp = split(fp, FP, " ")
      set(KW, "if then elif else while until do !"); set(SAFE, "test [ mkdir chmod touch ls"); set(DECL, "export declare typeset local readonly")
      # TURN: words that give a name another meaning. WRAP: programs that run the one after them.
      set(TURN, "alias function eval source exec hash enable trap set shopt setopt unsetopt emulate history fc command builtin autoload")   # kit-lint: ok (words looked for in the command, not run)
      set(WRAP, "sudo doas env nice nohup time command exec builtin stdbuf ionice timeout xargs")
      # All that may stand beside a message, with echo, true, cd DIR and the git commands of LONG: each command (gh pr: issue
      # too) with its options that take a message, a value, or none. An option that takes a file or a program is left out.
      opts("git commit|git tag", "-m --message", "--author --date --trailer --cleanup", "--amend --no-edit --all --signoff --quiet --verbose --no-verify --allow-empty --allow-empty-message --only --include --dry-run --reset-author -S --gpg-sign --no-gpg-sign --sign -f --force --annotate")
      opts("gh pr create|gh pr edit", "-t --title -b --body", "-B --base -H --head -l --label -a --assignee -r --reviewer -m --milestone -p --project -R --repo --add-label --remove-label --add-assignee --remove-assignee --add-reviewer --remove-reviewer", "-d --draft -f --fill --fill-first --dry-run")
      opts("gh pr comment|gh pr review", "-b --body", "-R --repo", "--edit-last --create-if-none -a --approve -r --request-changes -c --comment")
      opts("gh pr close|gh pr reopen", "-c --comment", "-R --repo -r --reason", "-d --delete-branch")
      opts("gh pr view|gh pr list", "", "-R --repo --json -q --jq -L --limit -s --state -S --search -A --author -a --assignee -l --label -B --base -H --head -m --milestone --mention --app", "-c --comments -d --draft")
      opts("gh release create|gh release edit", "-t --title -n --notes", "-R --repo --target --tag --notes-start-tag", "-d --draft -p --prerelease --latest --generate-notes --verify-tag")
      set(LONG, "-- --all --update --force --dry-run --verbose --quiet --set-upstream --follow-tags --tags --no-tags --no-verify --atomic --delete --prune --depth --unshallow --progress --no-progress --porcelain --short --branch --untracked-files --ignored --oneline --stat --shortstat --numstat --name-only --name-status --format --pretty --graph --decorate --no-decorate --cached --staged --check --grep --author --since --until --after --before --color --no-color --abbrev-commit --follow --first-parent --merges --no-merges --reverse --summary --unified --word-diff --diff-filter --exit-code --max-count --date --branches --remotes --compact-summary --intent-to-add")
      opts("uak msg|uak learn|uak log|uak decision|uak review|uak done|uak followup|uak heartbeat|uak tick|uak inbox|uak status|uak tasks|uak task|uak show|uak next|uak claim|uak away|uak help|uak version", "--note", "--task --kind --path --forget --state --option --why --reversible --authorized --class --sha --verdict --cause --pr --evidence --to --no-ui --no-red --title --branch --worktree --next", "--json --learn --start --stop --decline --summary --full --fresh --ack --all --peek --human")
      # The options that commit or send a file, by program.
      EO["git"] = "-[abd-ln-sv-zABDEG-RT-Z]*[Ft]|--(fi|fil|file|te[a-z]*)(=|$)"; EO["gh"] = "-[acdefrw]*[FT]|--(body-f[a-z]*|input|notes-fi[a-z]*|attach|template)(=|$)"
      EO["curl"] = EO["wget"] = "-[A-Za-z]*T|--(up[a-z-]*|post-f[a-z]*|body-f[a-z]*)(=|$)"; EO["any"] = EO["git"] "|" EO["gh"] "|" EO["curl"]
      # ODD: an option of p whose name the shell puts together; the letters are flags (after another one it is a value).
      ODD["git"] = "^(-[abd-ln-sv-z]*|--[^=]*)[$`{*?[]"; ODD["gh"] = "^(-[acdefrw]*|--[^=]*)[$`{*?[]"; ODD["curl"] = ODD["wget"] = "^(-[fgikLnqsSv]*|--[^=]*)[$`{*?[]"
      ODD["any"] = "^[^A-Za-z0-9_-]?(-[abd-ln-sv-zLS]*|--[^=]*)[$`{*?[]"
      CH["n"] = "\n"; CH["t"] = "\t"; CH["r"] = "\r"; CH["b"] = CH["f"] = " "   # the escapes of JSON
    }
    function set(A, s, pre, v,   k, T) { for (k = split(s, T, " "); k; k--) A[pre T[k]] = v }
    function opts(s, m, v, f,   n, C) {
      for (n = split(s, C, "|"); n; n--) { OPT[C[n]]; set(OPT, m, C[n] SUBSEP, "m"); set(OPT, v, C[n] SUBSEP, "v"); set(OPT, f, C[n] SUBSEP, "f") }
    }
    { REC[NR] = $0 }
    function join(A, n,   i, s, t) {
      for (i = 1; i <= n; i++) { t = t A[i]; if (i % 256 == 0) { s = s t; t = "" } }
      return s t
    }
    function utf8(v) {
      if (v < 128) return sprintf("%c", v)
      if ((v >= 55296 && v < 57344) || v > 1114111) return "?"
      if (v < 2048) return sprintf("%c%c", 192 + int(v / 64), 128 + v % 64)
      if (v < 65536) return sprintf("%c%c%c", 224 + int(v / 4096), 128 + int(v / 64) % 64, 128 + v % 64)
      return sprintf("%c%c%c%c", 240 + int(v / 262144), 128 + int(v / 4096) % 64, 128 + int(v / 64) % 64, 128 + v % 64)
    }
    # The number at the start of s in base 16 or 8, at most n digits → NUM, its digits NUMN.
    function num(s, base, n,   d) {
      NUM = 0
      for (NUMN = 0; NUMN < n; NUMN++) {
        d = index("0123456789abcdef", tolower(substr(s, NUMN + 1, 1)))
        if (NUMN >= length(s) || !d || d > base) break
        NUM = NUM * base + d - 1
      }
      return NUMN
    }
    # The command in the payload, as the shell gets it (JV: as the guard keeps it in GR_RAW); JV is "" when it is not read.
    function json(s,   i, n, m, P, X, J, c, t, e) {
      JV = ""
      i = index(s, "\"command\""); if (!i) return ""
      s = substr(s, i + 9); if (!match(s, /^[ \t\r\n]*:[ \t\r\n]*"/)) return ""
      s = substr(s, RLENGTH + 1)
      n = split(s, P, /\\/)
      for (i = 1; i <= n; i++) {
        t = P[i]; c = ""
        if (i > 1) {
          c = substr(t, 1, 1); t = substr(t, 2); m++
          if (c == "") { X[m] = J[m] = b; if (++i > n) break; t = P[i] }
          else if (c == D) X[m] = J[m] = D
          else {
            J[m] = b c; X[m] = c
            if (c in CH) X[m] = CH[c]
            else if (c == "u" && num(t, 16, 4) == 4 && NUM) { X[m] = utf8(NUM); J[m] = J[m] substr(t, 1, 4); t = substr(t, 5) }
            else if (c == "u") X[m] = b c
          }
        }
        e = index(t, D); if (e) t = substr(t, 1, e - 1)
        m++; X[m] = J[m] = t
        if (e) { JV = join(J, m); return join(X, m) }
      }
      return ""
    }
    # The escapes of $\047…\047, read wherever they stand: which quote is open cannot hide one. A NUL ends its quoted text.
    function decode(s,   i, n, P, c, t, k, z, e) {
      n = split(s, P, /\\/)
      for (i = 2; i <= n; i++) {
        t = P[i]
        if (t == "") { P[i] = z ? "" : b; i++; if (z && i <= n) { P[i] = nul(P[i]); z = Z }; continue }
        c = substr(t, 1, 1); t = substr(t, 2); e = 0
        if (c ~ /^[xuU0-7]$/) {
          k = (c == "x" && substr(t, 1, 1) == "{")
          if (c ~ /[0-7]/) { num(c t, 8, 3); t = substr(t, NUMN); NUM %= 256; c = sprintf("%c", NUM) }
          else if (!num(substr(t, k + 1, 8), 16, c == "u" ? 4 : (c == "x" && !k) ? 2 : 8)) { c = b c; NUM = 1 }
          else {
            t = substr(t, k + NUMN + 1); if (k) sub(/^}/, "", t)
            if (c == "x") { NUM %= 256; c = sprintf("%c", NUM) } else c = utf8(NUM)
          }
          if (!NUM) { c = ""; e = 1 }
        } else if (c == "c") { t = substr(t, 2); c = " " }
        else if (c == "n") c = "\n"
        else if (c ~ /^[abeEfrtv]$/) c = " "
        else if (c == "\n") c = ""
        if (z) c = ""
        if (z || e) { t = nul(t); z = Z }
        P[i] = c t
      }
      return join(P, n)
    }
    function nul(t,   k) { k = index(t, q); Z = !k; return k ? substr(t, k) : "" }
    function bare(s) { gsub(/[$]["\047]/, "", s); gsub(/["\047\\]/, "", s); return s }   # ($"…" and $\047…\047 too)
    # Reading r of a text (1, 2 or 3), or "" when it says nothing new.
    function reading(s, r) {
      if (r == 1) { gsub(/\\\n/, "", s); return bare(s) }
      if (r == 2) { if (!index(s, b)) return ""; gsub(/\\/, "/", s); return bare(s) }
      return index(s, "$" q) ? bare(decode(s)) : ""
    }
    # Past the seconds left, or past a count of steps, the rule refuses (srand gives the clock: POSIX awk has no other).
    function clock(n,   t) {
      STEPS += n; if (STEPS < 4000) return
      WORK += STEPS; STEPS = 0; srand(); t = srand() + 0; if (!T0) T0 = t
      if (t - T0 >= left || WORK > 4000000) { print "L"; print "."; exit }
    }
    # 1. The findings of a text: its paths under a home folder that hold a first part, printed once each.
    function find(s,   r, t, i, n, L, k) {
      for (r = 1; r <= 3; r++) {
        t = tolower(reading(s, r)); if (t == "") continue
        gsub(/[\t\r\f\v]/, " ", t)
        n = split(t, L, "\n")
        for (i = 1; i <= n; i++) for (k = 1; k <= nfp; k++) if (index(L[i], FP[k])) { scan(L[i]); break }
      }
    }
    function scan(s,   n, T, t, i, d) {
      clock(1); names(s)
      # The value of HOME becomes the mark H: with its blanks it would be cut as words are.
      if (HV != "") { t = s; gsub(/\/(\.?\/)+/, "/", t); n = split(t, T, HV); if (n > 1) { for (i = 2; i <= n; i++) T[i] = H "/" T[i]; names(join(T, n)) } }
      if (depth < 0) return
      # A relative path: depth levels up is the home folder.
      n = split(s, T, /[^][a-z0-9._\/~$}%*?{,-]+/)
      for (i = 1; i <= n; i++) {
        t = T[i]; if (!index(t, ".")) continue
        sub(/^[{,]+/, "", t); if (t ~ /^-[a-z]\./) t = substr(t, 3)
        for (d = 0; t ~ /^\.\.?\//; ) { if (sub(/^\.\.\//, "", t)) d++; else t = substr(t, 3); sub(/^\/+/, "", t); clock(1 + int(length(t) / 500)) }
        if (d == depth && t ~ /^\.[^.\/]/) path(t)
      }
    }
    # The names between the slashes of a line (// and /./ are one slash): the paths that stand after a home folder.
    function names(s,   n, S, m, i, t, proc, c) {
      n = split(s, S, "/")
      for (i = 1; i <= n; i++) if (i == 1 || i == n || (S[i] != "" && S[i] != ".")) S[++m] = S[i]
      for (i = 1; i <= m; i++) {
        clock(1)
        if (proc) {
          t = S[i]; c = match(t, /[ ;&|()<>`]/); if (c) { t = substr(t, 1, RSTART - 1); proc = 0 }
          if (t ~ /environ([^a-z0-9._-]|$)/ && index(" " fp " ", " environ ")) put("E")
        }
        if (i == m) break
        t = S[i]; if (index(t, " ")) sub(/^.* /, "", t)
        if (i > 1 && t == S[i]) {
          if (t == "proc") proc = 1
          if (t == "root") { under(S, i + 1, m); continue }
          if ((t == "home" || t == "users") && i + 1 < m && !index(S[i + 1], " ")) under(S, i + 2, m)
        }
        if (t ~ /(^|[^a-z0-9._~])~/ || t ~ /([$]home|[$][{]home[}]|[$]userprofile|[$][{]userprofile[}]|%userprofile%)$/ || substr(t, length(t)) == H) under(S, i + 1, m)
      }
    }
    # The path S[a], S[a + 1], … up to the end of its word.
    function under(S, a, m,   j, k, P) {
      for (j = a; j <= m; j++) { P[++k] = "/" S[j]; if (S[j] ~ /[ ;&|()<>`:]/) break }
      clock(k); path(join(P, k))
    }
    function path(c,   k) {
      if (match(c, /[ ;&|()<>`:]/)) c = substr(c, 1, RSTART - 1)
      for (k = 1; k <= nfp; k++) if (index(c, FP[k])) { put(c); return }
    }
    function put(c) { if (!(c in PUT)) { PUT[c] = 1; print c } }
    # 2. The reader. What is harmless becomes blanks in C[]; 0: a text whose quotes it cannot follow, nothing taken out.
    function add(s) { WB = WB s; WL += length(s); if (++WN % 256 == 0) { W = W WB; WB = "" }; INW = 1; LQ = 0 }
    function endw(   w) {
      if (!INW) return
      # WQ: where the first quoted text of the word starts; WS: where its one quoted text stands, when the word ends with it.
      w = W WB; WD[++NW] = w; WQ[NW] = QW; WS[NW] = (LQ && QN == 1) ? QS : 0; WE[NW] = QE; W = WB = ""; WL = WN = QW = INW = LQ = QN = 0
      if (w in TURN || w ~ /^[Pp][Aa][Tt][Hh]([+]?=|$)/ || w ~ /^(BASH_CMDS|BASH_ALIASES|[a-z_]*aliases|[a-z_]*functions|commands)\[/ ||
          (w == "." && (NW == 1 || WD[NW - 1] in KW))) PLAIN = 0
    }
    function endp(e,   k, j, h, p) {   # the piece PB..e
      endw()
      if (NW) {
        # Not plain: a program read from a name or a glob (h?sh), a name set by an option (printf -v, declare -n).
        for (k = 1; k < NW && (WD[k] in KW || WD[k] ~ /^(-|time$|coproc$|noglob$|nocorrect$|[A-Za-z_][A-Za-z0-9_]*[+]?=)/); k++) ;   # kit-lint: ok (words looked for)
        p = WD[k]; h = p != "[" && p !~ /=/ && p ~ /[$*?[]/
        if (p in DECL || p == "printf") for (j = k + 1; j <= NW; j++) if (WD[j] ~ /^-[A-Za-z]*[nv]|^[^=]*[$*?[]/) h = 1
        if (h) PLAIN = h = 0
        for (k = 1; k <= NW && !WQ[k] && WD[k] in KW; k++) ; p = WQ[k] ? "" : WD[k]
        if (k <= NW && p in SAFE) h = 1
        else if (NW == 1 || WD[1] in DECL && !WQ[1])
          for (j = h = (WD[1] in DECL && !WQ[1]) ? 2 : 1; j <= NW; j++) if (!match(WD[j], /^[A-Za-z_][A-Za-z0-9_]*=/) || (WQ[j] && WQ[j] <= RLENGTH)) h = 0
        if (h) { PS[++NP] = PB; PE[NP] = e }
        if (!beside()) MSG = 0; envfile()
      }
      for (; NW; NW--) { delete WD[NW]; delete WQ[NW]; delete WS[NW] }
    }
    # May the piece in WD[1..NW] stand in a command whose messages are let through? The values of its message options are
    # noted (MS, ME). A word that is not known here, wherever it stands, takes the exemption of the whole command away.
    function beside(   k, c) {
      for (k = 1; k < NW && WD[k] ~ /^UAK_(AGENT|HARNESS|MODEL|TASK|LANG)=[A-Za-z0-9._:\/@+-]*$/ && (!WQ[k] || WQ[k] > index(WD[k], "=")); k++) ;
      c = lit(k)
      if (c == "bash" && lit(k + 1) == ".uak/bin/uak") c = lit(++k)
      if (c == "uak" || c == ".uak/bin/uak") { k += 1 + (lit(k + 1) == "--json"); c = "uak " lit(k) }
      else if (k > 1) return 0
      if (c ~ /^(echo|true|cd)$/) return c != "cd" || NW == 2
      if (c == "git") { for (k = 2; lit(k) == "-C"; k += 2) ; c = "git " lit(k) }
      else if (c == "gh") { k = 3; c = "gh " (lit(2) == "issue" ? "pr" : lit(2)) " " lit(3) }
      return (c in OPT || c ~ /^git (add|push|status|diff|log|fetch)$/) ? options(c, k + 1) : 0
    }
    function lit(k) { return k > NW || WQ[k] ? "" : WD[k] }
    function span(k) { MS[++NM] = WS[k]; ME[NM] = WE[k]; SPAN[WS[k]] }
    # A word with r for its $NAME, ${NAME}, $5 and $@: with none, as the shell builds it when they hold nothing.
    function unnamed(s, r) { if (index(s, "$")) gsub(/[$][A-Za-z_][A-Za-z0-9_]*|[$][{][A-Za-z_][A-Za-z0-9_]*[}]|[$][0-9@*]/, r, s); return s }
    # What push and fetch are given can be a program to run (--receive-pack, ext::): plain words only.
    function options(c, k,   w, o, g, t, n, R) {
      for (; k <= NW; k++) {
        if (c ~ /push|fetch/ && WD[k] !~ /^(:?[A-Za-z0-9_.\/~+@%,=-])*$/) return 0
        w = WQ[k] ? substr(WD[k], 1, WQ[k] - 1) : WD[k]
        if (w !~ /^-/) { if (w == "" && unnamed(WD[k]) ~ /^-[^ \t\n]/) return 0; if (c ~ /^uak (msg|learn)$/ && WS[k] && WQ[k] == 1) R[++n] = k; continue }
        g = index(w, "="); o = g ? substr(w, 1, g - 1) : w
        # A quote before the = is in the name, but right after the letter of a short option that takes a value.
        if (WQ[k] && !g && (w ~ /^--/ || (!(c in OPT) && w !~ (c == "git push" ? "^-o$" : c ~ /diff|log/ ? "^-[SGLnU]$" : "^$")))) return 0
        g = g || WQ[k]   # g: the value is in this word
        if (!(c in OPT)) { if (o in LONG || o ~ (c == "git add" ? "^-[AufnvN]+$" : "^-[A-Za-z0-9]+$")) continue; return 0 }
        if (c ~ /^git/ && o ~ /^-[asqvno]+m$/) o = "-m"
        t = (c ~ /^git/ && !g && o ~ /^-[asqvno]+$/) ? "f" : OPT[c, o]
        if (t == "f" && !WQ[k]) continue
        if (t !~ /[mv]/ || (!g && (++k > NW || WD[k] ~ /^-[^ \t\n]/))) return 0
        if (t == "m" && WS[k] && WQ[k] == (g ? length(w) + 1 : 1)) R[++n] = k
      }
      for (; n; n--) span(R[n])
      return 1
    }
    function at(i, s,   k, n) {   # the text s stands at i, and the word ends after it
      n = length(s)
      for (k = 1; k <= n; k++) if (C[i + k - 1] != substr(s, k, 1)) return 0
      return ends(i + n)
    }
    function ends(i) { return i > N || index(" \t\n;&|", C[i]) }
    function name(i,   k, o) {   # $NAME or ${NAME} at i, but $_ (the last word of the command before): its length, or 0
      o = i + 1 + (C[i + 1] == "{")
      if (C[o] !~ /^[A-Za-z_]$/) return 0
      for (k = o + 1; k <= N && C[k] ~ /^[A-Za-z0-9_]$/; k++) ;
      if ((k == o + 1 && C[o] == "_") || (o > i + 1 && C[k++] != "}")) return 0
      return k - i
    }
    # What a grammar does not hold takes its exemption away (PLAIN, MSG); envfile still gets the words, but after a 0.
    function reader(s,   i, c, d, e, k, t, w, plainq, X) {
      N = split(s, C, ""); BT = 0; PLAIN = MSG = PB = 1; NP = NM = NW = WL = WN = QW = INW = LQ = QN = 0; W = WB = ""
      for (i = 1; i <= N; i++) {
        clock(1); c = C[i]; d = C[i + 1]
        if (c == " " || c == "\t") endw()
        else if (c == "\n" || c == ";") { endp(i - 1); PB = i + 1 }
        else if ((c == "&" || c == "|") && d == c) { endp(i - 1); PB = i + 2; i++ }
        else if (c == "&" && at(i, "&>/dev/null")) { MSG = 0; endw(); i += 10 }
        else if (c == "`" || index("&|()", c)) {
          # What a $( ) or two backticks write is glued to the name of an option, or to what follows.
          if (c == "`" ? (BT = !BT) ? gluing() : !ends(i + 1) : c == ")" && !ends(i + 1) && d != ")") return 0
          PLAIN = MSG = 0; endp(i - 1); PB = i + 1
        }
        else if (c == ">") {
          t = !QW && W WB == "2"
          if (t && at(i, ">&1")) { W = WB = ""; WL = INW = 0; i += 2; continue }
          if (!t) MSG = 0
          if (at(i, ">/dev/null") && (t || W WB !~ /^[0-9]+$/)) { if (t) { W = WB = ""; WL = INW = 0 } else endw(); i += 9; continue }
          PLAIN = MSG = 0; endw(); if (d == "&") i++
        }
        else if (c == "<" || c == "#") return 0
        else if (c == b) {
          PLAIN = MSG = 0; if (++i > N) return 0; if (d != "\n") { if (!QW) QW = WL + 1; add(d) }
        }
        else if (c == "$") {
          k = name(i); if (!k && d !~ /^[0-9?(_]$/) return 0
          if (d == "(" && gluing()) return 0
          for (t = c; k > 1; k--) t = t C[++i]
          MSG = 0; if (t == "$IFS" || t == "${IFS}") endw(); else add(t)
          if (t != "$HOME" && t != "${HOME}") PLAIN = 0
        }
        else if (c == q || c == D) {
          k = 0; plainq = 1; for (e = i + 1; e <= N && C[e] != c; e++) {
            if (c == D && C[e] == b) {
              PLAIN = 0; if (++e > N) return 0
              if (C[e] == "\n") { MSG = 0; continue }
              if (!index("\"\\$`", C[e])) { MSG = 0; X[++k] = b }
            }
            else if (c == D && (C[e] == "`" || (C[e] == "$" && !name(e)))) return 0
            else if (index("$`\\", C[e])) { plainq = 0; if (c == D && C[e + name(e)] == "[") MSG = 0 }   # (zsh reads a file in "$NAME[FILE]")
            X[++k] = C[e]
          }
          if (e > N) return 0; t = join(X, k)
          if (!plainq && (t !~ /^([$]HOME|[$][{]HOME[}])?[A-Za-z0-9_.\/~+@%:,=-]*$/ || t ~ /^[$]HOME[A-Za-z0-9_]/)) PLAIN = 0
          if (code > 1) { QT[++NQ] = t; QP[NQ] = i }
          if (!QW) QW = WL + 1
          add(t); LQ = 1; QN++; QS = i; QE = e; i = e
        }
        else {
          if (c == "{" && ENVS && !ends(i + 1) && d != "}" && C[i - 1] !~ /[@^]/) return 0   # (a brace makes words)
          if (c !~ /^[A-Za-z0-9_.\/~=:,+@%*?-]$/ && !(c == "!" && !INW && ends(i + 1))) { MSG = 0; if (c != "[" && c != "]") PLAIN = 0 }
          add(c)
        }
      }
      endp(N)
      if (MSG) for (k = 1; k <= NM; k++) for (i = MS[k]; i <= ME[k]; i++) C[i] = " "
      if (PLAIN) for (k = 1; k <= NP; k++) for (i = PS[k]; i <= PE[k]; i++) C[i] = " "
      return 1
    }
    function gluing() { return INW && W WB ~ /^-[^=]*$/ }
    # .env in a piece the reader followed: its program is one of EO after words of KW and assignments, or after one of WRAP.
    function envfile(   i, x, g, p, A) {
      if (!ENVS) return
      for (i = 1; i <= NW; i++) {
        x = WD[i]; gsub(/[ \t\n]/, "_", x); A[i] = x
        if (p != "") continue; x = unnamed(x); sub(/^.*[\/\\]/, "", x); sub(/[.]exe$/, "", x)
        if (x ~ /^(git|gh|curl|wget)$/) p = x
        else if (x in WRAP) g = 1
        else if (!g && !(WD[i] in KW) && WD[i] != "{" && WD[i] !~ /^[A-Za-z_][A-Za-z0-9_]*[+]?=/) p = "-"
      }
      envopt(A, NW, p)
    }
    function envtext(s,   r, t, A) {
      if (ENVS) for (r = 1; r <= 3; r += 2) {
        t = reading(s, r); gsub(/[$][{]IFS[}]|[$]IFS/, " ", t); gsub(/[@^][{][^{},]*[}]|[{][}]/, "x", t)
        gsub(/`/, "$;", t); gsub(/[\n;&|()>]+/, " ; ", t)
        envopt(A, split(t, A, /[ \t\r]+/), tolower(unnamed(t)) ~ /(^|[^a-z0-9_.-])(git|gh|curl|wget)([.]exe)?([^a-z0-9_-]|$)/ ? "any" : "")
      }
    }
    # .env given to an option of p, or after an @, in the words A[1..n]? With p "any" any word of the piece after the option
    # (o "odd": after a name that ends in a $( ) or a backtick, any word of the text).
    function envopt(A, n, p,   i, w, o, g, odd) {
      for (i = 1; i <= n; i++) {
        w = A[i]; if (w == ";") { if (o != "odd") o = ""; g = ""; continue }
        odd = (p in ODD) && w ~ ODD[p]; if (odd && p == "any" && w ~ /[$]$/) o = "odd"
        w = unnamed(w); if (p != "any" && w ~ /^--[^=]*_/) odd = 0   # (a blank in its name: a text, no option)
        if (p == "any" && w ~ /[^{][{]|[{][^{]/) odd = 1
        if (match(w, /[@<]/) && isenv(substr(w, RSTART + 1))) put("V")
        if (w ~ /^(commit|tag|merge|notes|gist|release)$/) g = w
        if (p ~ /^(gh|any)$/ && (g " " w) ~ /^(gist (create|new|edit)|release upload)$/) o = "all"
        else if (p == "gh" && o == "all" && w ~ /^(-[pw]*d|--desc=)/) { if (w ~ /d$/) i++ }   # (the description of a gist)
        else if (p == "gh" && o == "all" && w == "--desc") i++
        else if (p in EO && (p != "git" || g) && (odd || match(w, (p == "any" ? "^[^A-Za-z0-9_-]?(" : "^(") EO[p] ")=?"))) {
          if (isenv(odd ? apart(A[i]) : substr(w, RLENGTH + 1))) put("V")
          if (o !~ /^(all|odd)$/) o = p == "any" ? "all" : odd || RLENGTH == length(w)
        } else if (o) { if (isenv(w)) put("V"); if (o !~ /^(all|odd)$/) o = "" }
      }
    }
    # A word the shell puts together, with a / before each .env: what stands before it can be the letter of the option.
    function apart(s) { s = tolower(unnamed(s, "/")); gsub(/[.]env/, "/.env", s); return s }
    function isenv(v) {   # .env or .env.NAME, but .env.example, as the last part of a path
      if (!index(v = tolower(v), ".env")) return 0
      gsub(/[.]env[.]example([^a-z0-9._\/-]|$)/, "x ", v); return v ~ /(^|[^a-z0-9_.-])[.]env([^a-z0-9_-]|$)/
    }
    # The values of the home folder (one a line) → HV, a pattern: each as readings 1 and 2 write it, D:/x as /d/x too.
    function homes(s,   n, L, i, r, v, k, C, e, o, d) {
      n = split(tolower(s), L, "\n")
      for (i = 1; i <= n; i++) for (r = 0; r < 4; r++) {
        v = L[i]; if (r % 2) gsub(/\\/, "/", v)
        v = bare(v); gsub(/[\t\r]/, " ", v); gsub(/\/(\.?\/)+/, "/", v); sub(/\/$/, "", v)
        if (r > 1) { if (v ~ /^\/[a-z]\/./) v = substr(v, 2, 1) ":" substr(v, 3); else if (v ~ /^[a-z]:\/./) v = "/" substr(v, 1, 1) substr(v, 3) }
        if (v !~ /[\/:]./ || (v in o)) continue
        o[v]; e = ""; k = split(v, C, "")
        for (d = 1; d <= k; d++) e = e (C[d] == "^" ? "\\^" : C[d] ~ /^[][ !-,.:-@_`{-~]$/ ? "[" C[d] "]" : C[d])
        HV = HV (HV == "" ? "" : "|") e
      }
      if (HV != "") HV = "(" HV ")/"
    }
    END {
      clock(4000); ENVS = index(" " fp " ", " .env "); homes(REC[1])
      sub(/\n$/, "", REC[NR])   # the new line of the here-string
      if (NR == 3 && REC[2] == "") { s = REC[3]; ok = 1 }
      else if (NR == 3) { s = json(REC[2]); t = JV; sub(/\n+$/, "", t); ok = (t != "" && t == REC[3]) }
      if (!ok) {
        for (i = 3; i <= NR; i++) r = r " " REC[i]
        s = r; gsub(/\\[nr]/, "\n", s); gsub(/\\t/, " ", s); s = s "\n" r
      }
      if (ok && reader(s)) { s = join(C, N); for (i = 1; i <= NQ; i++) if (!(QP[i] in SPAN)) envtext(QT[i]) }
      else envtext(s)
      find(s)
      print "."
    }' 2>/dev/null <<< "$1$gr_rs${input:-}$gr_rs$GR_RAW") || return 1
}
gr_credential_paths_full() {
  [ -n "${gr_fp+set}" ] || return 1
  [ -n "$gr_fp" ] || return 0
  [ "${#GR_RAW}" -le 131072 ] ||
    block "this command is longer than the guard reads in time (131072 characters) and it holds the first part of the name of a credential place (.ssh, .aws, .netrc, .config, .env, environ and the like), so the guard refuses it instead of letting it through unread. Nothing ran. Split it into smaller commands, or put the long text in a file."
  local gr_dl=3 gr_late="the guard could not finish reading this command in time (3 s). It refuses it instead of letting it through unread. Nothing ran. Split it into smaller commands."
  local gr_why= gr_pl= gr_ifs=$IFS gr_f=$- gr_pw= gr_ph= gr_hv=${HOME:-} gr_depth=-1 gr_out= x= p= c=
  # Where the guard runs and the home folder as the file system spells them; gr_depth: how many levels under it (-1: not).
  x=$(pwd -P 2>/dev/null; cd -P -- "$HOME" 2>/dev/null && pwd -P) || x=
  case $x in *"$NL"*) gr_pw=${x%%"$NL"*} gr_ph=${x#*"$NL"};; esac
  [ "$gr_ph" != / ] || gr_ph=
  case ${gr_ph:-/-}:$gr_pw/ in "${gr_ph:-:}:$gr_ph"/*)
    gr_depth=0 p=${gr_pw#"$gr_ph"}; while [ -n "$p" ]; do p=${p%/*}; gr_depth=$((gr_depth + 1)); done;;
  esac
  [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
  gr_cp_read "$gr_hv$NL$gr_ph" || block "$swfail"
  case $NL$gr_out in *"$NL".) ;; *) block "$swfail";; esac   # (its last line: the awk came to its end)
  case $gr_f in *f*) ;; *) set -f;; esac
  [ -n "$gr_nc" ] || shopt -s nocasematch
  # The places whose first part the text holds: the only ones a path is compared with.
  for x in $gr_list; do
    p=${x#*:}; p=${p%%[:/]*}
    case ${x%%:*}:" $gr_fp " in [df]:*" $p "*) gr_pl="$gr_pl $x";; esac
  done
  IFS=$NL
  for c in $gr_out; do
    IFS=$gr_ifs
    [ "$SECONDS" -lt "$gr_dl" ] || block "$gr_late"
    case $c in
      .) ;; L) block "$gr_late";;
      V) block ".env holds secrets and never enters context or leaves this machine, and this command gives it as the file a command writes into a commit message or sends (git commit, tag, merge or notes -F, --file, -t or --template; gh -F, --body-file, --input, --notes-file, --attach or --template, a gist's file or gh release upload; an @file; curl -T or --upload-file; wget --post-file or --body-file). Nothing ran. To know which variables exist, read .env.example, or ask the human which variable exists.";;
      E) gr_why="/proc/*/environ (the environment of a process, which holds its tokens)";;
      *) gr_cp_rest "$c";;
    esac
    [ -z "$gr_why" ] || break
  done
  IFS=$gr_ifs
  case $gr_f in *f*) ;; *) set +f;; esac
  [ -n "$gr_nc" ] || shopt -u nocasematch
  [ -z "$gr_why" ] || block "this command names $gr_why: a credential the kit's settings keep from Claude's file tools, and the guard from every command that names it, unless the whole command is one of the plain forms below. The guard reads the command's text, not what a program does with the file. Nothing ran. If the task needs a login or a key, ask the human which variable exists (for the project's own secrets, read .env.example), or ask the human to run the command. What passes: test, [, mkdir, chmod, touch or ls as the first word of its command, when the whole text is plain: no pipe, no file redirection, no \$( ), no variable but \$HOME, no comment, no sudo or env before it (test -f ~/.netrc && echo yes); a public key (*.pub), ~/.ssh/known_hosts(.old) and ~/.ssh/config, gpg's public keyring, trust database and configuration; and the quoted text of git commit -m, of gh pr, issue or release --title, --body, --comment or --notes, or of uak msg, learn or --note, when nothing stands beside it but git add, commit, push, status, diff, log, fetch and tag; gh pr and issue create, comment, edit, close, reopen, review, view and list; uak msg, learn, log, decision, review, done, followup, heartbeat, tick, inbox, status, next, claim, away, help and version (before uak only UAK_AGENT, UAK_HARNESS, UAK_MODEL, UAK_TASK and UAK_LANG); cd DIR, echo and true, with ordinary options, their names written with no quote in them (--body=\"…\", never --body\"…\"; no -F or --body-file, no --), and the rest is plain words (no pipe, no \$NAME, backslash, #, <, bracket, brace or parenthesis outside quotes; put text with \$ or a backtick in single quotes)."   # kit-lint: ok (words of the sentence, not run)
  return 0
}
